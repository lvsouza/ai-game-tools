"""Generated tool functions (aigametools.mesh)."""

from __future__ import annotations

from ._tools import call_tool

def cleanup(*args, **kwargs):
    """Call `mesh.cleanup` (Mesh cleanup)."""
    return call_tool("mesh.cleanup", *args, **kwargs)

def retopo(*args, **kwargs):
    """Call `mesh.retopo` (Retopology)."""
    return call_tool("mesh.retopo", *args, **kwargs)

def inspect(*args, **kwargs):
    """Call `mesh.inspect` (Mesh report)."""
    return call_tool("mesh.inspect", *args, **kwargs)

def reattach(*args, **kwargs):
    """Call `mesh.reattach` (Reattach data)."""
    return call_tool("mesh.reattach", *args, **kwargs)

def postprocess(*args, **kwargs):
    """Call `mesh.postprocess` (Mesh repair)."""
    return call_tool("mesh.postprocess", *args, **kwargs)

def lod(*args, **kwargs):
    """Call `mesh.lod` (LODs)."""
    return call_tool("mesh.lod", *args, **kwargs)
