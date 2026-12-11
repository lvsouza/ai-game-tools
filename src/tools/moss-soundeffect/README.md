# MOSS-SoundEffect v2.0 — AppImage/CLI + Docker (AMD ROCm gfx1102)

Text-to-sound-effect rodando localmente, otimizado para a **Radeon RX 7600 (8 GB)**,
em dois formatos:

- **AppImage + CLI `mosssfx`** (principal): self-contained, sem Python/ROCm no host,
  com os pesos embutidos. Interface principal é o CLI; `--serve` sobe a UI web local.
- **Docker** (alternativa): o container usado no desenvolvimento, com UI Gradio.

> **Importante:** o modelo foi treinado com prompts em **inglês e chinês**.
> Prompts em português **não funcionam** (a saída vira ruído/chiado). Escreva
> a descrição do som em inglês.

- Upstream: <https://github.com/OpenMOSS/MOSS-TTS/tree/main/moss_soundeffect_v2>
- Pesos: <https://huggingface.co/OpenMOSS-Team/MOSS-SoundEffect-v2.0>
- Commit upstream pinado: `6d24d68d3cb785c9ce8b627e18e1ae83c162c7f0`

## AppImage / CLI (`mosssfx`)

Runtime relocável (Python 3.12 + PyTorch ROCm `gfx1102` + dependências) e os
pesos (~11 GB) vão embutidos no AppImage. Só o driver `amdgpu` do kernel é do host.

### Instalar / usar
```bash
chmod +x MossSFX-x86_64.AppImage

# 1º uso: instala runtime + pesos em ~/.local/share/mosssfx e cria ~/.local/bin/mosssfx
./MossSFX-x86_64.AppImage --install

# CLI (sem -o salva ./<slug>-<seed>.wav no diretório atual)
mosssfx generate "A chicken clucking and cackling loudly in a barnyard."
mosssfx generate "A dog barking loudly in a park." -o dog.wav --seconds 10 --json

# UI web local para testes
mosssfx --serve --port 17862
```

O AppImage é um instalador offline: depois do `--install`, use `mosssfx` direto.
`--install --force` reinstala; `--uninstall` remove comando, PATH e
`~/.local/share/mosssfx`.

### Comandos
```bash
mosssfx generate "PROMPT" [-o out.wav] [--seconds --steps --cfg-scale --sigma-shift
                            --seed --negative-prompt --max-inference-seconds
                            --device --dtype --json --dry-run --quiet]
mosssfx --serve [--host 127.0.0.1] [--port 17862]
mosssfx models list|verify|path
mosssfx info | devices | schema
mosssfx docs [tópico] | help [tópico] | help --list | help --json
mosssfx --version
mosssfx --install [--force] | --uninstall
```

`--json` imprime um único JSON no stdout (caminho, seed, tempos, pico, VRAM);
logs vão para stderr. Prompts só em inglês/chinês.

### Variáveis
- `MOSSSFX_DATA_DIR` (padrão `~/.local/share/mosssfx`)
- `MOSSSFX_MODELS_DIR` (padrão `$DATA_DIR/models`)
- `MOSSSFX_BIN_DIR` (padrão `~/.local/bin`)
- `GPU_ARCH` (padrão `gfx1102`)

### Documentação
A documentação canônica (em inglês) fica em `docs/` e vai embutida no AppImage:

- `mosssfx docs` — manual completo em Markdown (TOC + todos os guias);
- `mosssfx help <tópico>` / `help --list` / `help --json`;
- `mosssfx schema [comando]` — contrato JSON para function calling;
- guias de prompting, idioma, cookbook, parâmetros, receitas, agentes e troubleshooting.
- `docs/prompts.jsonl` — biblioteca de prompts carregável por agentes.

### Build do AppImage
```bash
./build-appimage.sh                 # compila o runtime em Docker (appimage/Dockerfile.build)
# ou reutiliza um prefixo já compilado:
ENV_PREFIX=/caminho/prefix SRC_DIR=/caminho/src MODELS_OUT=/caminho/models \
  ./build-appimage.sh --no-docker
```
Saída: `MossSFX-x86_64.AppImage` (~12 GB; instalação ~19 GB). Estrutura: `appimage/` (Dockerfile.build, build-env.sh,
fetch-models.sh, AppRun, launcher, desktop) e `docs/` (manual, schema, prompts).

Requisitos do AppImage: Linux x86_64, `/dev/kfd` + `/dev/dri`, ~32 GB de disco
(AppImage + instalação). Se faltar FUSE2, use `--appimage-extract-and-run`.

## Como cabe em 8 GB

O modelo tem ~11 GB de pesos. O carregamento padrão do upstream deixa o DiT em
fp32 (~5,7 GB) e sobe tudo para a GPU, o que estoura a VRAM. Aqui:

1. o **DiT é convertido para bf16** (~2,8 GB) — dtype recomendado oficialmente;
2. o **Qwen3 (text encoder, bf16)** e o **VAE (fp32, qualidade)** ficam na RAM
   do sistema e só vão para a GPU na fase em que são usados (CPU offload);
3. o pico fica em ~3–4 GB de VRAM, então gera até 30 s tranquilamente.

`torch.compile`/Triton é desligado (`TORCHDYNAMO_DISABLE=1`) por estabilidade
em ROCm.

### Correções específicas de ROCm

Baseado no projeto `VladimirTalyzin/MOSS-SoundEffect_v2.0_MPS_ROCm`:

1. **BF16**, nunca FP16 (FP16 estoura e gera NaN/silêncio sem erro).
2. **VAE na CPU/float32** (`CPU_VAE=1`): o decode do DAC na GPU usa um solver
   genérico do MIOpen, fica ~20× mais lento e produz artefatos/NaN.
3. **`TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL=1`**: atenção hardware (evita o
   fallback `math`, ~2× mais rápido).
4. **Normalização de pico** para `-1 dBFS` (`NORMALIZE=1`), para o áudio ficar
   utilizável.

## Requisitos

**AppImage (`mosssfx`)**
- Linux x86_64, driver `amdgpu` com `/dev/kfd` e `/dev/dri`.
- **Não** precisa de Docker, Python nem ROCm no host.
- ~32 GB de disco (AppImage ~12 GB + instalação ~19 GB).

**Docker (alternativa)**
- Docker + Docker Compose
- GPU AMD com ROCm no host (`/dev/kfd` e `/dev/dri`), driver `amdgpu`
- ~12 GB de disco livre para a imagem + ~11 GB para os pesos em `./data`
- RAM livre suficiente para o offload (~5 GB; modo CPU precisa de ~9 GB)

## Uso

```bash
# 1) build + subir (baixa os pesos no primeiro start)
docker compose up -d --build

# 2) acompanhar o download/carregamento
docker compose logs -f

# 3) abrir a interface
xdg-open http://127.0.0.1:17861
```

O primeiro start baixa ~11 GB em `./data/huggingface` e carrega o pipeline.
A interface sobe em `http://127.0.0.1:17861` (apenas localhost).

### Gerar pelo terminal (sem navegador)

```bash
docker compose run --rm moss-soundeffect \
  python /opt/app/generate.py \
  --prompt "A chicken clucking and cackling loudly in a barnyard." \
  --seconds 10 --steps 100 --max-inference-seconds 30 \
  --output /data/outputs/galinha.wav
```

O WAV aparece em `./outputs/`.

## Configuração

Tudo em `.env` (veja `.env.example`):

| Variável | Default | Descrição |
|---|---|---|
| `PORT` | `17861` | Porta local (bind em `127.0.0.1`) |
| `DEVICE` | `cuda` | `cuda` (ROCm) ou `cpu` |
| `DTYPE` | `bfloat16` | `bfloat16`, `float16` ou `float32` |
| `MAX_INFERENCE_SECONDS` | `30` | Janela de latente. Mantenha `30` para qualidade (o treino usa 30 s) |
| `PRELOAD` | `1` | Baixa/carrega o modelo no start |
| `CPU_VAE` | `1` | Decodifica o VAE na CPU/float32 (estabilidade ROCm) |
| `NORMALIZE` | `1` | Normaliza o pico do WAV |
| `NORMALIZE_DBFS` | `-1.0` | Alvo de pico quando `NORMALIZE=1` |
| `TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL` | `1` | Atenção hardware no ROCm |
| `HSA_OVERRIDE_GFX_VERSION` | vazio | Fallback `11.0.0` se faltar kernel |
| `HF_TOKEN` | vazio | Opcional (modelo é público) |

Expor na rede local: troque o mapeamento de porta em `compose.yaml` para
`"0.0.0.0:${PORT:-17861}:7861"`.

## Modo CPU (fallback)

```bash
DEVICE=cpu DTYPE=bfloat16 MAX_INFERENCE_SECONDS=10 docker compose up -d
```

Funciona, mas é **muito** mais lento. Recomendado só se a GPU não estiver
disponível. Precisa de ~9 GB de RAM livre.

## Estrutura

| Arquivo | Função |
|---|---|
| `build-appimage.sh` | Build do `MossSFX-x86_64.AppImage` (Docker → prefix → pesos → AppDir) |
| `appimage/Dockerfile.build` | Runtime relocável (Python 3.12 + PyTorch ROCm gfx1102 + deps) |
| `appimage/mosssfx` | Launcher/CLI (`--install`, `generate`, `--serve`, `models`, `info`) |
| `appimage/fetch-models.sh` | Monta os pesos embutidos (flat, offline) |
| `appimage/AppRun` | Entrypoint do AppImage (bootstrap/install) |
| `docs/` | Manual (inglês), schema JSON e biblioteca de prompts |
| `AGENTS.md` | Guia curto para agentes que trabalham no repositório |
| `Dockerfile` | Python 3.12 + PyTorch ROCm gfx1102 + MOSS-SoundEffect |
| `constraints.txt` | Trava torch/torchaudio ROCm e numpy |
| `backend.py` | Loader com bf16 + CPU offload e função de geração |
| `app.py` | Interface web Gradio |
| `generate.py` | CLI de geração |
| `entrypoint.sh` | Download dos pesos e start (Docker) |
| `compose.yaml` | GPU passthrough, volumes e healthcheck (Docker) |
| `data/huggingface` | Cache dos pesos (persistente) |
| `outputs` | WAVs gerados |
| `LICENSES/`, `THIRD_PARTY_NOTICES.md` | Licenças para redistribuição |

## Troubleshooting

**A saída é só chiado/ruído**

- O prompt não está em inglês/chinês. Reescreva em inglês, por exemplo:
  `A chicken clucking and cackling loudly in a barnyard.`
- Garanta `MAX_INFERENCE_SECONDS=30` (o modelo foi treinado na janela de 30 s;
  janelas menores degradam o resultado).
- Se ainda sobrar ruído, tente negative prompt `music, speech, hiss`.

**`torch.cuda.is_available()` retorna False**

```bash
docker compose run --rm --entrypoint python moss-soundeffect -c \
  "import torch; print(torch.__version__, torch.version.hip, torch.cuda.is_available())"
```

Verifique `/dev/kfd`, `/dev/dri` e os grupos `render`/`video` no `.env`.

**`no kernel image is available for execution on the device` / `shared object initialization failed`**

Defina no `.env`:

```env
HSA_OVERRIDE_GFX_VERSION=11.0.0
```

e suba de novo (`docker compose up -d`).

**OOM de VRAM**

Reduza `MAX_INFERENCE_SECONDS` (ex.: `10`) ou a duração. O offload já mantém o
pico baixo; se ainda faltar, use `DEVICE=cpu`.

**Build falha em dependências do `descript-audiotools`**

O `constraints.txt` evita a troca do torch ROCm. Se alguma dependência exigir
versão incompatível, ajuste o pin correspondente no `constraints.txt`.
