#!/usr/bin/env python3
"""Patch the SkinTokens runtime for a robust bpy_server lifecycle.

Applied at image build time (after `pip install`, before the smoke test) to the
upstream checkout. Idempotent: running twice is a no-op.

Fixes:
  * bpy_server dies with the parent (PR_SET_PDEATHSIG) — no orphans holding the
    port after a killed/cancelled rig.
  * a free per-run port (SKINTOKENS_BPY_PORT) instead of the fixed 59876.
  * fail fast when the child exits/binds fails, with a clear error.
  * bounded bpy requests so a stuck op does not hang forever.

Usage: patch-bpy-lifecycle.py <skintokens-src>
"""

from __future__ import annotations

import argparse
import os
import sys


def read(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path: str, text: str) -> None:
    tmp = path + ".patch-tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(tmp, path)


def replace_once(text: str, old: str, new: str, label: str) -> tuple[str, bool]:
    if new in text and old not in text:
        return text, False
    if old not in text:
        raise SystemExit(f"patch-bpy-lifecycle: anchor not found ({label})")
    return text.replace(old, new, 1), True


def patch_demo(path: str) -> bool:
    original = read(path)
    text = original
    changed = False

    if "_preexec_bpy_child" in text:
        # Converge from the earlier preexec-based version of this patch, if present:
        # importing ctypes inside preexec_fn is not fork-safe in a threaded parent.
        start = text.find("def _preexec_bpy_child():")
        end = text.find("def start_bpy_server():", start)
        if start != -1 and end != -1:
            text = text[:start] + text[end:]
        text = text.replace(
            'popen_kwargs["preexec_fn"] = _preexec_bpy_child',
            'popen_kwargs["preexec_fn"] = os.setsid',
        )
        changed = True

    old_cleanup = """            if os.name == "nt":
                proc.terminate()
            else:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except ProcessLookupError:
            pass"""
    new_cleanup = """            if os.name == "nt":
                proc.terminate()
            else:
                pgid = os.getpgid(proc.pid)
                os.killpg(pgid, signal.SIGTERM)
                for _ in range(20):
                    if proc.poll() is not None:
                        return
                    time.sleep(0.1)
                os.killpg(pgid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass"""
    text, did = replace_once(text, old_cleanup, new_cleanup, "cleanup")
    changed = changed or did

    old_wait = '''def wait_for_bpy_server(timeout=30):
    t0 = time.time()
    while True:
        try:
            requests.get(f"{BPY_SERVER}/ping", timeout=1)
            print("[Main] bpy_server is ready")
            return
        except Exception:
            if time.time() - t0 > timeout:
                raise RuntimeError("bpy_server failed to start")
            time.sleep(0.5)'''
    new_wait = '''def wait_for_bpy_server(proc=None, timeout=None):
    if timeout is None:
        timeout = float(os.environ.get("SKINTOKENS_BPY_START_TIMEOUT", "60"))
    t0 = time.time()
    while True:
        if proc is not None:
            code = proc.poll()
            if code is not None:
                raise RuntimeError(
                    f"bpy_server exited with code {code} before becoming ready "
                    f"(porta {os.environ.get('SKINTOKENS_BPY_PORT', '59876')})"
                )
        try:
            requests.get(f"{BPY_SERVER}/ping", timeout=2)
            print("[Main] bpy_server is ready")
            return
        except Exception:
            if time.time() - t0 > timeout:
                raise RuntimeError(
                    f"bpy_server failed to start on {BPY_SERVER} after {timeout:.0f}s"
                )
            time.sleep(0.5)'''
    text, did = replace_once(text, old_wait, new_wait, "wait_for_bpy_server")
    changed = changed or did

    text, did = replace_once(
        text,
        "    server_proc = start_bpy_server()\n    wait_for_bpy_server()\n",
        '    def _terminate(signum, frame):\n'
        "        raise SystemExit(0)\n\n"
        "    signal.signal(signal.SIGTERM, _terminate)\n"
        "    signal.signal(signal.SIGINT, _terminate)\n\n"
        "    server_proc = start_bpy_server()\n"
        "    wait_for_bpy_server(server_proc)\n",
        "main call",
    )
    changed = changed or did

    old_post = """        response = requests.post(
            f"{BPY_SERVER}/{endpoint}",
            data=object_to_bytes(request_payload),
        )"""
    new_post = """        response = requests.post(
            f"{BPY_SERVER}/{endpoint}",
            data=object_to_bytes(request_payload),
            timeout=float(os.environ.get("SKINTOKENS_BPY_OP_TIMEOUT", "3600")),
        )"""
    text, did = replace_once(text, old_post, new_post, "post timeout")
    changed = changed or did

    if changed and text != original:
        write(path, text)
    return changed


def patch_spec(path: str) -> bool:
    text = read(path)
    text2, changed = replace_once(
        text,
        "BPY_PORT = 59876",
        'BPY_PORT = int(os.environ.get("SKINTOKENS_BPY_PORT", "59876"))',
        "BPY_PORT env",
    )
    if changed:
        write(path, text2)
    return changed


def patch_bpy_server(path: str) -> bool:
    original = read(path)
    text = original
    changed = False

    if "_die_with_parent" not in text:
        helper = '''def _die_with_parent():
    # Linux: SIGTERM this process when the parent (demo.py) dies, even on
    # SIGKILL. Prevents orphaned bpy_server holding the fixed port.
    try:
        import ctypes
        import signal
        libc = ctypes.CDLL(None, use_errno=True)
        libc.prctl(1, signal.SIGTERM)  # PR_SET_PDEATHSIG
        if os.getppid() == 1:  # parent already gone
            os._exit(0)
    except Exception:
        pass


'''
        text, did = replace_once(
            text,
            "def _resolve_payload(data):",
            helper + "def _resolve_payload(data):",
            "die-with-parent helper",
        )
        changed = changed or did
        text, did = replace_once(
            text,
            "def run():\n    path_queue = queue.Queue()",
            "def run():\n    _die_with_parent()\n    path_queue = queue.Queue()",
            "die-with-parent call",
        )
        changed = changed or did

    if "failed to bind" not in text:
        old = "    def run_server(): bottle.run(app, host='0.0.0.0', port=BPY_PORT, server='tornado')"
        new = '''    def run_server():
        try:
            bottle.run(app, host='0.0.0.0', port=BPY_PORT, server='tornado')
        except OSError as exc:
            import sys
            print(f"[SERVER] failed to bind {BPY_PORT}: {exc}", file=sys.stderr, flush=True)
            os._exit(1)'''
        text, did = replace_once(text, old, new, "bpy_server bind")
        changed = changed or did

    if changed and text != original:
        write(path, text)
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description="Patch SkinTokens bpy_server lifecycle")
    parser.add_argument("src", help="SkinTokens checkout root")
    args = parser.parse_args()

    root = os.path.abspath(args.src)
    demo = os.path.join(root, "demo.py")
    spec = os.path.join(root, "src", "server", "spec.py")
    server = os.path.join(root, "src", "server", "bpy_server.py")
    for path in (demo, spec, server):
        if not os.path.isfile(path):
            raise SystemExit(f"patch-bpy-lifecycle: missing {path}")

    changes = {
        "demo.py": patch_demo(demo),
        "src/server/spec.py": patch_spec(spec),
        "src/server/bpy_server.py": patch_bpy_server(server),
    }
    for name, changed in changes.items():
        print(f"  {name}: {'patched' if changed else 'already ok'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
