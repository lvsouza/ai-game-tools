"""Generated tool functions (aigametools.animation)."""

from __future__ import annotations

from ._docs import tool_doc
from ._tools import call_tool

def retarget(*args, **kwargs):
    """Call animation.retarget (see aigametools.help("animation.retarget"))."""
    return call_tool("animation.retarget", *args, **kwargs)

def create(*args, **kwargs):
    """Call animation.create (see aigametools.help("animation.create"))."""
    return call_tool("animation.create", *args, **kwargs)

def ardy(*args, **kwargs):
    """Call animation.ardy (see aigametools.help("animation.ardy"))."""
    return call_tool("animation.ardy", *args, **kwargs)


retarget.__doc__ = tool_doc("animation.retarget")
create.__doc__ = tool_doc("animation.create")
ardy.__doc__ = tool_doc("animation.ardy")
