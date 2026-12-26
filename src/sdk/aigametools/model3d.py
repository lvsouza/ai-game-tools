"""Generated tool functions (aigametools.model3d)."""

from __future__ import annotations

from ._docs import tool_doc
from ._tools import call_tool

def create(*args, **kwargs):
    """Call model3d.create (see aigametools.help("model3d.create"))."""
    return call_tool("model3d.create", *args, **kwargs)

def shape(*args, **kwargs):
    """Call model3d.shape (see aigametools.help("model3d.shape"))."""
    return call_tool("model3d.shape", *args, **kwargs)

def texture(*args, **kwargs):
    """Call model3d.texture (see aigametools.help("model3d.texture"))."""
    return call_tool("model3d.texture", *args, **kwargs)

def background(*args, **kwargs):
    """Call model3d.background (see aigametools.help("model3d.background"))."""
    return call_tool("model3d.background", *args, **kwargs)


create.__doc__ = tool_doc("model3d.create")
shape.__doc__ = tool_doc("model3d.shape")
texture.__doc__ = tool_doc("model3d.texture")
background.__doc__ = tool_doc("model3d.background")
