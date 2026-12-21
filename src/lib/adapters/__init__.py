"""Tool execution adapters.

Each adapter turns a `tools.json` step (`exec` spec) into the argv prefix of the
tool engine. Tools without a native adapter are invoked through their runtime
launcher while they are being migrated.
"""

from __future__ import annotations

from runtime import ToolRuntime

_NATIVE: dict[str, type] = {}


def register(tool: str):
    def decorator(cls):
        cls.tool = tool
        _NATIVE[tool] = cls
        return cls

    return decorator


class LegacyAdapter:
    """Calls the tool launcher installed by the runtime recipe."""

    tool = ""

    def argv_prefix(self, runtime: ToolRuntime, spec: dict) -> list[str]:
        return [runtime.binary(self.tool)] + [str(arg) for arg in (spec.get("args") or [])]


def argv_prefix(runtime: ToolRuntime, tool: str, spec: dict) -> list[str]:
    native = _NATIVE.get(tool)
    if native is not None:
        return native().argv_prefix(runtime, spec)
    legacy = LegacyAdapter()
    legacy.tool = tool
    return legacy.argv_prefix(runtime, spec)


def native_tools() -> set[str]:
    return set(_NATIVE)


# Import native adapters so they register themselves.
from . import meshtools  # noqa: E402,F401
