# AIGameTools

Suíte local de geração de mídia com sete ferramentas de IA, uma CLI unificada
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
| `aigametools mesh cleanup/lod` | Blender headless | limpeza/watertight e LODs (CPU) |

As ferramentas de **malha** (`mesh.cleanup`/`mesh.lod`) aparecem no rodapé do
viewport do Shape (e de qualquer GLB), ao lado de *Rigar/Animar*: limpam o modelo
e geram LODs com `lods.json` e normal maps. Não ocupam a barra lateral.

A aba **Animação** (`animation.create`) roda inteiramente no navegador: carregue
um modelo rigado (ex.: saída do `rig create`), envie um GLB/GLTF/FBX com clipes
ou escolha no **catálogo de animações prontas**, correlacione os ossos (auto +
manual) e exporte um GLB combinado, salvo no histórico/assets. Não usa GPU nem
runtime adicional.

O catálogo embute 342 animações CC0 do [Mesh2Motion](https://github.com/Mesh2Motion/mesh2motion-app)
(~21 MB de GLBs + thumbnails SVG), vendorizadas no AppImage. Para regenerar:

```bash
python3 build/vendor-mesh2motion-animations.py           # baixa/monta thumbnails
python3 build/vendor-mesh2motion-animations.py --verify  # valida os arquivos
```

`aigametools ui` sobe a interface web única (fila serializada, um job por vez).

Para pós-processar uma malha pela CLI:

```bash
aigametools mesh cleanup modelo.glb -o modelo_clean.glb            # watertight/limpo
aigametools mesh cleanup modelo.glb -o modelo_solid.glb --mode solid
aigametools mesh lod modelo.glb -o modelo_lod0.glb --preset mobile  # LOD0..N + lods.json
aigametools mesh inspect modelo.glb --json
```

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
    # ex.: mesh-tools = Blender headless (cleanup/watertight e LODs)
```

Pesos, stages de build, `node_modules` e artefatos são ignorados pelo git — veja
`.gitignore`. O que é versionado é o necessário para reconstruir tudo a partir
do zero.

## Requisitos

- Linux x86_64.
- **Docker** para construir os runtimes e baixar/verificar pesos.
- **Node.js 20+ / npm** para compilar o frontend.
- **GPU AMD com ROCm** para FLUX, MOSS, SkinTokens e TRELLIS.2; Piper, ACE-Step e
  Blender (malha/LOD) rodam em CPU.
- Blender headless usa as bibliotecas X11/OpenGL do host (presentes em desktops
  Linux convencionais). O host usado no desenvolvimento é uma RX 7600 (gfx1102, alvo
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
./AIGameTools-x86_64.AppImage ui                # resultados em ./.aigametools/
./AIGameTools-x86_64.AppImage ui --workspace ~/projetos/jogo
./AIGameTools-x86_64.AppImage model3d create foto.jpg -o modelo.glb
./AIGameTools-x86_64.AppImage mesh cleanup modelo.glb -o modelo_clean.glb
./AIGameTools-x86_64.AppImage mesh lod modelo.glb -o modelo_lod0.glb --preset desktop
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

## CLI e UI: uma única fila

Na mesma máquina (AppImage), CLI e UI compartilham fila e histórico:

- **Toda geração da CLI com `-o` é registrada** em `<data>/jobs/` e aparece
  em tempo real no Histórico e nos Assets da UI — se a UI estiver aberta, o
  job da CLI entra na fila compartilhada, é executado depois dos jobs da UI
  e o resultado volta para o terminal
- Sem UI aberta, a CLI executa localmente (serializada por lock de fila)
- Desligar: `AIGAMETOOLS_RECORD_JOBS=0` ou `--no-record`
- Ajuda completa: `aigametools help` e `aigametools help <grupo>`
  (flags 1:1 com os campos dos formulários)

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

## Container

O `Dockerfile` entrega CLI/UI sem runtimes ou pesos (placeholder). Para buildar,
compile o frontend antes (o `dist` não é versionado):

```bash
cd frontend && npm ci && npm run build && cd ..
./build-container.sh
```

A imagem completa, com os runtimes das seis ferramentas embutidos (mesmo layout
do AppImage, já dedupado) e pesos baixados em runtime para `/data/state`, sai
do staging do AppImage:

```bash
./build-container.sh --runtimes   # gera aigametools:full (~23 GiB)
```

Libs Python compartilhadas entre runtimes são fixadas em
`build/constraints-common.txt` para manter o dedupe de arquivos idênticos; as
exceções (mosssfx, skintokensrig) estão documentadas nesse arquivo.

## Desenvolvimento da UI (container dev)

Padrões e regras da interface (formulários, cadeias entre ferramentas,
viewport, assets e checklist para ferramentas novas): veja
[docs/padroes-ui.md](docs/padroes-ui.md).

Ambiente dev com o código montado por bind mount, recarga em tempo real e
**geração real** (GPU RX 7600):

- **Frontend**: Vite com HMR em <http://localhost:5173>
- **Backend**: `server.py` reinicia sozinho (watchfiles) ao editar `server.py`/`tools.json`
- **Runtimes e pesos reais**: montados do staging do AppImage
  (`.build-aigametools/AppDir/usr/share/aigametools/tools/`) — sem mock
  (`AIGAMETOOLS_UI_MOCK=0`); as 6 ferramentas geram de verdade no container
- **GPU**: `/dev/kfd` + `/dev/dri` com GIDs de `video`/`render` do host; os
  runtimes ROCm são compilados para **gfx1102 nativo** — não definir
  `HSA_OVERRIDE_GFX_VERSION` (quebra o match de code objects)
- **Workspace**: uploads/saídas em `./.dev-workspace/.aigametools/`
- **Estado**: volume nomeado `aigametools-dev-state` (`/data/state`); caches de
  HF/Triton das ferramentas crescem ali

```bash
./build-container.sh --dev        # build + subir
./build-container.sh --dev-logs   # acompanhar logs
./build-container.sh --dev-down   # derrubar
```

O navegador usa o Vite (5173); `/api` e `/tools.json` vão por proxy para o
backend em `7860` (o alvo é configurável via `VITE_BACKEND_URL` no
`vite.config.ts`). Edite `src/ui/web/src/**` (HMR instantâneo) e
`src/ui/server.py` (reload automático) direto no host. `node_modules` do
container fica em volume próprio, com `npm ci` no primeiro boot; `npm run
build` dentro do container grava o `dist` no host (compartilhado com o
backend e o empacotamento do AppImage).

## Dados e limpeza

O projeto separa estado interno de arquivos gerados:

- **Estado de execução** (fila, metadados de jobs, logs e caches dos runtimes):
  `~/.local/share/aigametools` (respeita `XDG_DATA_HOME`), configurável por
  `AIGAMETOOLS_DATA_DIR`.
- **Conteúdo da UI** (uploads, resultados e previews/artefatos):
  `<workspace>/.aigametools/`. O workspace é a pasta onde `aigametools ui` foi
  chamado (cwd), ou `--workspace`/`AIGAMETOOLS_WORKSPACE`. Um `.gitignore` com
  `*` é criado automaticamente ali. O caminho de cada arquivo fica registrado no
  estado do job, então o histórico continua exibindo/servindo os resultados
  entre sessões.
- **Build**: `.build-aigametools/` (staging, caches e testes), removível com
  `./build-appimage.sh --clean`.
- **Temporários**: `TMPDIR` é redirecionado para `.build-aigametools/tmp` durante
  o build e para `$AIGAMETOOLS_DATA_DIR/.../cache` nos runtimes. O build limpa
  extrações do `appimagetool` no exit; os runtimes limpam seus temporários.

Apagar a pasta do projeto não deixa resíduos: sobrevive apenas o estado em
`~/.local/share/aigametools`. Para remover tudo:

```bash
./build-appimage.sh --clean
rm -rf ~/.local/share/aigametools
rm -rf <pasta-do-workspace>/.aigametools
```

## Créditos e licenças

Este projeto integra e empacota softwares de terceiros. Autores, repositórios,
commits fixados e licenças estão listados em [NOTICE.md](NOTICE.md). Os arquivos
de licença dos componentes vendorizados são mantidos junto ao código
correspondente.
