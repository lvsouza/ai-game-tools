# Inline documentation and libraries

Inside a Python script you can inspect both our SDK and installed Python libraries:

  import aigametools

  aigametools.help()                    # SDK index, modules, tools and topics
  aigametools.help("image.create")      # generated tool reference
  print(aigametools.image.create.__doc__)
  aigametools.help("deps")              # pydoc of the dependency API module
  aigametools.help("assets")            # pydoc of the asset history module
  aigametools.help("downloads")         # host download requests module
  aigametools.help("libraries")         # this topic
  aigametools.help("bpy")               # Blender/bpy scripting guide
  aigametools.help("ffmpeg")            # FFmpeg step/audio editor guide

Python packages available in the script environment:
  aigametools.docs.packages()           # list installed distributions/versions
  aigametools.docs.show("numpy")        # pydoc for an installed module/object
  aigametools.docs.show("PIL.Image")    # dotted paths work too
  # Missing package: add it to requirements.txt or pass --with PKG

The base container image includes stdlib, numpy, Pillow and FFmpeg. Additional
libraries are installed into the cached project venv from requirements.txt or
--with (see `aigametools help env`). Tool engines (Piper, ACE-Step, MOSS, FLUX,
TRELLIS.2, Blender/meshtools, SkinTokens, ARDY) live in isolated runtimes; they
are not importable in the orchestration Python. Their contracts, parameters and
runtime notes are documented by `aigametools.help("<tool_id>")` and
`aigametools.help("runtimes")`. For Blender scripting use `run.blender(...)`
and see `aigametools.help("bpy")`.
