#!/usr/bin/env python3
"""CLI job recorder for the history shared with the UI.

Invoked by the dispatcher (`aigametools`) for every generation with `-o`:

  record_job.py --ui-tool image.create --bin /path/fluximage \
      --ui-label "Image (FLUX.2 Klein)" -- <user args...>

Two modes (decided by the heartbeat in <data_dir>/server.json):

- **submit** (UI open): writes `meta.json` with status `queued` and follows it —
  the UI server adopts the job into the shared queue, runs it and publishes the
  artifacts; the CLI prints position/state at each step and the results at the end.
- **local** (no UI): takes the exclusive execution lock (`queue.lock`),
  runs the binary with output passthrough, writes logs/artifacts/meta —
  the queue stays serialized across CLIs and with the server.

Disable with AIGAMETOOLS_RECORD_JOBS=0 or `--no-record` (the dispatcher does not
call this script). UI jobs pass `AIGAMETOOLS_RECORD_JOBS=0` and never
reach this point (no double recording).
"""

from __future__ import annotations

import fcntl
import fnmatch
import json
import mimetypes
import os
import subprocess
import sys
import threading
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

TERMINAL = ("done", "error", "canceled", "interrupted")
HEARTBEAT_MAX_AGE = 12.0  # server beats every ~2s
QUEUE_PAGE_LOG_LINES = 2000


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log(text: str) -> None:
    print(text, flush=True)


def file_size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def find_tools_json() -> Path | None:
    home = os.environ.get("AIGAMETOOLS_HOME", "")
    candidates = [
        Path(home) / "ui" / "tools.json" if home else None,
        Path(__file__).resolve().parent.parent / "ui" / "tools.json",
        Path(os.getcwd()) / "tools.json",
    ]
    for candidate in candidates:
        if candidate and candidate.is_file():
            return candidate
    return None


_NAMING_MODULE = None


def naming_module():
    global _NAMING_MODULE
    if _NAMING_MODULE is not None:
        return _NAMING_MODULE
    import importlib.util

    candidates = [
        Path(__file__).resolve().parent / "naming.py",
        Path(os.environ.get("AIGAMETOOLS_HOME", "") or ".") / "cli" / "naming.py",
        Path(__file__).resolve().parent.parent / "cli" / "naming.py",
    ]
    for candidate in candidates:
        if not candidate.is_file():
            continue
        spec = importlib.util.spec_from_file_location("aigametools_naming", candidate)
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _NAMING_MODULE = module
        return module
    return None


def find_output_arg(args: list[str], output_flags: tuple[str, ...]) -> str | None:
    for index, arg in enumerate(args):
        for flag in output_flags:
            if arg == flag and index + 1 < len(args):
                return args[index + 1]
            if arg.startswith(flag + "="):
                return arg.split("=", 1)[1]
    return None


def output_flags_for(tool_cfg: dict) -> tuple[str, ...]:
    arg = (tool_cfg.get("output") or {}).get("arg") or "-o"
    return (arg, "--output", "--output-file")


def snapshot_env(tool_slug: str) -> dict[str, str]:
    """Relevant setup_env + GPU exports, so the server can re-run the job."""
    prefixes = (f"{tool_slug.upper()}_", "AIGAMETOOLS_")
    keep_keys = {
        "PATH", "LD_LIBRARY_PATH", "TMPDIR", "HOME", "XDG_DATA_HOME",
        "HSA_OVERRIDE_GFX_VERSION", "HIP_VISIBLE_DEVICES", "GPU_ARCH",
        "PYTORCH_ROCM_ARCH", "AMDGPU_TARGETS", "HCC_AMDGPU_TARGET",
        "ROCR_VISIBLE_DEVICES", "VK_ICD_FILENAMES", "VK_DRIVER_FILES",
    }
    env: dict[str, str] = {}
    for key, value in os.environ.items():
        if key.startswith(prefixes) or key in keep_keys:
            env[key] = value
    return env


def artifact_spec(rel: str, patterns: list[dict]) -> dict | None:
    basename = os.path.basename(rel)
    for spec in patterns:
        glob = str(spec.get("glob") or "")
        if glob and (fnmatch.fnmatch(rel, glob) or fnmatch.fnmatch(basename, glob)):
            return spec
    return None


def artifact_type(rel: str, patterns: list[dict]) -> str:
    spec = artifact_spec(rel, patterns)
    return str((spec or {}).get("type") or "file")


def artifact_internal(rel: str, patterns: list[dict]) -> bool:
    spec = artifact_spec(rel, patterns)
    if spec is not None and spec.get("internal"):
        return True
    lower = os.path.basename(rel).lower()
    return (
        lower.endswith(".json")
        or lower.endswith("-input.png")
        or lower.endswith("-preview.png")
        or lower.endswith("-thumbnail.png")
    )


TITLE_MAX_LEN = 56
UUID_PREFIX_RE = re.compile(r"^[0-9a-f]{32}-", re.IGNORECASE)


def clean_job_title(text: object) -> str:
    line = " ".join(str(text or "").split()).strip(" -–—:;,.")
    if len(line) <= TITLE_MAX_LEN:
        return line
    cut = line[: TITLE_MAX_LEN - 1]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" -–—:;,.") + "…"


def _arg_value(args: list[str], flag: str) -> str | None:
    for index, token in enumerate(args):
        if token == flag and index + 1 < len(args):
            return args[index + 1]
        if token.startswith(flag + "="):
            return token.split("=", 1)[1]
    return None


def _coerce_field_value(field: dict, raw: str) -> object:
    kind = field.get("type")
    if kind in ("number", "integer"):
        try:
            return int(raw) if kind == "integer" else float(raw)
        except ValueError:
            return raw
    return raw


ACTION_TOKENS = {
    "generate", "gen", "create", "cleanup", "clean", "lod", "levels",
    "retarget", "anim", "animation", "rig", "speak", "music", "effect",
    "shape", "texture", "background", "edit", "cover", "repaint",
    "manual", "preset", "rigmanual",
}


def strip_action_tokens(args: list[str]) -> list[str]:
    tokens = list(args)
    while tokens and not tokens[0].startswith("-") and tokens[0] in ACTION_TOKENS:
        tokens = tokens[1:]
    return tokens


def values_from_args(tool_cfg: dict, args: list[str]) -> dict:
    """Rebuild the used fields from the CLI arguments.

    The dispatcher includes the action name (e.g. ``generate`` or
    ``animation create``) before the user arguments; those tokens are not
    positional field values.
    """
    fields = tool_cfg.get("fields") or []
    by_flag = {
        str(field.get("arg")): field
        for field in fields
        if field.get("arg")
    }
    output_flags = set(output_flags_for(tool_cfg))
    tokens = strip_action_tokens(args)
    values: dict = {}
    positional: list[str] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token == "--":
            positional.extend(tokens[index + 1 :])
            break
        if token.startswith("-"):
            flag, sep, inline = token.partition("=")
            field = by_flag.get(flag)
            if field is not None:
                name = str(field.get("name"))
                if field.get("type") == "checkbox":
                    values[name] = True
                elif sep:
                    values[name] = _coerce_field_value(field, inline)
                elif index + 1 < len(tokens):
                    index += 1
                    values[name] = _coerce_field_value(field, tokens[index])
            elif flag in output_flags:
                if not sep and index + 1 < len(tokens):
                    index += 1
            elif not sep and index + 1 < len(tokens) and not tokens[index + 1].startswith("-"):
                index += 1
            index += 1
            continue
        positional.append(token)
        index += 1
    positional_fields = [field for field in fields if field.get("positional")]
    for field, raw in zip(positional_fields, positional):
        values[str(field.get("name"))] = _coerce_field_value(field, raw)
    return values


def derive_job_title(tool_cfg: dict, args: list[str], fallback: str) -> str:
    fields = tool_cfg.get("fields") or []
    field_by_name = {str(item.get("name") or ""): item for item in fields}
    tokens = strip_action_tokens(args)
    for name in ("prompt", "text", "sample_query", "lyrics"):
        field = field_by_name.get(name)
        if not field:
            continue
        flag = field.get("arg") or f"--{name.replace('_', '-')}"
        value = _arg_value(tokens, str(flag))
        if value:
            title = clean_job_title(value)
            if title:
                return title
    flags = {
        str(field.get("arg"))
        for field in fields
        if field.get("arg")
    } | set(output_flags_for(tool_cfg))
    positional: list[str] = []
    skip_next = False
    for token in tokens:
        if skip_next:
            skip_next = False
            continue
        if token == "--":
            continue
        if token.startswith("-"):
            if token in flags:
                skip_next = True
            continue
        positional.append(token)
    for name in ("prompt", "text", "sample_query", "lyrics"):
        field = field_by_name.get(name)
        if field and field.get("positional") and positional:
            title = clean_job_title(positional[0])
            if title:
                return title
    keywords = ("prompt", "text", "description", "lyrics", "lyric", "instruction", "query", "name")
    for field in fields:
        if field.get("type") not in ("textarea", "text"):
            continue
        name = str(field.get("name") or "")
        label = str(field.get("label") or "").lower()
        if not any(key in name.lower() or key in label for key in keywords):
            continue
        flag = field.get("arg") or f"--{name.replace('_', '-')}"
        value = _arg_value(tokens, str(flag))
        if value:
            title = clean_job_title(value)
            if title:
                return title
    for field in fields:
        if field.get("type") != "file":
            continue
        flag = field.get("arg")
        value = _arg_value(tokens, str(flag)) if flag else (positional[0] if positional else None)
        if value:
            base = UUID_PREFIX_RE.sub("", os.path.basename(value))
            stem = os.path.splitext(base)[0] or base
            title = clean_job_title(stem)
            if title:
                return title
    return clean_job_title(fallback) or fallback


class JobRecorder:
    def __init__(self, ui_tool: str, tool_bin: str, ui_label: str, args: list[str]) -> None:
        self.ui_tool = ui_tool
        self.tool_bin = tool_bin
        self.ui_label = ui_label
        self.args = args
        self.data_dir = os.path.abspath(
            os.environ.get("AIGAMETOOLS_DATA_DIR")
            or os.path.join(os.path.expanduser("~"), ".local", "share", "aigametools")
        )
        self.workspace = os.path.abspath(
            os.environ.get("AIGAMETOOLS_WORKSPACE") or os.getcwd()
        )
        self.outputs_dir = os.path.join(self.workspace, ".aigametools", "outputs")
        self.jobs_dir = os.path.join(self.data_dir, "jobs")
        os.makedirs(self.jobs_dir, exist_ok=True)
        self.tools_json = find_tools_json()
        self.tool_cfg: dict = {}
        if self.tools_json:
            try:
                config = json.loads(self.tools_json.read_text(encoding="utf-8"))
                self.tool_cfg = (config.get("tools") or {}).get(ui_tool, {}) or {}
            except Exception:
                self.tool_cfg = {}
        self.label = ui_label or self.tool_cfg.get("label") or ui_tool
        self.title = derive_job_title(self.tool_cfg, args, self.label)
        self.job_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
        self.job_dir = os.path.join(self.jobs_dir, self.job_id)
        self.output_arg = find_output_arg(args, output_flags_for(self.tool_cfg))
        self.patterns = list(self.tool_cfg.get("artifacts") or [])
        self._start_epoch = time.time()

    # ------------------------------------------------------------------ meta
    def base_meta(self, status: str) -> dict:
        return {
            "id": self.job_id,
            "tool": self.ui_tool,
            "label": self.label,
            "title": self.title,
            "status": status,
            "origin": "cli",
            "created": now_iso(),
            "updated": now_iso(),
            "started": None,
            "finished": None,
            "returncode": None,
            "error": None,
            "values": values_from_args(self.tool_cfg, self.args),
            "advanced": "",
            "command": [self.tool_bin] + self.args,
            "output": self.output_arg,
            "cli_env": snapshot_env(os.path.basename(self.tool_bin)),
            "job_dir": self.job_dir,
            "workspace": self.workspace,
            "outputs_dir": self.outputs_dir,
            "artifacts": [],
            "log": [],
            "log_version": 0,
            "log_start": 0,
            "cancel_requested": False,
        }

    def save_meta(self, meta: dict) -> None:
        os.makedirs(self.job_dir, exist_ok=True)
        path = os.path.join(self.job_dir, "meta.json")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(meta, handle, indent=1, ensure_ascii=False)
        os.replace(tmp, path)

    def read_meta(self) -> dict | None:
        try:
            with open(os.path.join(self.job_dir, "meta.json"), encoding="utf-8") as handle:
                return json.load(handle)
        except Exception:
            return None

    # ------------------------------------------------------------- heartbeat
    def server_alive(self) -> bool:
        try:
            with open(os.path.join(self.data_dir, "server.json"), encoding="utf-8") as handle:
                data = json.load(handle)
            stamp = data.get("time") or ""
            server_time = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            age = (datetime.now(timezone.utc) - server_time).total_seconds()
            return age <= HEARTBEAT_MAX_AGE
        except Exception:
            return False

    # -------------------------------------------------------------- artifacts
    def publish(self, meta: dict) -> list[str]:
        """Publish the result into the workspace and return absolute paths.

        Auxiliary files are only included when created during the job
        (mtime >= start): this avoids publishing old files that happen to sit
        in the same directory as the user's `-o` output.
        """
        os.makedirs(self.outputs_dir, exist_ok=True)
        started = self._start_epoch
        slug = self.ui_tool.replace(".", "-")
        paths: list[str] = []
        primary = os.path.abspath(meta.get("output") or "") if meta.get("output") else ""
        out_dir = os.path.dirname(primary) if primary else ""
        sources: list[tuple[str, str, bool]] = []
        if out_dir and os.path.isdir(out_dir):
            if primary and os.path.isfile(primary):
                sources.append((os.path.basename(primary), primary, True))
            for name in sorted(os.listdir(out_dir)):
                candidate = os.path.join(out_dir, name)
                if candidate == primary or not os.path.isfile(candidate):
                    continue
                if not any(fnmatch.fnmatch(name, str(spec.get("glob") or "")) for spec in self.patterns):
                    continue
                if os.path.getmtime(candidate) < started - 5:
                    continue
                sources.append((name, candidate, False))
            if sources and not any(item[2] for item in sources):
                name, src, _ = sources[0]
                sources[0] = (name, src, True)

        planned: list[dict] = []
        module = naming_module()
        for name, src, is_primary in sources:
            atype = artifact_type(name, self.patterns)
            planned.append(
                {
                    "rel": name,
                    "path": src,
                    "primary": is_primary,
                    "artifact_type": atype,
                    "internal": artifact_internal(name, self.patterns) and not is_primary,
                    "ext": os.path.splitext(src)[1],
                    "nameable": bool(
                        module and module.nameable_asset(self.ui_tool, name, atype)
                    ),
                }
            )
        asset_names: dict[str, str] = {}
        if meta.get("status") == "done" and planned and module is not None:
            try:
                job_name, asset_names = module.generate_names(
                    self.ui_tool,
                    self.tool_cfg,
                    meta.get("values") or {},
                    planned,
                    data_dir=self.data_dir,
                    runtimes_dir=os.environ.get("AIGAMETOOLS_RUNTIMES_DIR"),
                    tools_dir=os.environ.get("AIGAMETOOLS_TOOLS_DIR"),
                    log=log,
                )
            except Exception as exc:
                log(f"warning: AI naming unavailable: {exc}")
                asset_names = {}
            else:
                if job_name:
                    meta["title"] = job_name
                    meta["title_source"] = "ai"

        for index, (name, src, is_primary) in enumerate(sources):
            ext = os.path.splitext(src)[1]
            atype = artifact_type(name, self.patterns)
            asset_slug = asset_names.get(name) if planned[index].get("nameable") else None
            if asset_slug:
                final = f"{asset_slug}{ext}" if ext else asset_slug
            elif is_primary:
                final = f"{slug}-{self.job_id}{ext}"
            else:
                stem, aux_ext = os.path.splitext(name)
                final = f"{slug}-{self.job_id}-{stem}{aux_ext or ext}"
            stem, final_ext = os.path.splitext(final)
            target = os.path.join(self.outputs_dir, final)
            n = 2
            while os.path.exists(target):
                target = os.path.join(
                    self.outputs_dir, f"{stem}-{n}{final_ext or ext}"
                )
                n += 1
            try:
                import shutil

                shutil.copy2(src, target)
            except OSError as exc:
                log(f"warning: failed to publish {name}: {exc}")
                continue
            artifact = {
                "name": os.path.basename(target),
                "path": os.path.abspath(target),
                "type": atype,
                "internal": bool(planned[index].get("internal")),
                "size": file_size(target),
                "mime": mimetypes.guess_type(target)[0] or "application/octet-stream",
                "url": f"/api/jobs/{self.job_id}/files/{os.path.basename(target)}",
                "primary": is_primary,
            }
            if asset_slug:
                artifact["title"] = asset_slug
                artifact["title_source"] = "ai"
            meta["artifacts"].append(artifact)
            paths.append(os.path.abspath(target))
        meta["artifacts"].sort(key=lambda a: (not a.get("primary"), a["name"]))
        return paths

    def build_log(self, stdout_path: str, stderr_path: str) -> None:
        entries = []
        try:
            with open(stdout_path, encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    entries.append({"n": len(entries), "stream": "stdout", "text": line.rstrip("\n")})
            with open(stderr_path, encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    entries.append({"n": len(entries), "stream": "stderr", "text": line.rstrip("\n")})
        except OSError:
            pass
        meta = self.read_meta() or {}
        meta["log"] = entries[:QUEUE_PAGE_LOG_LINES]
        meta["log_version"] = len(meta["log"])
        self.save_meta(meta)

    # ------------------------------------------------------------------ local
    def run_local(self) -> int:
        """Run under the queue lock (serialized with the server and other CLIs)."""
        os.makedirs(self.job_dir, exist_ok=True)
        lock_path = os.path.join(self.data_dir, "queue.lock")
        meta = self.base_meta("queued")
        self.save_meta(meta)
        log(f"recorded: {self.job_id} · {self.label}")

        lock_handle = open(lock_path, "w")
        log("waiting for the queue…")
        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
        try:
            meta = self.read_meta() or meta
            if meta.get("status") in TERMINAL:
                # the server adopted it and already finished while we waited
                return self.finish_from_meta(meta)
            meta["status"] = "running"
            meta["started"] = now_iso()
            meta["updated"] = meta["started"]
            self.save_meta(meta)
            return self.execute(meta)
        finally:
            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)
            lock_handle.close()

    def execute(self, meta: dict) -> int:
        stdout_path = os.path.join(self.job_dir, "stdout.log")
        stderr_path = os.path.join(self.job_dir, "stderr.log")
        started = time.time()
        process = subprocess.Popen(
            [self.tool_bin] + self.args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=os.environ.copy(),
            cwd=os.getcwd(),
            text=True,
            bufsize=1,
        )

        def pump(stream, console, file, stream_name):
            with open(file, "w", encoding="utf-8", errors="replace") as out:
                for line in iter(stream.readline, ""):
                    out.write(line)
                    console.write(line)
                    console.flush()

        t_out = threading.Thread(target=pump, args=(process.stdout, sys.stdout, stdout_path, "stdout"), daemon=True)
        t_err = threading.Thread(target=pump, args=(process.stderr, sys.stderr, stderr_path, "stderr"), daemon=True)
        t_out.start()
        t_err.start()
        rc = process.wait()
        t_out.join(timeout=5)
        t_err.join(timeout=5)

        meta = self.read_meta() or meta
        meta["returncode"] = rc
        meta["finished"] = now_iso()
        meta["updated"] = meta["finished"]
        meta["duration_s"] = round(time.time() - started, 1)
        if rc == 0:
            meta["status"] = "done"
        else:
            meta["status"] = "error"
            meta["error"] = f"process exited with code {rc}"
        paths = self.publish(meta)
        self.build_log(stdout_path, stderr_path)
        if meta["status"] == "done" and paths:
            for path in paths:
                log(f"result: {path}")
        elif meta["status"] == "error":
            log(f"error: {meta.get('error')}")
        return rc

    def finish_from_meta(self, meta: dict) -> int:
        if meta.get("status") == "done":
            for artifact in meta.get("artifacts", []):
                log(f"result: {artifact.get('path')}")
            return 0
        log(f"error: {meta.get('error') or 'job ' + meta.get('status', 'finished')}")
        return 4

    # ----------------------------------------------------------------- submit
    def run_submit(self) -> int:
        meta = self.base_meta("queued")
        self.save_meta(meta)
        os.makedirs(self.job_dir, exist_ok=True)
        log(f"recorded: {self.job_id} · {self.label}")
        log("shared queue: waiting for the UI to run it… (Ctrl-C does not cancel; cancel from the UI)")

        stale_checks = 0
        last_status = "queued"
        last_position = 0
        while True:
            time.sleep(1.0)
            meta = self.read_meta() or meta
            status = meta.get("status", "queued")
            if status != last_status:
                if status == "running":
                    log("running…")
                elif status in TERMINAL:
                    break
                last_status = status
            if status == "queued":
                if not self.server_alive():
                    stale_checks += 1
                    if stale_checks >= 10:
                        log("UI server is not responding — taking over the run locally")
                        lock_handle = open(os.path.join(self.data_dir, "queue.lock"), "w")
                        try:
                            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                        except OSError:
                            # live server (or another CLI) holds the queue: keep waiting
                            lock_handle.close()
                            stale_checks = 0
                            continue
                        try:
                            if (self.read_meta() or {}).get("status") != "queued":
                                continue
                            meta = self.read_meta() or meta
                            meta["status"] = "running"
                            meta["started"] = now_iso()
                            meta["updated"] = meta["started"]
                            self.save_meta(meta)
                            return self.execute(meta)
                        finally:
                            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)
                            lock_handle.close()
                else:
                    stale_checks = 0
                    position = meta.get("queue_position") or 0
                    if position and position != last_position:
                        log(f"queue position: #{position}")
                        last_position = position
        return self.finish_from_meta(meta)


def main(argv: list[str]) -> int:
    # manual parser: argparse cannot capture the "--" separator
    ui_tool = ""
    tool_bin = ""
    ui_label = ""
    user_args: list[str] = []
    mode = "flags"
    index = 0
    while index < len(argv):
        token = argv[index]
        if mode == "rest":
            user_args.append(token)
            index += 1
            continue
        if token == "--":
            mode = "rest"
            index += 1
            continue
        if token in ("--ui-tool", "--bin", "--ui-label"):
            value = argv[index + 1] if index + 1 < len(argv) else ""
            if token == "--ui-tool":
                ui_tool = value
            elif token == "--bin":
                tool_bin = value
            else:
                ui_label = value
            index += 2
            continue
        # the first token that is not a recorder flag starts the args
        user_args = argv[index:]
        break

    if not ui_tool or not tool_bin:
        log("usage: record_job --ui-tool ID --bin PATH [--ui-label LABEL] -- <args>")
        return 2

    recorder = JobRecorder(ui_tool, os.path.abspath(tool_bin), ui_label, user_args)
    if recorder.server_alive():
        try:
            return recorder.run_submit()
        except KeyboardInterrupt:
            log("interrupted — the job stays in the UI queue; follow it in aigametools ui")
            return 130
    return recorder.run_local()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
