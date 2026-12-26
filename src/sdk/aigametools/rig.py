"""Generated tool functions (aigametools.rig)."""

from __future__ import annotations

from ._docs import tool_doc
from ._tools import call_tool

def create(*args, **kwargs):
    """Call rig.create (see aigametools.help("rig.create"))."""
    return call_tool("rig.create", *args, **kwargs)

def manual(*args, **kwargs):
    """Call rig.manual (see aigametools.help("rig.manual"))."""
    return call_tool("rig.manual", *args, **kwargs)


create.__doc__ = tool_doc("rig.create")
manual.__doc__ = tool_doc("rig.manual")
