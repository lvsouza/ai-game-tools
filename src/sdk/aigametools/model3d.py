"""Generated tool functions (aigametools.model3d)."""

from __future__ import annotations

from ._tools import call_tool

def create(*args, **kwargs):
    """Call `model3d.create` (Fast 3D)."""
    return call_tool("model3d.create", *args, **kwargs)

def shape(*args, **kwargs):
    """Call `model3d.shape` (3D shape)."""
    return call_tool("model3d.shape", *args, **kwargs)

def texture(*args, **kwargs):
    """Call `model3d.texture` (3D texture)."""
    return call_tool("model3d.texture", *args, **kwargs)

def background(*args, **kwargs):
    """Call `model3d.background` (Background removal)."""
    return call_tool("model3d.background", *args, **kwargs)
