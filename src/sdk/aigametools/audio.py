"""Generated tool functions (aigametools.audio)."""

from __future__ import annotations

from ._docs import tool_doc
from ._tools import call_tool

def speak(*args, **kwargs):
    """Call audio.speak (see aigametools.help("audio.speak"))."""
    return call_tool("audio.speak", *args, **kwargs)

def music(*args, **kwargs):
    """Call audio.music (see aigametools.help("audio.music"))."""
    return call_tool("audio.music", *args, **kwargs)

def effect(*args, **kwargs):
    """Call audio.effect (see aigametools.help("audio.effect"))."""
    return call_tool("audio.effect", *args, **kwargs)

def editor(*args, **kwargs):
    """Call audio.editor (see aigametools.help("audio.editor"))."""
    return call_tool("audio.editor", *args, **kwargs)


speak.__doc__ = tool_doc("audio.speak")
music.__doc__ = tool_doc("audio.music")
effect.__doc__ = tool_doc("audio.effect")
editor.__doc__ = tool_doc("audio.editor")
