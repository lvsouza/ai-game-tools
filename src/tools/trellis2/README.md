# TRELLIS.2 — AppImage/CLI (`trellis2model`) + Docker

Geração **imagem → GLB 3D texturizado (PBR)** com o TRELLIS.2 em AMD ROCm (gfx1102),
em dois formatos:

- **AppImage + CLI `trellis2model`** (principal): self-contained, sem Python/ROCm no
  host, com todos os pesos embutidos e fluxo por estágios (re-texturizar quantas
  vezes quiser no mesmo shape). Também sobe a UI web com `--server`.
- **Docker** (alternativa): o container usado no desenvolvimento.

Ambos usam o fork [`4lbi3/trellis2-consumer`](https://github.com/4lbi3/trellis2-consumer)
(ROCm via pip, weight streaming, decoders enxutos), fixado em `577fb7c`.

---

## AppImage / CLI

### Requisitos
- Linux x86_64, driver `amdgpu` com `/dev/kfd` e `/dev/dri` (RX 7600 = `gfx1102`).
- **Não** precisa de Docker, Python nem ROCm no host: ROCm/Torch e `gfx1102` vão
  embutidos. Só o kernel driver é do host.
- ~25 GB no disco para a instalação (AppImage de ~16 GB + cópia instalada).
- Pesos embutidos: pipelines **512, 1024, 1024_cascade** + shape encoder (~17 GB).
  DINOv3 é embutido (mirror com SHA‑256 idêntico), então **não** há gate/HF token em runtime.

### Instalar / usar
```bash
chmod +x Trellis2Model-x86_64.AppImage

# 1º uso: instala engine + pesos em ~/.local/share/trellis2model e cria o comando
./Trellis2Model-x86_64.AppImage --install

# geração direta (sem servidor)
trellis2model generate foto.png -o modelo.glb --pipeline 512
```

O AppImage é apenas o instalador offline: depois de `--install`, use `trellis2model`
direto (não monta o AppImage de novo). `--install --force` reinstala;
`--uninstall` remove comando, PATH e `~/.local/share/trellis2model`.

### Comandos principais
```bash
# one-shot: imagem -> GLB
trellis2model generate foto.png -o modelo.glb \
  --pipeline 512 --seed 42 --steps 12 --texture-size 1024 --decimation 200000 \
  --normal-map --remove-hidden --simplifier auto --json

# ESTÁGIOS (texturas repetíveis no mesmo shape)
trellis2model shape foto.png --job meujob --pipeline 512 --seed 42
trellis2model texture --job meujob --seed 1 --texture-size 1024
trellis2model texture --job meujob --seed 2 --texture-size 2048   # outra textura, mesmo shape
trellis2model texture-mesh --job meujob --mesh externo.glb         # texturizar mesh qualquer

# UI web (Gradio: Generate / Staged / History)
trellis2model serve --host 0.0.0.0 --port 7860      # alias: --server
trellis2model --server

# PREVIEW / ARTEFATOS (headless, CPU)
trellis2model preview modelo.glb -o modelo.png      # 4 vistas
trellis2model preview --job meujob --stage shape -o shape.png
trellis2model preview --job meujob --stage texture -o texturas.png
trellis2model artifacts --job meujob --json         # lista shapes/texturas do job

# utilidades
trellis2model models list|verify|path
trellis2model devices
trellis2model info [--json]
trellis2model schema [comando]   # JSON schema completo (para function calling)
trellis2model inspect modelo.glb
trellis2model help [topico]      # manual embutido completo
```

### Documentação embutida (inglês)
O manual completo vai dentro do AppImage e da cópia instalada; cada comando aceita
`-h/--help`. Tópicos:

```bash
trellis2model help                 # visão geral e quick start
trellis2model help image           # melhor formato/imagem de entrada
trellis2model help generate        # cada parâmetro, valores, quando usar, relatório
trellis2model help stages          # vários shapes, várias texturas, layout de artefatos
trellis2model help preview         # preview do GLB e do estado salvo
trellis2model help recipes         # receitas prontas
trellis2model help agents          # contrato JSON/exit codes para agentes de IA
trellis2model help research        # como e onde pesquisar (sem links)
trellis2model help troubleshooting # erros e correções
trellis2model help all             # manual completo
trellis2model help --list          # lista de tópicos
trellis2model help --json          # índice para agentes
trellis2model schema               # JSON schema (todas as opções)
trellis2model schema generate      # sub-schema de um comando
```

### Opções do `generate`
`--pipeline 512|1024|1024_cascade` · `--seed` · `--steps` · `--texture-size 1024|2048|4096` ·
`--decimation` (faces) · `--normal-map/--no-normal-map` · `--remove-hidden` ·
`--one-sided-remesh` · `--remesh-project F` · `--simplifier auto|cumesh|meshopt` ·
`--alpha-mask` · `--rembg birefnet|rmbg2` · `--rembg-dtype` · `--profile low-vram|all-gpu` ·
`--no-stream` · `--attn auto|sdpa` · `--decode-tiles` · `--json` · `--dry-run`.

Na RX 7600 (8 GB), use `512` (padrão). `1024_cascade` fica disponível, mas pode
exceder a VRAM; o weight streaming (`low-vram`) é o padrão.

### Primeiro run / tempos medidos (RX 7600, 8 GB)
| Etapa | Tempo |
|---|---|
| `--install` (copia ~25 GB) | ~1–2 min |
| `generate --pipeline 512` (vaca, 200k faces, textura 1024) | ~65–70 s |
| `shape 512` (salva `state.pt`) | ~46 s |
| `texture` (cada re-texturização) | ~24 s |

### Variáveis de ambiente
- `TRELLIS2MODEL_DATA_DIR` (padrão `~/.local/share/trellis2model`)
- `TRELLIS2MODEL_MODELS_DIR` (padrão `$DATA_DIR/models`)
- `TRELLIS2MODEL_BIN_DIR` (padrão `~/.local/bin`)
- `GPU_ARCH` (padrão `gfx1102`)

### Build do AppImage
```bash
./build-appimage.sh                 # compila o ambiente em Docker (appimage/Dockerfile.build)
# ou reutiliza um prefixo já compilado:
ENV_PREFIX=/caminho/prefix SRC_DIR=/caminho/src MODELS_HF=/caminho/hf ./build-appimage.sh --no-docker
```
Saída: `Trellis2Model-x86_64.AppImage` (~16 GB comprimido, ~25 GB descomprimido).

Detalhes:
- `appimage/Dockerfile.build`: Python standalone relocável + `torch 2.14+rocm10.2` +
  extensões HIP `gfx1102` (CuMesh, FlexGEMM, o‑voxel, cubvh), remove o `_rocm_sdk_devel`
  (7 GB, só compilação).
- `appimage/fetch-models.sh`: monta o HF cache com os 4 repos necessários e valida
  `present()` de todos os checkpoints.
- `appimage/build-env.sh`: clona fontes pinadas, aplica patches, compila e valida.

### Troubleshooting
- **`GPU not accessible`**: confirme `ls -l /dev/kfd /dev/dri/renderD128`; se os devices
  forem do grupo `render`, rode com o usuário nesse grupo. `GPU_ARCH` errado → ajuste.
- **Espaço**: o install copia ~25 GB. `--uninstall` libera tudo.
- **1024 sem VRAM**: use `--pipeline 512`; `1024_cascade` pode paginar/exceder 8 GB.
- **Caminhos**: o AppImage resolve `~` para o caminho canônico (`/var/home/...` no Bazzite);
  evita o problema do `os.path.relpath` entre `/home` e `/var/home`.

---

## Docker (alternativa)

O container usa o mesmo fork e serve a UI web (porta 7860). Ver `compose.yaml`.

```bash
cp .env.example .env          # HF_TOKEN só é necessário se baixar pesos manualmente
docker compose build
docker compose up -d
docker compose logs -f        # 1º start prepara o ambiente ROCm no container
```

Acesse <http://localhost:7860>. Estrutura: `Dockerfile`, `compose.yaml`,
`entrypoint.sh`, `data/` (venv, third_party, cache, outputs, huggingface).

Observação: o Docker baixa os pesos no 1º uso (aba Models) e DINOv3 é **gated**
(Facebook). O AppImage, por outro lado, já traz tudo embutido.

---

## Licenças
Código TRELLIS.2: MIT. Pesos TRELLIS.2/TRELLIS-image-large: MIT. BiRefNet: MIT.
DINOv3: DINOv3 License (embutido via mirror com SHA idêntico ao oficial).
