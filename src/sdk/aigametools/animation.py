"""Generated tool functions (aigametools.animation)."""

from __future__ import annotations

from ._tools import call_tool

def retarget(*args, **kwargs):
    """Call `animation.retarget` (Retarget)."""
    return call_tool("animation.retarget", *args, **kwargs)

def create(*args, **kwargs):
    """Call `animation.create` (Animation)."""
    return call_tool("animation.create", *args, **kwargs)

def ardy(*args, **kwargs):
    """Call `animation.ardy` (ARDY motion)."""
    return call_tool("animation.ardy", *args, **kwargs)
