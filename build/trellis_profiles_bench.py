#!/usr/bin/env python3
"""End-to-end bench for TRELLIS.2 work profiles through the dev UI API.

Runs the same input image and seed with each requested work profile, downloads
the generated GLB and records comparable metrics (bytes, geometry counts,
warnings, SHA-256).  It talks to the running aigametools dev backend, so the
real TRELLIS.2 runtime in the container does the generation.

Example (dev container backend on :7861):

    python3 build/trellis_profiles_bench.py \
      --base http://127.0.0.1:7861 \
      --image .dev-workspace/.aigametools/uploads/<image>.png \
      --profiles current economy
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def request(base: str, method: str, path: str, payload: Any = None, raw: bytes | None = None,
            headers: dict[str, str] | None = None) -> tuple[int, Any]:
    data = raw
    hdrs = dict(headers or {})
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(base + path, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = resp.read()
            ctype = resp.headers.get("Content-Type", "")
            if "json" in ctype:
                return resp.status, json.loads(body.decode("utf-8"))
            return resp.status, body
    except urllib.error.HTTPError as exc:
        body = exc.read()
        try:
            return exc.code, json.loads(body.decode("utf-8"))
        except Exception:
            return exc.code, body.decode("utf-8", "replace")


def upload_image(base: str, image: Path) -> str:
    data = image.read_bytes()
    query = urllib.parse.urlencode({"filename": image.name})
    status, body = request(
        base, "POST", f"/api/upload?{query}", raw=data,
        headers={"X-Filename": image.name, "Content-Type": "application/octet-stream"},
    )
    if status not in (200, 201) or not isinstance(body, dict):
        raise RuntimeError(f"upload failed ({status}): {body}")
    path = body.get("path")
    if not path:
        raise RuntimeError(f"upload response without path: {body}")
    return str(path)


def wait_job(base: str, job_id: str, timeout: float) -> dict[str, Any]:
    deadline = time.time() + timeout
    while time.time() < deadline:
        status, body = request(base, "GET", f"/api/jobs/{job_id}")
        if status != 200 or not isinstance(body, dict):
            raise RuntimeError(f"job poll failed ({status}): {body}")
        state = str(body.get("status") or "")
        if state in ("done", "error", "canceled", "interrupted"):
            return body
        time.sleep(2.0)
    return {"id": job_id, "status": "timeout"}


def glb_stats(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    out: dict[str, Any] = {
        "file": str(path), "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    if len(data) < 20 or data[:4] != b"glTF":
        out["valid_glb"] = False
        return out
    out["valid_glb"] = True
    total = struct.unpack_from("<I", data, 8)[0]
    offset = 12
    doc = None
    while offset + 8 <= min(len(data), total + 8):
        length, kind = struct.unpack_from("<II", data, offset)
        offset += 8
        chunk = data[offset:offset + length]
        offset += length
        if kind == 0x4E4F534A:
            doc = json.loads(chunk.decode("utf-8").rstrip("\x00 "))
            break
    if not doc:
        return out
    accessors = doc.get("accessors") or []
    vertices = faces = 0
    for mesh in doc.get("meshes") or []:
        for primitive in mesh.get("primitives") or []:
            pos = (primitive.get("attributes") or {}).get("POSITION")
            if isinstance(pos, int) and pos < len(accessors):
                vertices += int(accessors[pos].get("count") or 0)
            indices = primitive.get("indices")
            if isinstance(indices, int) and indices < len(accessors):
                faces += int(accessors[indices].get("count") or 0) // 3
            else:
                if isinstance(pos, int) and pos < len(accessors):
                    faces += int(accessors[pos].get("count") or 0) // 3
    out.update({
        "vertices": vertices,
        "faces": faces,
        "materials": len(doc.get("materials") or []),
        "textures": len(doc.get("textures") or []),
        "images": len(doc.get("images") or []),
        "animations": len(doc.get("animations") or []),
    })
    return out


def run_profile(
    base: str, image_path: str, profile: str, out_dir: Path, *,
    tool: str, values_extra: dict[str, Any], timeout: float,
    label: str | None = None,
) -> dict[str, Any]:
    values = {
        "image": image_path,
        "work_profile": profile,
        **values_extra,
    }
    status, job = request(base, "POST", "/api/jobs", payload={
        "tool": tool, "values": values, "advanced": "",
    })
    if status not in (200, 201) or not isinstance(job, dict):
        return {"profile": profile, "status": "submit_error", "detail": job}
    job_id = str(job.get("id") or "")
    print(f"[{profile}] submitted {job_id}", flush=True)
    detail = wait_job(base, job_id, timeout)
    state = detail.get("status")
    result: dict[str, Any] = {
        "profile": profile, "job": job_id, "status": state,
        "error": detail.get("error"),
        "created": detail.get("created"), "started": detail.get("started"),
        "finished": detail.get("finished"),
    }
    if state != "done":
        logs = detail.get("log") or []
        if logs:
            result["log_tail"] = [entry.get("text") for entry in logs[-8:]]
        return result

    artifacts = [a for a in (detail.get("artifacts") or [])
                 if a.get("type") == "model" and not a.get("internal")]
    primary = next((a for a in artifacts if a.get("primary")), None) or (artifacts[0] if artifacts else None)
    if not primary:
        result["status"] = "no_artifact"
        return result
    url = str(primary.get("url") or "")
    status, blob = request(base, "GET", url)
    if status != 200 or not isinstance(blob, (bytes, bytearray)):
        result["status"] = "download_error"
        result["download"] = f"{status}"
        return result
    name = str(primary.get("name") or f"{profile}.glb")
    target = out_dir / f"{label or profile}-{tool.replace('.', '_')}-{name}"
    target.write_bytes(bytes(blob))
    result["artifact"] = glb_stats(target)
    result["artifact"]["name"] = name
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--base", default="http://127.0.0.1:7861")
    parser.add_argument("--image", required=True, help="input image (host path)")
    parser.add_argument("--profiles", default="current,economy")
    parser.add_argument("--tool", default="model3d.create",
                        choices=["model3d.create", "model3d.shape", "model3d.texture"])
    parser.add_argument("--out", default=str(ROOT / ".dev-workspace" / "trellis-profiles"))
    parser.add_argument("--pipeline", default="512")
    parser.add_argument("--seed", default=42, type=int)
    parser.add_argument("--steps", default=None, type=int)
    parser.add_argument("--texture-size", default=None)
    parser.add_argument("--faces", default=None, type=int)
    parser.add_argument("--decimation", default=None, type=int)
    parser.add_argument("--timeout", default=1200.0, type=float)
    args = parser.parse_args(argv)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    image = Path(args.image)
    if not image.is_file():
        raise SystemExit(f"input image not found: {image}")
    image_path = upload_image(args.base.rstrip("/"), image)
    extras: dict[str, Any] = {"pipeline": args.pipeline, "seed": args.seed}
    if args.steps is not None:
        extras["steps"] = args.steps
    if args.texture_size is not None:
        extras["texture_size"] = str(args.texture_size)
    if args.faces is not None:
        extras["faces"] = args.faces
    if args.decimation is not None:
        extras["decimation"] = args.decimation
    if args.tool == "model3d.shape":
        extras.setdefault("mode", "staged")

    results = []
    for profile in [item.strip() for item in args.profiles.split(",") if item.strip()]:
        results.append(run_profile(
            args.base.rstrip("/"), image_path, profile, out_dir,
            tool=args.tool, values_extra=extras, timeout=args.timeout,
        ))
    summary = {
        "tool": args.tool, "image": str(image), "uploaded": image_path,
        "base": args.base, "results": results,
    }
    summary_path = out_dir / "bench-summary.json"
    summary_path.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    return 0 if all(r.get("status") == "done" and (r.get("artifact") or {}).get("valid_glb") for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
