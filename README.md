# AIGameTools

Suíte local de geração de mídia com seis ferramentas de IA, uma CLI unificada
(`aigametools`) e uma única interface web. O artefato principal é um AppImage
offline (`AIGameTools-x86_64.AppImage`): runtimes e pesos ficam embutidos, sem
download em tempo de execução.

## Ferramentas

| Comando | Ferramenta | Tarefa |
|---|---|---|
| `aigametools audio speak` | Piper TTS | fala (CPU) |
| `aigametools audio music` | ACE-Step 1.5 | música (CPU) |
| `aigametools audio effect` | MOSS SoundEffect v2 | efeitos sonoros (ROCm) |
| `aigametools image create/edit` | FLUX.2 Klein 4B | imagens (Vulkan/RDNA3) |
| `aigametools rig create` | SkinTokens | rigging de malhas (ROCm) |
| `aigametools model3d create` | TRELLIS.2 | imagem → 3D (ROCm) |

`aigametools ui` sobe a interface web única (fila serializada, um job por vez).

## Layout

```
.
├── appimage/            # AppRun, .desktop e ícone do AppImage unificado
├── build/               # download/verificação de pesos, manifesto e testes
├── build-appimage.sh    # build principal (staging + frontend + squashfs)
├── build-container.sh   # container placeholder (apenas CLI/UI)
├── download-weights.sh  # baixa/verifica os pesos via Docker
├── src/cli/             # dispatcher unificado (aigametools) + fetch do container
├── src/ui/              # backend Python (server.py, tools.json) + dist compilado
├── frontend/            # SPA React/Vite (compila para src/ui/dist)
└── src/tools/<tool>/    # fontes de empacotamento, Dockerfiles, patches e .env.example
```

Pesos, stages de build, `node_modules` e artefatos são ignorados pelo git — veja
`.gitignore`. O que é versionado é o necessário para reconstruir tudo a partir
do zero.

## Requisitos

- Linux x86_64.
- **Docker** para construir os runtimes e baixar/verificar pesos.
- **Node.js 20+ / npm** para compilar o frontend.
- **GPU AMD com ROCm** para FLUX, MOSS, SkinTokens e TRELLIS.2; Piper e ACE-Step
  rodam em CPU. O host usado no desenvolvimento é uma RX 7600 (gfx1102, alvo
  `gfx1100`).
- Espaço em disco: pesos (~65 GB), staging e AppImage (~55 GB); o build exige no
  mínimo 120 GB livres por padrão (`--min-free-gb`).
- Rede no build (imagens base, pacotes Python e clones upstream fixados por commit).
- Opcional: `HF_TOKEN` para repositórios gated. O downloader lê o token de
  `src/tools/trellis2/.env` (ignorado pelo git).

## Rebuild em uma máquina nova

```bash
git clone <URL_DESTE_REPO> aigametools
cd aigametools

# configurações locais (não versionadas)
cp src/tools/flux2-klein-4b/.env.example src/tools/flux2-klein-4b/.env
# opcional: ajuste os .env de ace/moss/trellis a partir dos .env.example

# 1) baixa e verifica todos os pesos (Docker)
./download-weights.sh --all

# 2) compila frontend + runtimes + empacota o AppImage
./build-appimage.sh

# 3) bateria de testes sequencial (um job por vez)
build/test_appimage.sh
```

O `build-appimage.sh` compila o frontend automaticamente (`npm ci` quando
necessário) e grava o AppImage na raiz. Todo o resto é gerado em
`.build-aigametools/` (ignorado pelo git). Etapas úteis:

```bash
./build-appimage.sh --prepare        # valida dependências e mostra o plano
./build-appimage.sh --only pipertts  # constrói só uma ferramenta
./build-appimage.sh --stage-only     # staging, sem empacotar
./build-appimage.sh --skip-build     # reempacota o staging existente
./build-appimage.sh --cleanup-docker # remove imagens de build ao final
```

## Uso

```bash
./AIGameTools-x86_64.AppImage info
./AIGameTools-x86_64.AppImage devices
./AIGameTools-x86_64.AppImage ui
./AIGameTools-x86_64.AppImage model3d create foto.jpg -o modelo.glb
./AIGameTools-x86_64.AppImage audio speak "texto" -o fala.wav
```

A UI mantém estado, logs, cache e pesos em `~/.local/share/aigametools`. Já os
uploads e as saídas ficam no diretório onde `aigametools ui` foi aberto:

```
<workspace>/.aigametools/
  uploads/
  outputs/
```

Apagar essa pasta remove uploads e saídas de uma vez. No container, o layout
equivalente usa `/data/state` e `/data/workspace`.

## Pesos

`build/weights.json` descreve repos Hugging Face, arquivos, tamanhos e SHA-256.
O downloader é idempotente:

```bash
./download-weights.sh --all
./download-weights.sh --only ace,trellis
./download-weights.sh --verify
```

## Testes

`build/test_appimage.sh` roda todos os testes em sequência, monitora
RAM/VRAM/`rocm-smi` antes e depois de cada job, valida os formatos de saída e
grava logs/saídas em `.build-aigametools/tests/`:

```bash
build/test_appimage.sh
build/test_appimage.sh --only trellis,ui
build/test_appimage.sh --skip-gpu
```

## Container (placeholder)

O `Dockerfile` atual entrega apenas CLI/UI, sem runtimes ou pesos. Para buildar,
compile o frontend antes (o `dist` não é versionado):

```bash
cd frontend && npm ci && npm run build && cd ..
./build-container.sh
```

## Créditos e licenças

Este projeto integra e empacota softwares de terceiros. Autores, repositórios,
commits fixados e licenças estão listados em [NOTICE.md](NOTICE.md). Os arquivos
de licença dos componentes vendorizados são mantidos junto ao código
correspondente.
