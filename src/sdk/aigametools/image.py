"""Generated tool functions (aigametools.image)."""

from __future__ import annotations

from ._tools import call_tool

def create(*args, **kwargs):
    """Call `image.create` (Image creation)."""
    return call_tool("image.create", *args, **kwargs)

def edit(*args, **kwargs):
    """Call `image.edit` (Image editing)."""
    return call_tool("image.edit", *args, **kwargs)
