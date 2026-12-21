"""Native adapter for the Blender-based mesh tools."""

from __future__ import annotations

import os

from . import LegacyAdapter, register
from runtime import ToolRuntime

SCRIPT_BY_COMMAND = {
    "cleanup": "cleanup.py",
    "clean": "cleanup.py",
    "lod": "lod.py",
    "levels": "lod.py",
    "animation": "animation.py",
    "anim": "animation.py",
    "retarget": "animation.py",
    "rig": "rig_manual.py",
    "rigmanual": "rig_manual.py",
    "inspect": "inspect.py",
    "info": "inspect.py",
    "metadata": "inspect.py",
}


@register("meshtools")
class MeshtoolsAdapter(LegacyAdapter):
    """Runs Blender headless with the installed scripts.

    Falls back to the launcher when the Blender payload is not present (for
    example during development with a partial install).
    """

    tool = "meshtools"

    def _blender(self, runtime: ToolRuntime) -> str:
        payload = runtime.payload("meshtools")
        candidates = (
            os.path.join(payload, "blender", "blender"),
            os.path.join(payload, "blender", "blender-bin"),
            os.path.join(payload, "..", "blender", "blender"),
        )
        for candidate in candidates:
            if os.access(candidate, os.X_OK):
                return os.path.abspath(candidate)
        return ""

    def argv_prefix(self, runtime: ToolRuntime, spec: dict) -> list[str]:
        args = [str(arg) for arg in (spec.get("args") or [])]
        blender = self._blender(runtime)
        if not blender or not args:
            return super().argv_prefix(runtime, spec)
        command = args[0]
        script = SCRIPT_BY_COMMAND.get(command)
        if script is None:
            return super().argv_prefix(runtime, spec)
        scripts = os.path.join(runtime.payload("meshtools"), "scripts")
        path = os.path.join(scripts, script)
        if not os.path.isfile(path):
            return super().argv_prefix(runtime, spec)
        return [
            blender,
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            path,
            "--",
            *args[1:],
        ]
