"""Generated tool functions (aigametools.rig)."""

from __future__ import annotations

from ._tools import call_tool

def create(*args, **kwargs):
    """Call `rig.create` (Automatic rig)."""
    return call_tool("rig.create", *args, **kwargs)

def manual(*args, **kwargs):
    """Call `rig.manual` (Manual rig)."""
    return call_tool("rig.manual", *args, **kwargs)
