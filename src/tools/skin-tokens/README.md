# SkinTokens / TokenRig — AppImage/CLI (`skintokensrig`)

Auto-rig de **malha 3D → esqueleto + pesos de skin** com o SkinTokens/TokenRig em AMD
ROCm (`gfx1102`), empacotado em um **único AppImage self-contained**: Python, ROCm,
PyTorch, bpy e os pesos vão embutidos e funcionam **offline**. Também sobe a UI web com
`--serve`.

## Requisitos

- Linux x86_64, driver `amdgpu` com `/dev/kfd` e `/dev/dri` (RX 7600 = `gfx1102`).
- **Não** precisa de Docker, Python nem ROCm no host; só o kernel driver.
- ~33 GB no disco no total: AppImage (~5.5 GB) + cópia instalada (~27 GB).
- Pesos embutidos: TokenRig + FSQ-CVAE + config Qwen3-0.6B (~1.6 GB).
- Uma tarefa de GPU por vez em placas de 8 GB.

## Instalar / usar

```bash
chmod +x SkinTokensRig-x86_64.AppImage

# 1º uso: instala runtime + pesos em ~/.local/share/skintokensrig e cria o comando
./SkinTokensRig-x86_64.AppImage --install

# rig de uma malha (textura/escala preservadas por padrão)
skintokensrig rig modelo.glb -o modelo_rigged.glb --json
```

O AppImage é o instalador offline: depois de `--install`, use `skintokensrig` direto
(não monta o AppImage de novo). `--install --force` reinstala; `--uninstall` remove
comando, PATH e `~/.local/share/skintokensrig`.

## Comandos principais

```bash
# rig one-shot (transfer de textura ligado)
skintokensrig rig modelo.glb -o modelo_rigged.glb --json

# somente geometria + skin (sem materiais)
skintokensrig rig modelo.glb -o modelo_geo.glb --no-transfer --json

# skin-only em malha que já tem esqueleto
skintokensrig rig rigged.glb -o skin_only.glb --use-skeleton --json

# batch de um diretório
skintokensrig rig malhas/ -o rigged/ --json

# UI web (Gradio)
skintokensrig serve --host 127.0.0.1 --port 7860    # alias: --serve

# inspeção e utilidades
skintokensrig inspect modelo_rigged.glb --json
skintokensrig models list|verify|path
skintokensrig devices
skintokensrig info [--json]
skintokensrig schema [comando]      # JSON schema (function calling)
skintokensrig help [topico]         # manual embutido
```

## Documentação embutida (inglês, para agentes)

O manual completo vai dentro do AppImage e da cópia instalada; cada comando aceita
`-h/--help`.

```bash
skintokensrig help                 # visão geral e quick start
skintokensrig help input           # melhor malha/textura de entrada
skintokensrig help rig             # cada parâmetro, qualidade x velocidade, JSON
skintokensrig help texture         # transfer (textura/escala) e skin-only
skintokensrig help recipes         # receitas prontas
skintokensrig help agents          # contrato JSON/exit codes para agentes
skintokensrig help troubleshooting # erros comuns (OOM, textura, Blender)
skintokensrig help all             # manual completo
skintokensrig help --list          # lista de tópicos
skintokensrig help --json          # índice para agentes
skintokensrig schema               # JSON schema (todas as opções)
skintokensrig schema rig           # sub-schema de um comando
```

## Opções do `rig`

`--use-transfer/--no-transfer` (padrão on) · `--use-skeleton` (só skin) ·
`--use-postprocess` · `--num-beams` (10) · `--top-k` (5) · `--top-p` (0.95) ·
`--temperature` (1.0) · `--repetition-penalty` (2.0) · `--device cuda|cpu|auto` ·
`--auto-cpu-fallback/--no-auto-cpu-fallback` · `--timeout` · `--json` · `--dry-run` ·
`--quiet`.

Na RX 7600 (8 GB) o default (`num_beams=10`, transfer ligado) riga o `cow.glb` em ~60–70 s (~45 s de inferência).
Para OOM/lentidão use `--num-beams 1` (mais rápido e leve); o fallback CPU automático
existe, mas é muito lento.

## Tempos medidos (RX 7600, 8 GB)

| Etapa | Tempo |
|---|---|
| `--install` (runtime + ~1.6 GB pesos, ~27 GB copiados) | ~1 min |
| `rig examples/cow.glb -o cow.glb` (default) | ~60–70 s (~45 s de inferência) |
| `rig ... --num-beams 1` | mais rápido |
| `serve` startup | ~20 s |

## Variáveis de ambiente

- `SKINTOKENS_DATA_DIR` (padrão `~/.local/share/skintokensrig`)
- `SKINTOKENS_BIN_DIR` (padrão `~/.local/bin`)
- `RIG_DEVICE` (`auto|cuda|cpu`, padrão `auto`)
- `RIG_AUTO_CPU_FALLBACK` (`1|0`, padrão `1`)
- `GPU_ARCH` (padrão `gfx1102`)

## Build do AppImage

```bash
./build-appimage.sh
# ou reutiliza um prefixo já compilado:
ENV_PREFIX=/caminho/prefix SRC_DIR=/caminho/src SOURCE_MODELS=/caminho/data ./build-appimage.sh --no-docker
```

Saída: `SkinTokensRig-x86_64.AppImage` (~5.5 GB comprimido, ~27 GB instalado).

Detalhes:
- `appimage/Dockerfile.build`: Python 3.11 standalone relocável + `torch 2.7.0+rocm6.3`
  + `bpy 4.2.0` + dependências pinadas.
- `appimage/patches/skintokens-rocm.patch`: troca `flash_attention_2` por `sdpa`, adiciona
  o shim `flash_attn_interface.py`, device via `RIG_DEVICE`, fallback automático para CPU
  e `serve` com host/porta.
- `appimage/build-env.sh`: valida imports e faz um smoke test de export GLB no bpy.
- `appimage/fetch-models.sh`: copia os pesos de `data/` (ou baixa via `download.py`).
- `build-appimage.sh`: monta o AppDir com hardlinks e roda o `appimagetool`.

## Teste rápido

```bash
./build-appimage.sh
./SkinTokensRig-x86_64.AppImage --install
skintokensrig models verify --json
skintokensrig rig examples/cow.glb -o /tmp/cow_rigged.glb --json
skintokensrig inspect /tmp/cow_rigged.glb --json
```

Espere `skins >= 1`, `joints > 0`, `has_weights: true` e, com transfer,
`materials/textures > 0`.

## Troubleshooting

- **`GPU not accessible`**: confirme `ls -l /dev/kfd /dev/dri/renderD128`; se os devices
  forem do grupo `render`, rode com o usuário nesse grupo. `skintokensrig devices` mostra
  a GPU.
- **Textura ausente**: use transfer (padrão). `--no-transfer` gera só geometria+skin.
  Confira com `inspect --json` (`materials/textures > 0`).
- **OOM**: `--num-beams 1 --no-postprocess`; mantenha o fallback CPU ou pare a UI antes.
- **Espaço**: o install copia ~27 GB. `--uninstall` libera tudo.
- **Caminhos**: o AppImage resolve `~` para o caminho canônico (`/var/home/...` no
  Bazzite), evitando o problema entre `/home` e `/var/home`.

## Licenças

- SkinTokens: MIT.
- Checkpoints: ver o model card no Hugging Face (`VAST-AI/SkinTokens`).
- Qwen3: ver a licença do modelo Qwen.
