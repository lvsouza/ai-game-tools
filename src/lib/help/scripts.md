# Running Python scripts in the container (aigametools py; alias --py)

Usage:
  aigametools py <script.py|"code"> [options] [-- script args...]
  # --py is kept as an alias for compatibility

Options:
  --project DIR       project root uploaded to the container
                      (default: the script's directory, or cwd for inline code)
  --requirements FILE requirements.txt installed into a cached venv
  --with PKG          extra pip package (repeatable)
  --offline           pip install with --no-index
  --no-install        require an already cached environment
  --timeout SECONDS   kill the script (and its process group) after timeout
  --memory MB         address-space limit for the script process
  --cpu N             CPU affinity limit (default: 1 core)
  --quiet             do not forward job/step logs from the SDK to stderr
  -o PATH             download run artifacts (same rules as job output)
  --no-download       do not download artifacts
  --                  everything after it is passed to script sys.argv

How it works:
- The CLI packs the project into an archive and POSTs it to /api/scripts.
  Python does not need to exist on the host.
- The container unpacks into an isolated project directory on the workspace,
  runs `python3 -u script.py`, and streams stdout/stderr bytes in real time.
- The working directory is the project root; `sys.argv`, relative imports and
  `__name__ == "__main__"` behave like a local Python run.
- The script gets the `aigametools` SDK on PYTHONPATH and can import stdlib,
  numpy/Pillow (when installed in the image), and packages from requirements.
- Stdout/stderr are preserved byte-for-byte: partial lines, `\r`, ANSI, colors
  and tracebacks appear immediately. The CLI writes them straight to its
  terminal (stdout to stdout, stderr to stderr).
- Exit code = python exit code (error -> 1/actual, cancel -> 130, timeout -> 124).
- Artifacts in the project `outputs/` directory are auto-published when the
  script finishes successfully; run.publish(path) publishes a file immediately.
- `aigametools.download(source, dest="assets/out.glb")` registers a host download
  request (current run/history artifact or project output). The CLI materializes
  it under the output root (cwd by default, or `-o/--output DIR`). `dest` is
  relative; absolute paths and `..` are rejected. Without `--force`, existing
  host files are not overwritten.
- `aigametools.assets.list/search/latest/get` reads persisted asset history;
  `aigametools.deps.status/install/ensure/...` installs runtimes/models from
  Python. `aigametools.docs.packages/show` documents installed Python libs.
- The project archive skips .git, node_modules, __pycache__, .venv/venv,
  target, .build-aigametools, caches and symlinks. Limits: 256 MB, 5000 files.
- Missing/unavailable runtime: install with `aigametools deps install TOOL`.

Simple example:
  aigametools py pipeline.py -o out/

  # pipeline.py
  import aigametools
  job = aigametools.image.create(prompt="a red fox", steps=4)
  print(job.artifacts[0].path)

Inline example:
  aigametools py "import aigametools; print(aigametools.audio.speak(text='Hi').status)" --project .

Arguments:
  aigametools py pipeline.py -- arg1 --flag
  # sys.argv == ['pipeline.py', 'arg1', '--flag']

See also:
  aigametools py --help sdk
  aigametools py --help steps
  aigametools help queue
  aigametools help env
  aigametools help artifacts
