"""Generated tool functions (aigametools.audio)."""

from __future__ import annotations

from ._tools import call_tool

def speak(*args, **kwargs):
    """Call `audio.speak` (Speech)."""
    return call_tool("audio.speak", *args, **kwargs)

def music(*args, **kwargs):
    """Call `audio.music` (Music)."""
    return call_tool("audio.music", *args, **kwargs)

def effect(*args, **kwargs):
    """Call `audio.effect` (Sound effect)."""
    return call_tool("audio.effect", *args, **kwargs)

def editor(*args, **kwargs):
    """Call `audio.editor` (Editor)."""
    return call_tool("audio.editor", *args, **kwargs)
