# AIGameTools

Suíte local de geração de mídia com sete ferramentas de IA, uma CLI unificada
(`aigametools`) e uma única interface web.

Há dois artefatos:

- **AppImage (casca)**: somente nosso código (CLI, server, UI compilada,
  instalador, receitas e assets pequenos). O usuário escolhe, em
  **Configurações → Ferramentas**, quais runtimes, pesos e animações baixar dos
  repositórios upstream; ferramentas com modelo gated pedem o token do próprio
  usuário na hora do download.
- **Container slim**: o mesmo modelo, rodando em Docker, com estado persistido
  em `/data`.

## Ferramentas

| Comando | Ferramenta | Tarefa |
|---|---|---|
| `aigametools audio speak` | Piper TTS | fala (CPU) |
| `aigametools audio music` | ACE-Step 1.5 | música (CPU) |
| `aigametools audio effect` | MOSS SoundEffect v2 | efeitos sonoros (GPU) |
| `aigametools image create/edit` | FLUX.2 Klein 4B | imagens (Vulkan/RDNA3) |
| `aigametools rig create` | SkinTokens | rigging automático de malhas (GPU) |
| `aigametools rig manual` | Blender + presets Mesh2Motion | rig manual: presets, juntas, skinning e weight painting (CPU) |
| `aigametools model3d create` | TRELLIS.2 | imagem → 3D (GPU) |
| `aigametools mesh cleanup/lod` | Blender headless | limpeza/watertight e LODs (CPU) |
| `aigametools animation create` | Blender headless | retarget de animações (CPU) |

As ferramentas de **malha** (`mesh.cleanup`/`mesh.lod`) também aparecem
diretamente no rail lateral quando o tipo **3D** está ativo (junto de Shape,
Textura, 3D rápido, Rig e Animação), e como atalhos no rodapé do viewport do
Shape (e de qualquer GLB): limpam o modelo e geram LODs com `lods.json` e normal
maps.

Na UI, o switch central do header alterna entre **Áudio**, **Imagem** e **3D**;
o rail à esquerda mostra as ferramentas do tipo ativo. A rota é sincronizada em
`/:tipo/:ferramenta` (ex.: `/3d/model3d.shape`) e o job selecionado em
`?jobid=...`, permitindo links diretos; as sidebars ficam no estado do backend.

### Nomeação local de jobs e assets (opcional)

Com o pacote **IA local (Bonsai 2 2B)** instalado, além dos botões de prompt
descritos abaixo, cada job concluído recebe um nome em inglês `snake_case` e
cada asset de mídia (imagem, áudio, modelo, textura) recebe seu próprio nome,
gerado após a saída existir. O nome do
job aparece no histórico/fila/detalhes e o nome do asset nos cards, players e
seletores do viewport; os arquivos publicados usam `<asset_slug>.<ext>`. Uma
chamada ao modelo é feita por nome (uma para o job e uma por asset). Arquivos
internos (`thumbnail`, `lods.json`, `*.report.json`, logs) não são nomeados.

O comportamento é ligado por padrão e pode ser desativado em **Configurações →
Geral → Nomeação de jobs e assets**. Sem o pacote instalado (ou com a opção
desligada), nada é baixado automaticamente e os nomes continuam como antes:
título derivado do prompt e arquivos `<tool>-<jobid>.<ext>`. No AppImage e no
container, o runtime e os ~547 MB de pesos são instalados/removidos manualmente
pelo card em **Configurações → Ferramentas**.

A mesma capacidade de animação da aba do navegador está disponível na CLI via
`aigametools animation create`, com clipes de arquivo ou do catálogo Mesh2Motion.
Os aliases `model3d cleanup|watertight|lod` também apontam para as ferramentas
de malha.

A aba **Animação** (`animation.create`) roda inteiramente no navegador: carregue
um modelo rigado (ex.: saída do `rig create`), envie um GLB/GLTF/FBX com clipes
ou escolha no **catálogo de animações prontas**, correlacione os ossos (auto +
manual) e exporte um GLB combinado, salvo no histórico/assets. Não usa GPU nem
runtime adicional.

O rig manual usa os presets de esqueleto (humano, raposa, pássaro, dragão, kaiju,
aranha, cobra, peixe e cavalo) e o solver/pintura de pesos adaptados do
[Mesh2Motion](https://github.com/Mesh2Motion/mesh2motion-app). O mesmo layout
editado na UI pode ser reproduzido no CLI via `rig-layout.json`; consulte o
[guia completo do rig manual via CLI](docs/rig-manual-cli.md).

O catálogo embute 342 animações CC0 do [Mesh2Motion](https://github.com/Mesh2Motion/mesh2motion-app)
(thumbnails SVG e metadados no pacote; os GLBs ~21 MB são baixados em
**Configurações → Ferramentas → Catálogo de animações**). Para regenerar:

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

aigametools animation create modelo_rigado.glb --catalog horse/walk -o animado.glb
aigametools animation create modelo_rigado.glb --source clipes.glb -o animado.glb
aigametools animation catalog list --rig human --query walk
```

## Layout

```
.
├── .github/             # workflow de build (AppImage + container no push da main)
├── appimage/            # AppRun, .desktop e ícone do AppImage unificado
├── build/               # manifesto, testes e utilitários de build
├── build-appimage.sh    # build do AppImage casca (CLI + UI + instalador)
├── build-container.sh   # builda a imagem slim (contexto montado + Dockerfile)
├── download-weights.sh  # legado: baixa/verifica pesos via Docker (dev)
├── src/cli/             # dispatcher, fetch e instalador de dependências
│   ├── dependencies.json  # catálogo de runtimes/pesos/animações e receitas
│   ├── python-runtime.env # Python portátil usado se o host não tiver 3.10+
│   └── recipes/           # receitas shell por ferramenta
├── src/ui/              # backend Python (server.py, tools.json) + dist compilado
├── src/ui/web/          # SPA React/Vite (compila para src/ui/dist)
└── src/tools/<tool>/    # fontes de empacotamento, Dockerfiles, patches e .env.example
    # ex.: mesh-tools = Blender headless (cleanup/watertight e LODs)
    #      local-llm = runtime CPU (llama.cpp) + Bonsai 2 2B para prompts e nomeação
```

Pesos, stages de build, `node_modules` e artefatos são ignorados pelo git — veja
`.gitignore`. O que é versionado é o necessário para reconstruir tudo a partir
do zero.

## Requisitos

- Linux x86_64.
- **Python 3.10+** no host é opcional: o AppImage usa o `python3` do sistema
  quando compatível e, se não houver, baixa um Python portátil para a pasta de
  dados na primeira execução.
- **Docker** apenas para o container.
- **Node.js 20+ / npm** apenas para compilar o frontend.
- **GPU AMD (ROCm) ou NVIDIA (CUDA 12.8+)** para FLUX, MOSS, SkinTokens e
  TRELLIS.2; Piper, ACE-Step e Blender (malha/LOD) rodam em CPU.
- Blender headless usa as bibliotecas X11/OpenGL do host (presentes em desktops
  Linux convencionais). O host usado no desenvolvimento é uma RX 7600 (gfx1102,
  alvo `gfx1100`).
- Espaço: o AppImage tem poucos MB; runtimes e pesos baixados ocupam a pasta de
  dados (instalar tudo pode passar de ~80 GB). Baixe só o que for usar.
- Rede na primeira utilização (download das dependências) e no build (imagens
  base, pacotes Python e frontend).
- Opcional: `HF_TOKEN` para repositórios gated. Na UI, o token é solicitado no
  card da ferramenta e não é persistido.

## Rebuild em uma máquina nova

```bash
git clone <URL_DESTE_REPO> aigametools
cd aigametools

# configurações locais (não versionadas), quando usar o container
cp src/tools/flux2-klein-4b/.env.example src/tools/flux2-klein-4b/.env

# 1) compila o frontend + empacota o AppImage casca (sem Docker)
./build-appimage.sh

# 2) testes da casca (e, opcionalmente, geração)
build/test_appimage.sh --shell-only
build/test_appimage.sh --deps-only   # baixa piper/mesh para o diretório de teste
build/test_appimage.sh
```

O `build-appimage.sh` compila o frontend automaticamente (`npm ci` quando
necessário) e grava o AppImage na raiz. Todo o resto é gerado em
`.build-aigametools/` (ignorado pelo git). Etapas úteis:

```bash
./build-appimage.sh --prepare        # valida dependências e mostra o plano
./build-appimage.sh --skip-web       # reempacota usando src/ui/dist existente
./build-appimage.sh --cpu-limit 16   # limita mksquashfs a 16 núcleos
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

Os pesos são baixados sob demanda pela UI (**Configurações → Ferramentas**) ou
pela CLI (`aigametools deps install <tool>`). Tudo fica em
`$AIGAMETOOLS_DATA_DIR` (AppImage/CLI) ou `/data/state` (container).

`build/weights.json` + `download-weights.sh` continuam disponíveis como
utilitário de desenvolvimento para pré-popular caches (legado, fora do fluxo do
AppImage):

```bash
./download-weights.sh --all
./download-weights.sh --only ace,trellis
./download-weights.sh --verify
```

## Configurações → Ferramentas

A engrenagem da topbar abre um **modal** com duas abas:

- **Geral**: versão do catálogo, modo (AppImage/container), endpoint, workspace,
  uploads/saídas, diretório de estado, espaço em disco, GPU (vendor/arquitetura).
- **Geral**: lê `/api/health` e `/api/ui-state`; inclui o toggle de nomeação
  automática de jobs/assets (padrão ligado) e o aviso quando o pacote
  `localai` não está instalado.
- **Ferramentas**: um card por dependência, com modelo, licença, origem, status
  de runtime/pesos, tamanho e ações de baixar/reinstalar/remover. Os downloads
  entram numa **fila** (uma instalação por vez) com **pausar/retomar/cancelar**,
  progresso real (bytes, velocidade, ETA), etapa atual e log no próprio card.
  Vale igualmente no AppImage e no container, incluindo o card **IA local
  (Bonsai 2 2B)** para baixar/gerenciar runtime (`llama.cpp` CPU) e pesos.

O catálogo fica em `src/cli/dependencies.json` e as receitas em
`src/cli/recipes/`. Cada receita baixa dos repositórios upstream fixados por
commit e aplica apenas nossos wrappers/patches. Ferramentas com token externo
(TRELLIS.2/DINOv3) pedem o token ao iniciar o download.

## Testes

`build/test_appimage.sh` roda todos os testes em sequência, monitora
RAM/VRAM/`rocm-smi` antes e depois de cada job, valida os formatos de saída e
grava logs/saídas em `.build-aigametools/tests/`:

```bash
build/test_appimage.sh --shell-only   # casca: info, deps status e UI (sem baixar)
build/test_appimage.sh --deps-only    # baixa piper/mesh para o diretório de teste
build/test_appimage.sh                # bateria completa
build/test_appimage.sh --only trellis,ui
build/test_appimage.sh --skip-gpu
```

## Container slim (downloads sob demanda)

O container entrega apenas o nosso código: CLI, server, UI compilada, manifesto e
receitas de instalação. **Nenhum** runtime, peso ou animação de terceiros é
embutido. Para buildar, compile o frontend antes (o `dist` não é versionado):

```bash
cd src/ui/web && npm ci && npm run build && cd ../../..
./build-container.sh                 # gera aigametools:slim
```

O `build-container.sh` monta um contexto enxuto em
`.build-aigametools/slim-context` e copia, via
`build/stage-installer-assets.py`, só wrappers/patches/docs nossos. Esses assets
pequenos (wrappers, recipes e licenças) são embutidos na imagem no build: após
adicionar/alterar uma dependência no manifesto, rode `./build-container.sh` de
novo e recrie o container (uma imagem antiga não ganha os novos assets).

Rodando com GPU AMD (ROCm) + Vulkan:

```bash
docker run --rm -p 7860:7860 \
  --device=/dev/kfd --device=/dev/dri --group-add video --group-add render \
  -v aigametools-data:/data aigametools:slim
```

Com NVIDIA (nvidia-container-toolkit):

```bash
docker run --rm -p 7860:7860 --gpus all \
  -v aigametools-data:/data aigametools:slim
```

Abra a UI, vá em **Configurações → Ferramentas** e baixe runtime e/ou pesos da
ferramenta desejada. Os arquivos vão para `/data/state` (persistente no volume):

- runtimes: `/data/state/runtimes/<tool>`
- pesos/vozes: `/data/state/tools/<tool>`
- catálogo de animações: `/data/state/animation-catalog`

Pela CLI, os mesmos comandos existem no container:

```bash
docker run --rm -v aigametools-data:/data aigametools:slim deps status
docker run --rm -v aigametools-data:/data aigametools:slim deps install pipertts
docker run --rm -v aigametools-data:/data aigametools:slim deps install trellis2model --parts runtime
docker run --rm -v aigametools-data:/data aigametools:slim deps install trellis2model --parts models --token hf_...
docker run --rm -v aigametools-data:/data aigametools:slim deps remove fluximage
```

O token do Hugging Face (DINOv3 gated) é pedido no início do download e vale
apenas para aquela execução; há também a opção de usar o espelho público. O
`AIGAMETOOLS_FETCH_ON_JOB` fica `0` no container slim: jobs de uma ferramenta
sem runtime falham com uma mensagem apontando para Configurações → Ferramentas.

O **AppImage** segue o mesmo modelo de casca (`./build-appimage.sh`), rodando
direto no host e guardando runtime/pesos/caches em `~/.local/share/aigametools`.
Libs Python compartilhadas entre os runtimes instalados são fixadas em
`build/constraints-common.txt`; as exceções (mosssfx, skintokensrig) estão
documentadas nesse arquivo.

## NVIDIA (CUDA)

O AppImage e o container detectam GPU NVIDIA automaticamente (`nvidia-smi` ou
`/dev/nvidiactl`) e usam CUDA em vez de ROCm. O alvo são as placas de 8 GB mais
comuns (Ampere `8.6`, Ada `8.9`, Blackwell `12.0`), com wheels PyTorch **cu128**
por padrão.

- A casca, a fila de downloads e as ferramentas CPU não mudam; em NVIDIA as
  receitas instalam `torch` CUDA e, no TRELLIS.2, compilam as extensões com
  `nvcc` vendorizado em `$AIGAMETOOLS_DATA_DIR` (nada no sistema).
- A arquitetura CUDA é detectada via `nvidia-smi` (ex.: `8.9`); para compilar
  para várias placas ou fixar: `TORCH_CUDA_ARCH_LIST="8.6 8.9 12.0+PTX"`.
- Driver mais antigo: sobrescreva o índice, ex.
  `AIGAMETOOLS_CUDA_INDEX_URL=https://download.pytorch.org/whl/cu126`.
- FLUX usa Vulkan por padrão (funciona com o driver NVIDIA); para compilar com
  CUDA: `FLUX_BACKEND=cuda`.
- Container com NVIDIA: use `--gpus all` (nvidia-container-toolkit) em vez de
  `--device=/dev/kfd`.
- Em 8 GB, use o perfil de baixa VRAM (`--profile low-vram`) e um job por vez.
- A máquina de referência do projeto é AMD/ROCm; o caminho NVIDIA é mantido em
  paralelo e deve ser validado quando houver hardware disponível.

## Desenvolvimento da UI (container dev)

Padrões e regras da interface (formulários, cadeias entre ferramentas,
viewport, assets e checklist para ferramentas novas): veja
[docs/padroes-ui.md](docs/padroes-ui.md).

Ambiente dev com o código montado por bind mount, recarga em tempo real e
**geração real** (GPU RX 7600):

- **Frontend**: Vite com HMR em <http://localhost:7860>
- **Backend**: `server.py` em <http://localhost:7861>, reinicia sozinho (watchfiles) ao editar `server.py`/`tools.json`
- **Runtimes e pesos reais**: baixados pela UI em **Configurações →
  Ferramentas** (ou `deps install`), gravando em `/data/state/runtimes/<tool>`
  e `/data/state/tools/<tool>`. Sem mock (`AIGAMETOOLS_UI_MOCK=0`); as
  ferramentas geram de verdade no container depois do download
- **Assets do instalador**: `./build-container.sh --dev` estágio
  `.build-aigametools/installers` e monta em `/opt/aigametools/cli/installers` —
  assim o card de qualquer dependência encontra recipes/wrappers no dev
- **Catálogo de animações**: baixado em **Configurações → Ferramentas →
  Catálogo de animações** para `/data/state/animation-catalog` (no navegador o
  catálogo de desenvolvimento em `src/ui/web/public/animation-catalog` continua
  servido pelo Vite)
- **Sidebar por prontidão**: ferramentas cujo pacote de runtime/modelos não está
  `installed`/`embedded` não aparecem nos menus do trilho nem nas ações de cadeia; quando
  falta pelo menos uma, aparece o botão **Extensões** no fim do trilho, que abre
  `Configurações → Ferramentas`. `localai` é opcional e não bloqueia ferramentas.
- **GPU**: `/dev/kfd` + `/dev/dri` com GIDs de `video`/`render` do host; os
  no caminho AMD os runtimes são compilados para **gfx1102 nativo** — não definir
  `HSA_OVERRIDE_GFX_VERSION` (quebra o match de code objects)
- **Workspace**: uploads/saídas em `./.dev-workspace/.aigametools/`
- **Estado**: volume nomeado `aigametools-dev-state` (`/data/state`); caches de
  HF/Triton das ferramentas crescem ali

```bash
./build-container.sh --dev        # build + subir
./build-container.sh --dev-logs   # acompanhar logs
./build-container.sh --dev-down   # derrubar
```

O navegador usa o Vite (7860); `/api` e `/tools.json` vão por proxy para o
backend em `7861` (o alvo é configurável via `VITE_BACKEND_URL` no
`vite.config.ts`). Edite `src/ui/web/src/**` (HMR instantâneo) e
`src/ui/server.py` (reload automático) direto no host. `node_modules` do
container fica em volume próprio, com `npm ci` no primeiro boot; `npm run
build` dentro do container grava o `dist` no host (compartilhado com o
backend e o empacotamento do AppImage).

## Dados e limpeza

O projeto separa estado interno de arquivos gerados:

- **Estado de execução** (fila, metadados de jobs, logs, caches, Python portátil
  e dependências baixadas): `~/.local/share/aigametools` (respeita
  `XDG_DATA_HOME`), configurável por `AIGAMETOOLS_DATA_DIR`. No container slim:
  `/data/state`, com `runtimes/<tool>`, `tools/<tool>`, `animation-catalog/`,
  `cache/`, `toolchain/` e `setup/`. Apagar essa pasta desinstala tudo o que o
  app baixou (runtimes, pesos, Python, caches e histórico de downloads).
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
