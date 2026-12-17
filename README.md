# AIGameTools

Suíte local de geração de mídia com sete ferramentas de IA, uma CLI unificada
(`aigametools`) e uma única interface web.

Há dois artefatos:

- **AppImage completo/offline** (`AIGameTools-x86_64.AppImage`): runtimes, pesos
  e catálogo embutidos, sem download em tempo de execução.
- **Container slim**: somente nosso código (server/UI/CLI/instalador). O usuário
  escolhe, em **Configurações → Ferramentas**, quais runtimes, pesos e animações
  baixar dos repositórios upstream.

## Ferramentas

| Comando | Ferramenta | Tarefa |
|---|---|---|
| `aigametools audio speak` | Piper TTS | fala (CPU) |
| `aigametools audio music` | ACE-Step 1.5 | música (CPU) |
| `aigametools audio effect` | MOSS SoundEffect v2 | efeitos sonoros (ROCm) |
| `aigametools image create/edit` | FLUX.2 Klein 4B | imagens (Vulkan/RDNA3) |
| `aigametools rig create` | SkinTokens | rigging automático de malhas (ROCm) |
| `aigametools rig manual` | Blender + presets Mesh2Motion | rig manual: presets, juntas, skinning e weight painting (CPU) |
| `aigametools model3d create` | TRELLIS.2 | imagem → 3D (ROCm) |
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
título derivado do prompt e arquivos `<tool>-<jobid>.<ext>`. No container, o
runtime e os ~547 MB de pesos são instalados/removidos manualmente pelo card em
**Configurações → Ferramentas**; no AppImage tudo fica embutido/offline.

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

aigametools animation create modelo_rigado.glb --catalog horse/walk -o animado.glb
aigametools animation create modelo_rigado.glb --source clipes.glb -o animado.glb
aigametools animation catalog list --rig human --query walk
```

## Layout

```
.
├── appimage/            # AppRun, .desktop e ícone do AppImage unificado
├── build/               # download/verificação de pesos, manifesto e testes
├── build-appimage.sh    # build principal (staging + frontend + squashfs)
├── build-container.sh   # builda a imagem slim (contexto montado + Dockerfile)
├── download-weights.sh  # baixa/verifica os pesos via Docker (build do AppImage)
├── src/cli/             # dispatcher, fetch e instalador de dependências
│   ├── dependencies.json  # catálogo de runtimes/pesos/animações e receitas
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
- **Docker** para construir os runtimes e baixar/verificar pesos.
- **Node.js 20+ / npm** para compilar o frontend.
- **GPU AMD com ROCm** para FLUX, MOSS, SkinTokens e TRELLIS.2; Piper, ACE-Step e
  Blender (malha/LOD) rodam em CPU.
- Blender headless usa as bibliotecas X11/OpenGL do host (presentes em desktops
  Linux convencionais). O host usado no desenvolvimento é uma RX 7600 (gfx1102, alvo
  `gfx1100`).
- Espaço em disco: o build do AppImage exige no mínimo 120 GB livres por padrão
  (`--min-free-gb`); pesos ~65 GB + staging/AppImage ~55 GB.
- Rede no build (imagens base, pacotes Python e clones upstream fixados por commit)
  e também na instalação sob demanda do container.
- No container slim, instalar tudo pode ocupar ~80 GB em `/data/state`; baixe só
  o que for usar.
- Opcional: `HF_TOKEN` para repositórios gated. O downloader do build lê o token
  de `src/tools/trellis2/.env` (ignorado pelo git). No container, o token é
  solicitado na hora do download do TRELLIS.2 e não é persistido.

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
./build-appimage.sh --cpu-limit 16   # limita builds Docker/MAX_JOBS/mksquashfs a 16 núcleos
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

## Configurações → Ferramentas

A engrenagem da topbar abre um **modal** com duas abas:

- **Geral**: versão do catálogo, modo (AppImage/container), endpoint, workspace,
  uploads/saídas, diretório de estado, espaço em disco, GPU/ROCm e arquitetura.
- **Geral**: lê `/api/health` e `/api/ui-state`; inclui o toggle de nomeação
  automática de jobs/assets (padrão ligado) e o aviso quando o pacote
  `localai` não está instalado.
- **Ferramentas**: um card por dependência, com modelo, licença, origem, status
  de runtime/pesos, tamanho e ações de baixar/reinstalar/remover. O progresso e
  o log aparecem no próprio card; downloads são canceláveis. No container inclui
  o card **IA local (Bonsai 2 2B)** para baixar/gerenciar runtime
  (`llama.cpp` CPU) e pesos sob demanda.

O catálogo fica em `src/cli/dependencies.json` e as receitas em
`src/cli/recipes/`. Cada receita baixa dos repositórios upstream fixados por
commit e aplica apenas nossos wrappers/patches. Ferramentas com token externo
(TRELLIS.2/DINOv3) pedem o token ao iniciar o download.

## Testes

`build/test_appimage.sh` roda todos os testes em sequência, monitora
RAM/VRAM/`rocm-smi` antes e depois de cada job, valida os formatos de saída e
grava logs/saídas em `.build-aigametools/tests/`:

```bash
build/test_appimage.sh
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

Rodando com GPU AMD/ROCm + Vulkan:

```bash
docker run --rm -p 7860:7860 \
  --device=/dev/kfd --device=/dev/dri --group-add video --group-add render \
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

O **AppImage** continua sendo o artefato completo/offline (`./build-appimage.sh`).
Libs Python compartilhadas entre os runtimes do AppImage são fixadas em
`build/constraints-common.txt`; as exceções (mosssfx, skintokensrig) estão
documentadas nesse arquivo.

## Desenvolvimento da UI (container dev)

Padrões e regras da interface (formulários, cadeias entre ferramentas,
viewport, assets e checklist para ferramentas novas): veja
[docs/padroes-ui.md](docs/padroes-ui.md).

Ambiente dev com o código montado por bind mount, recarga em tempo real e
**geração real** (GPU RX 7600):

- **Frontend**: Vite com HMR em <http://localhost:7860>
- **Backend**: `server.py` em <http://localhost:7861>, reinicia sozinho (watchfiles) ao editar `server.py`/`tools.json`
- **Runtimes e pesos reais**: o staging do AppImage é montado read-only em
  `/opt/aigametools/staging`; no boot, `build/dev-seed.py` cria symlinks em
  `/data/state/runtimes/<tool>` e `/data/state/tools/<tool>` (além do catálogo
  em `/data/state/animation-catalog`). Os cards podem remover (desfazendo o
  symlink/diretório real e gravando marcador em `/data/state/.removed`) e
  baixar de novo para diretórios reais no volume, sem tocar no staging. Sem mock
  (`AIGAMETOOLS_UI_MOCK=0`); as 6 ferramentas geram de verdade no container
- **Assets do instalador**: `./build-container.sh --dev` estágio
  `.build-aigametools/installers` e monta em `/opt/aigametools/cli/installers` —
  assim o card de qualquer dependência encontra recipes/wrappers no dev
- **Catálogo de animações**: no dev o catálogo vendorizado em
  `src/ui/web/public/animation-catalog` é a fonte do symlink
  `/data/state/animation-catalog` e é servido pelo backend; o card aparece como
  instalado sem baixar de novo (no slim puro o download continua necessário e
  pode ser removido/baixado de novo normalmente)
- **Sidebar por prontidão**: ferramentas cujo pacote de runtime/modelos não está
  `installed`/`embedded` não aparecem nos menus do trilho nem nas ações de cadeia; quando
  falta pelo menos uma, aparece o botão **Extensões** no fim do trilho, que abre
  `Configurações → Ferramentas`. `localai` é opcional e não bloqueia ferramentas.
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

O navegador usa o Vite (7860); `/api` e `/tools.json` vão por proxy para o
backend em `7861` (o alvo é configurável via `VITE_BACKEND_URL` no
`vite.config.ts`). Edite `src/ui/web/src/**` (HMR instantâneo) e
`src/ui/server.py` (reload automático) direto no host. `node_modules` do
container fica em volume próprio, com `npm ci` no primeiro boot; `npm run
build` dentro do container grava o `dist` no host (compartilhado com o
backend e o empacotamento do AppImage).

## Dados e limpeza

O projeto separa estado interno de arquivos gerados:

- **Estado de execução** (fila, metadados de jobs, logs, caches e dependências
  baixadas no container): `~/.local/share/aigametools` (respeita
  `XDG_DATA_HOME`), configurável por `AIGAMETOOLS_DATA_DIR`. No container slim:
  `/data/state`, com `runtimes/<tool>`, `tools/<tool>` e `animation-catalog/`.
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
