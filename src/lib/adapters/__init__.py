"""Tool execution adapters.

Each adapter turns the `tools.json` contract into the argv/env of the tool
engine. Tools without a native adapter are invoked through their runtime
launcher while they are being migrated.
"""

from __future__ import annotations

from .base import AdapterContext, ToolAdapter, ToolCommand

_NATIVE: dict[str, type[ToolAdapter]] = {}


def register(tool: str):
    def decorator(cls):
        cls.tool = tool
        _NATIVE[tool] = cls
        return cls

    return decorator


def native_adapter_for(tool: str) -> ToolAdapter | None:
    cls = _NATIVE.get(tool)
    return cls() if cls is not None else None


def native_tools() -> set[str]:
    return set(_NATIVE)


# Import native adapters so they register themselves.
from . import acestepmusic, ardy, audioeditor, birefnet, character, fluximage, meshtools, mosssfx, pipertts, skintokensrig, treegen, trellis2model  # noqa: E402,F401
