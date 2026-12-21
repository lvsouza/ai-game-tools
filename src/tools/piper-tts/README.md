

Build docker image
```
docker build -t piper-tts .
```

Run

pt-BR
```
docker run --rm \
  -v $(pwd)/voices:/app/voices \
  -v $(pwd)/output:/app/output \
  piper-tts "Hello, this is an audio generation test."
```

en-US
```
docker run --rm \
  -v $(pwd)/voices:/app/voices \
  -v $(pwd)/output:/app/output \
  piper-tts "Hi! I wanted to ask about your study habits and routines."
```


Changing the voices:

> Find more voices here: https://huggingface.co/rhasspy/piper-voices/tree/main

```py
MODEL_NAME = "pt_BR-cadu.onnx"
MODEL_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/cadu/medium/pt_BR-cadu-medium.onnx"
CONFIG_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/cadu/medium/pt_BR-cadu-medium.onnx.json"
```

---

## AppImage (CLI with embedded voices)

> **Note:** this tool is installed and executed by the aigametools
> container (`aigametools deps install <tool>`). The standalone AppImage build
> (`build-appimage.sh`, `AppRun`, desktop files, `Dockerfile.build`,
> `fetch-models.sh`) was removed; `runtime/` keeps only the launcher, schema,
> docs and patches used by the container recipes.


Generates a portable AppImage with the default `pt_BR-cadu-medium` voice
embedded, plus a catalog with all the official voices for on-demand download.

### Build

Requirements: `bash`, `tar`, `python3`, `curl` or `wget`.

```sh
./build-appimage.sh
```

Output: `PiperTTS-x86_64.AppImage` (downloaded voices are kept outside the
AppImage, in `~/.local/share/pipertts`).

If FUSE is not available on the system:

```sh
./PiperTTS-x86_64.AppImage --appimage-extract-and-run --help
```

Install the `pipertts` command into PATH (run it from inside the folder where
the AppImage is located):

```sh
./PiperTTS-x86_64.AppImage --path-install
```

This creates/updates the `~/.local/bin/pipertts` symlink pointing to the AppImage
in the current location. If `~/.local/bin` is not in PATH, the command adds an
idempotent block to the shell rc file (`~/.bashrc`, `~/.zshrc` or `~/.profile`).
After moving the AppImage, run `--path-install` again to update the link. To
remove it:

```sh
./PiperTTS-x86_64.AppImage --path-uninstall
```

To use another destination: `PIPERTTS_BIN_DIR=/caminho/bin ./PiperTTS... --path-install`.

### Basic usage

```sh
pipertts speak --text "Hello there!" --language en -o speech.wav
pipertts speak -t "Hello" --language en -o hello.wav
echo "texto" | pipertts speak --language pt_BR -o saida.wav
pipertts speak -t "texto" -o - > fala.wav   # WAV to stdout
pipertts speak -t "texto" --language pt     # saves pipertts-<timestamp>.wav in the current directory
pipertts help
```

### Voices

The app queries the catalog and lists the available IDs; the download is done by
the app itself and saved to the user's folder.

```sh
pipertts voices list --language pt
pipertts voices search brasileiro
pipertts voices download pt_BR-faber-medium
pipertts voices list --installed
pipertts voices remove pt_BR-faber-medium
pipertts voices clean --dry-run
pipertts voices refresh        # updates the catalog from the internet
```

- Downloaded voices: `${XDG_DATA_HOME:-$HOME/.local/share}/pipertts/voices`
- Embedded voices are read-only (they cannot be removed).
- `voices refresh` downloads `voices.json` and regenerates the local catalog.

### For AI agents

- Use `--json` with `voices list`, `voices search`, `info`, `--path-install` and `--path-uninstall`.
- Errors go to `stderr`; exit codes: `0` ok, `2` invalid usage,
  `3` not found, `4` download failure, `5` operation not allowed,
  `6` failed to install/remove the command in PATH.
- No command asks for interactive confirmation.
- Without `-o`, the output is `pipertts-<timestamp>.wav` in the current directory.
- Recommended flow:
  1. `pipertts voices list --language pt --json`
  2. `pipertts voices download <id>`
  3. `pipertts speak --text "..." --voice <id> -o arquivo.wav`
