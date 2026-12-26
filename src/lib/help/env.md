# Python environment, dependencies and limits

The container image includes Python 3.x, pip/venv, numpy and Pillow, and
FFmpeg. Model engines and their Python libraries live in isolated tool
runtimes under /data/state/runtimes/<runtime>; they are not imported into the
script environment.

Packages for scripts:
- requirements.txt in the project root is detected automatically;
  --requirements FILE uploads a separate requirements file;
  --with PKG adds individual packages (repeatable).
- Requirements are installed into a venv cached by hash of package list +
  Python version under /data/state/python/venvs/<hash>. Reuse is automatic.
- pip/venv creation and install logs stream to the run in real time.
- --offline passes --no-index to pip; local wheels in the project work.
- --no-install refuses to create a missing environment and uses a cached one.
- Network access is needed for new packages; pip runs without root (no apt).

Script process limits:
- one script run active at a time;
- CPU affinity set to --cpu cores (default 1), nice +10;
- optional RLIMIT_AS via --memory MB and timeout via --timeout seconds;
- GPU devices are hidden from the script process (CUDA/HIP/ROCR empty);
- process group isolated; cancel/timeout kills the whole group;
- home and temporary directories are scratch directories inside the run dir;
- working directory is the project root; project archive is read-write copy.

Relevant environment variables inside a script:
  AIGAMETOOLS_API_URL        loopback container API base URL
  AIGAMETOOLS_RUN_ID         current script run id (also pipeline_id)
  AIGAMETOOLS_PROJECT_DIR    project working directory
  AIGAMETOOLS_WORKSPACE      container workspace (/data/workspace)
  AIGAMETOOLS_DATA_DIR       container state (/data/state)
  AIGAMETOOLS_OUTPUTS_DIR    workspace outputs directory
  AIGAMETOOLS_SDK_DIR        location of the aigametools Python SDK
  AIGAMETOOLS_TOOLS_JSON     tools.json contract path
  AIGAMETOOLS_HELP_DIR       help topics/examples directory
  AIGAMETOOLS_QUIET          "1" when --quiet is active

Installing tool runtimes (not Python script packages):
  from Python: aigametools.deps.status() / ensure(tool) / install(tool, parts=..., token=...)
  CLI admin:   aigametools deps status|install|remove|cancel|pause|resume
