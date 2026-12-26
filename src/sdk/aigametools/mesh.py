"""Generated tool functions (aigametools.mesh)."""

from __future__ import annotations

from ._docs import tool_doc
from ._tools import call_tool

def cleanup(*args, **kwargs):
    """Call mesh.cleanup (see aigametools.help("mesh.cleanup"))."""
    return call_tool("mesh.cleanup", *args, **kwargs)

def retopo(*args, **kwargs):
    """Call mesh.retopo (see aigametools.help("mesh.retopo"))."""
    return call_tool("mesh.retopo", *args, **kwargs)

def inspect(*args, **kwargs):
    """Call mesh.inspect (see aigametools.help("mesh.inspect"))."""
    return call_tool("mesh.inspect", *args, **kwargs)

def reattach(*args, **kwargs):
    """Call mesh.reattach (see aigametools.help("mesh.reattach"))."""
    return call_tool("mesh.reattach", *args, **kwargs)

def postprocess(*args, **kwargs):
    """Call mesh.postprocess (see aigametools.help("mesh.postprocess"))."""
    return call_tool("mesh.postprocess", *args, **kwargs)

def lod(*args, **kwargs):
    """Call mesh.lod (see aigametools.help("mesh.lod"))."""
    return call_tool("mesh.lod", *args, **kwargs)


cleanup.__doc__ = tool_doc("mesh.cleanup")
retopo.__doc__ = tool_doc("mesh.retopo")
inspect.__doc__ = tool_doc("mesh.inspect")
reattach.__doc__ = tool_doc("mesh.reattach")
postprocess.__doc__ = tool_doc("mesh.postprocess")
lod.__doc__ = tool_doc("mesh.lod")
