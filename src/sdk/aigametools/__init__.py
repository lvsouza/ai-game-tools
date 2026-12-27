"""Python SDK for AIGAMETOOLS scripts running inside the container.

Simple usage:
    import aigametools
    job = aigametools.image.create(prompt="a red fox")

Advanced usage:
    from aigametools import run
    run.python("print('hello')", outputs=["outputs/hello.txt"])
    run.ffmpeg(input="in.wav", output="out.wav", args=["-ss", "0", "-t", "2"])
    run.blender("adjust.py", outputs=["outputs/model.glb"])
"""

from __future__ import annotations

from . import animation, assets, audio, character, deps, docs, downloads, image, jobs, mesh, model3d, rig, run, vegetation
from ._assets import Asset
from ._client import ApiError, api_base_url, request_json
from ._downloads import download
from ._job import Artifact, Job, JobCancelled, JobError, NotSupportedError
from ._docs import help, tool_doc
from ._run import inspect
from ._tools import TOOLS, call_tool, tool_names

__all__ = [
    "animation", "assets", "audio", "character", "deps", "docs", "downloads", "image", "jobs",
    "mesh", "model3d", "rig", "run", "vegetation",
    "ApiError", "Artifact", "Asset", "Job", "JobCancelled", "JobError", "NotSupportedError",
    "TOOLS", "call_tool", "tool_names", "request_json", "api_base_url", "inspect",
    "download", "help", "tool_doc",
]
