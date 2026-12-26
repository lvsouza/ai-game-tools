"""Generated tool functions (aigametools.image)."""

from __future__ import annotations

from ._docs import tool_doc
from ._tools import call_tool

def create(*args, **kwargs):
    """Call image.create (see aigametools.help("image.create"))."""
    return call_tool("image.create", *args, **kwargs)

def edit(*args, **kwargs):
    """Call image.edit (see aigametools.help("image.edit"))."""
    return call_tool("image.edit", *args, **kwargs)


create.__doc__ = tool_doc("image.create")
edit.__doc__ = tool_doc("image.edit")
