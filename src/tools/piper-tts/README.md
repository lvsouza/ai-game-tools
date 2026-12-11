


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
  piper-tts "Olá, este é um teste de geração de áudio."
```

en-US
```
docker run --rm \
  -v $(pwd)/voices:/app/voices \
  -v $(pwd)/output:/app/output \
  piper-tts "Hi! I wanted to ask about your study habits and routines."
```


Alterar as vozes:

> Ache mais vozes aqui: https://huggingface.co/rhasspy/piper-voices/tree/main

```py
MODEL_NAME = "pt_BR-cadu.onnx"
MODEL_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/cadu/medium/pt_BR-cadu-medium.onnx"
CONFIG_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/cadu/medium/pt_BR-cadu-medium.onnx.json"
```

---

## AppImage (CLI com vozes embutidas)

Gera um AppImage portátil com as vozes `pt_BR-cadu-medium` e
`en_US-hfc_female-medium` embutidas, além de um catálogo com todas as vozes
oficiais para download sob demanda.

### Build

Requisitos: `bash`, `tar`, `python3`, `curl` ou `wget`.

```sh
./build-appimage.sh
```

Saída: `PiperTTS-x86_64.AppImage` (as vozes baixadas ficam fora do AppImage,
em `~/.local/share/pipertts`).

Se o FUSE não estiver disponível no sistema:

```sh
./PiperTTS-x86_64.AppImage --appimage-extract-and-run --help
```

Instale o comando `pipertts` no PATH (execute de dentro da pasta onde o
AppImage está):

```sh
./PiperTTS-x86_64.AppImage --path-install
```

Isso cria/atualiza o symlink `~/.local/bin/pipertts` apontando para o AppImage
no local atual. Se `~/.local/bin` não estiver no PATH, o comando adiciona um
bloco idempotente no rc do shell (`~/.bashrc`, `~/.zshrc` ou `~/.profile`).
Depois de mover o AppImage, rode `--path-install` novamente para atualizar o
link. Para remover:

```sh
./PiperTTS-x86_64.AppImage --path-uninstall
```

Para usar outro destino: `PIPERTTS_BIN_DIR=/caminho/bin ./PiperTTS... --path-install`.

### Uso básico

```sh
pipertts speak --text "Olá, tudo bem?" --language pt -o fala.wav
pipertts speak -t "Hello" --language en -o hello.wav
echo "texto" | pipertts speak --language pt_BR -o saida.wav
pipertts speak -t "texto" -o - > fala.wav   # WAV no stdout
pipertts speak -t "texto" --language pt     # salva pipertts-<timestamp>.wav no diretório atual
pipertts help
```

### Vozes

O app consulta o catálogo e lista os IDs disponíveis; o download é feito pelo
próprio app e salvo na pasta do usuário.

```sh
pipertts voices list --language pt
pipertts voices search brasileiro
pipertts voices download pt_BR-faber-medium
pipertts voices list --installed
pipertts voices remove pt_BR-faber-medium
pipertts voices clean --dry-run
pipertts voices refresh        # atualiza o catálogo pela internet
```

- Vozes baixadas: `${XDG_DATA_HOME:-$HOME/.local/share}/pipertts/voices`
- Vozes embutidas são somente leitura (não podem ser removidas).
- `voices refresh` baixa o `voices.json` e regenera o catálogo local.

### Para agentes de IA

- Use `--json` em `voices list`, `voices search`, `info`, `--path-install` e `--path-uninstall`.
- Erros vão para `stderr`; códigos de saída: `0` ok, `2` uso inválido,
  `3` não encontrado, `4` falha de download, `5` operação não permitida,
  `6` falha ao instalar/remover o comando no PATH.
- Nenhum comando pede confirmação interativa.
- Sem `-o`, a saída é `pipertts-<timestamp>.wav` no diretório atual.
- Fluxo recomendado:
  1. `pipertts voices list --language pt --json`
  2. `pipertts voices download <id>`
  3. `pipertts speak --text "..." --voice <id> -o arquivo.wav`

