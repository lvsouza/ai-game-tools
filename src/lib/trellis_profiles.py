"""Quality-preserving work profiles for TRELLIS.2 image-to-3D jobs.

The ``current`` profile reproduces the pre-profile behaviour exactly: no extra
flags, no environment overrides.  ``auto`` keeps ``current`` whenever the
machine can run it and only enables lossless memory options (tiled decoding,
CPU BVH) or, when the hardware truly cannot fit, one of the degraded profiles.
"""

from __future__ import annotations

import glob
import os
import shutil
import subprocess
from dataclasses import dataclass

PROFILE_CHOICES = ("auto", "current", "economy", "emergency")

# Decimal GB, matching how GPUs and RAM are advertised.  Thresholds include a
# small tolerance because 8 GB cards usually report ~8.5 GB and 6 GB ~6.4 GB.
_TIGHT_VRAM = 5.5
_STANDARD_VRAM = 7.5
_HIGH_VRAM = 12.0
_STANDARD_RAM = 7.5
_HIGH_RAM = 16.0
_LOW_VRAM = 3.5
_LOW_RAM = 5.5


@dataclass(frozen=True)
class Capacity:
    vram_gb: float | None = None
    ram_gb: float | None = None
    vendor: str = "unknown"


@dataclass(frozen=True)
class WorkPlan:
    requested: str
    profile: str
    tier: str
    reason: str = ""
    texture_cap: int | None = None
    faces_cap: int | None = None
    pipeline_cap: str | None = None
    resolution_cap: int | None = None
    lossless_tiles: str | None = None
    decode_tile_voxels: int | None = None
    bvh: str | None = None

    @property
    def lossless(self) -> bool:
        return self.profile == "current"


def _env_float(name: str) -> float | None:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if value > 0 else None


def _amd_vram_bytes() -> int | None:
    best: int | None = None
    for path in sorted(glob.glob("/sys/class/drm/card*/device/mem_info_vram_total")):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                value = int(handle.read().strip())
        except (OSError, ValueError):
            continue
        if value > 0 and (best is None or value > best):
            best = value
    return best


def _nvidia_vram_bytes() -> int | None:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        proc = subprocess.run(
            [exe, "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=3.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    best: int | None = None
    for line in (proc.stdout or "").splitlines():
        try:
            mib = float(line.strip())
        except ValueError:
            continue
        value = int(mib * 1024 * 1024)
        if value > 0 and (best is None or value > best):
            best = value
    return best


def _ram_bytes() -> int | None:
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        return None
    return None


def detect_capacity() -> Capacity:
    """Best-effort GPU/RAM capacity; env overrides are used by tests/benchmarks."""
    vram_gb = _env_float("AIGAMETOOLS_VRAM_GB")
    vendor = "unknown"
    if vram_gb is None:
        nvidia = _nvidia_vram_bytes()
        if nvidia:
            vram_gb = nvidia / 1e9
            vendor = "nvidia"
        else:
            amd = _amd_vram_bytes()
            if amd:
                vram_gb = amd / 1e9
                vendor = "amd"
    ram_gb = _env_float("AIGAMETOOLS_RAM_GB")
    if ram_gb is None:
        ram = _ram_bytes()
        if ram:
            ram_gb = ram / 1e9
    return Capacity(vram_gb=vram_gb, ram_gb=ram_gb, vendor=vendor)


def capacity_tier(capacity: Capacity) -> str:
    vram, ram = capacity.vram_gb, capacity.ram_gb
    if vram is None or ram is None:
        return "unknown"
    if vram >= _HIGH_VRAM and ram >= _HIGH_RAM:
        return "high"
    if vram >= _STANDARD_VRAM and ram >= _STANDARD_RAM:
        return "standard"
    if vram >= _TIGHT_VRAM and ram >= _STANDARD_RAM:
        return "tight"
    if vram >= _LOW_VRAM and ram >= _LOW_RAM:
        return "low"
    return "minimal"


def _lossless(plan_profile: str, tier: str) -> dict[str, object]:
    return {
        "lossless_tiles": "force",
        "decode_tile_voxels": 250_000 if plan_profile == "emergency" else 500_000,
        "bvh": "cpu",
    }


def _economy(reason: str) -> WorkPlan:
    return WorkPlan(
        requested="economy",
        profile="economy",
        tier="manual",
        reason=reason,
        texture_cap=1024,
        faces_cap=100_000,
        **_lossless("economy", "manual"),  # type: ignore[arg-type]
    )


def _emergency(reason: str) -> WorkPlan:
    return WorkPlan(
        requested="emergency",
        profile="emergency",
        tier="manual",
        reason=reason,
        texture_cap=1024,
        faces_cap=50_000,
        pipeline_cap="512",
        resolution_cap=512,
        **_lossless("emergency", "minimal"),  # type: ignore[arg-type]
    )


def resolve_work_profile(requested: str | None, capacity: Capacity | None = None) -> WorkPlan:
    """Resolve a requested profile into concrete caps and lossless memory flags."""
    name = str(requested or "current").strip().lower()
    if name not in PROFILE_CHOICES:
        raise ValueError(
            f"unknown work profile '{requested}' (use one of: {', '.join(PROFILE_CHOICES)})"
        )
    if name == "current":
        return WorkPlan(requested=name, profile="current", tier="current")

    if name == "economy":
        return _economy("selected")
    if name == "emergency":
        return _emergency("selected")

    # auto
    cap = capacity or detect_capacity()
    tier = capacity_tier(cap)
    if tier in ("high", "standard", "unknown"):
        return WorkPlan(requested=name, profile="current", tier=tier, reason="fits current profile")
    if tier == "tight":
        # 6 GB VRAM / 8 GB RAM: keep the exact current sampling and export
        # settings, only turn on lossless memory options.
        return WorkPlan(
            requested=name,
            profile="current",
            tier=tier,
            reason="tight memory: lossless memory options",
            **_lossless("current", tier),  # type: ignore[arg-type]
        )
    if tier == "low":
        plan = _economy("low memory: texture/face caps")
        return WorkPlan(
            requested=name,
            profile=plan.profile,
            tier=tier,
            reason=plan.reason,
            texture_cap=plan.texture_cap,
            faces_cap=plan.faces_cap,
            pipeline_cap=plan.pipeline_cap,
            resolution_cap=plan.resolution_cap,
            lossless_tiles=plan.lossless_tiles,
            decode_tile_voxels=plan.decode_tile_voxels,
            bvh=plan.bvh,
        )
    plan = _emergency("minimal memory: emergency caps")
    return WorkPlan(
        requested=name,
        profile=plan.profile,
        tier=tier,
        reason=plan.reason,
        texture_cap=plan.texture_cap,
        faces_cap=plan.faces_cap,
        pipeline_cap=plan.pipeline_cap,
        resolution_cap=plan.resolution_cap,
        lossless_tiles=plan.lossless_tiles,
        decode_tile_voxels=plan.decode_tile_voxels,
        bvh=plan.bvh,
    )
