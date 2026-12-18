# Padrões de UI e integração — AIGameTools

Referência para implementações futuras (novas ferramentas, novas capacidades
como animação, etc.). Toda evolução da interface deve seguir estes padrões.

## Arquitetura do estúdio (4 regiões)

`src/ui/web/src/components/StudioLayout.tsx`:

1. **Topbar** — esquerda (menu do painel de criação + marca/workspace), **switch
   central de tipo** (Áudio · Imagem · 3D) em pill segmentado com indicador
   deslizante, direita (fila/histórico, configurações, assets). O grupo de tipo
   ocupa a coluna central do grid do header.
2. **ToolRail** — barra vertical estreita que lista **diretamente todas as
   ferramentas prontas do tipo ativo** (um botão por ferramenta, com ícone
   exclusivo + nome; sem categorias/flyout/subgrupos). Rola verticalmente com
   scrollbar fina quando necessário. `Malha`, `Rigging` e `Animação` ficam no
   tipo **3D**. A ferramenta ativa fica destacada; `Extensões` fica no rodapé
   quando falta alguma dependência.
3. **ConfigPanel** (~320px, recolhível) — header com nome padronizado,
   descrição em até 2 linhas e tag/link para a fonte; configuração da ferramenta
   ativa com scroll próprio (`.config-scroll`), botão **Gerar fixo no rodapé**
4. **Viewport** (flex-1) + **AssetsPanel** (~300px, recolhível)

Estado global em `state/store.tsx` (`WorkspaceProvider`): formulário por
ferramenta (`values`/`files`/`advanced` persistem ao trocar de ferramenta),
jobs (polling 2,5s), tipo ativo (`activeType`), última ferramenta por tipo
(`aigametools.toolByType` em localStorage), seleção de viewport
(`selectedJobId`), colapso dos painéis (persistido no backend via ui-state,
fora da URL). Cada job tem `label` (nome da tool) e `title` (nome amigável
derivado do prompt/entrada, com fallback para o label).

### Rotas e sincronização de URL

- Roteamento com **`react-router-dom` em library mode** (`BrowserRouter`,
  hooks de location/navigation/matchPath).
- Formato: `/:typeId/:toolId` (ex.: `/audio/audio.speak`,
  `/3d/model3d.shape`); job selecionado usa a query `?jobid=<id>`. `/` e
  rotas inválidas redirecionam canonicalmente para o tipo/ferramenta válidos
  (`replace`).
- Alternar o **tipo no header** muda o path da ferramenta lembrada daquele tipo
  e **preserva o `jobid`/job selecionado** (o viewport continua no job, mesmo
  que o tipo ativo seja outro); o formulário passa para a ferramenta do tipo.
- Selecionar um job atualiza o path para o tipo/ferramenta do job e adiciona
  `?jobid=...`; limpar a seleção remove apenas o `jobid`.
- Deep link com `jobid` busca o job diretamente pela API (não depende da
  paginação/lista em memória); se não existir mais, o canvas mostra o estado
  **“Job não encontrado”** com opção de limpar a seleção.
- `popstate`/voltar-avançar reaplica path + query no store. Sidebars **não**
  entram na URL (continuam somente no `ui-state` do backend).
- O backend (`_serve_web`) serve `index.html` para rotas SPA conhecidas
  (`/<type>/<tool>`) sem afrouxar bloqueios de extensões/traversal.

## Formulários (ConfigPanel)

- **Header**: `label` curto/substantivo padronizado em `tools.json`; `ui.tagline`
  descreve o que a ferramenta faz em no máximo duas linhas (`.tagline` com
  `line-clamp: 2`); `ui.source` renderiza uma tag/link externo (`label` + `url`)
  para o repositório, modelo ou página da empresa.
- **Todo o conteúdo abaixo do header rola** (`.config-scroll` com
  `overflow-y: auto; min-height: 0;` e filhos `flex: none`). Nunca criar
  scroll interno dentro do form (ex.: body do accordion).
- **Botão Gerar fixo no rodapé** (`.config-foot`), renderizado pelo
  `ConfigPanel` — os tools **não** renderizam botão próprio.
- Campos vêm de `src/ui/tools.json` (`fields`), agrupados por
  `group: "primary" | "advanced"`. Avançados ficam no accordion
  `AdvancedSettings` — **sem contadores/estatísticas** e **sem campo
  "argumentos extras (CLI)"**: a UI é 100% form-oriented, a CLI 100%
  CLI-oriented. Todo flag útil do engine tem um campo de form com tooltip
  (ex.: FLUX tem sampler/scheduler/HiRes/Control/VRAM como avançados).
- **Qualidade de campo** (padrão obrigatório para campos novos):
  - `tooltip` — explicação técnica em PT-BR (ícone de info acessível por
    hover + teclado) para campos com nome técnico;
  - `datalist` — sugestões de autocomplete para texto/número livres;
  - `optionLabels` — rótulos amigáveis para selects (o valor enviado ao CLI
    continua sendo o original); **texto livre + datalist** em vez de select
    quando valor custom deve continuar possível;
  - labels simples em PT-BR, placeholders com exemplos reais;
  - texto livre + datalist em vez de select quando valor custom deve ser
    possível (ex.: voice do Piper).
- Ação de geração: `useSubmitJob(tool)` → `collectValues()` em
  `tools/shared.ts`. **Campos `required` vazios devem ser bloqueados no
  frontend** (o `collectValues` registra `missing` — não confie só na
  validação do servidor; o `continue` de campo vazio jamais deve pular o
  check de required).
- Uploads usam `UploadArea` (POST `/api/upload`, header `X-Filename`).
- O help da CLI é **gerado do tools.json** (script
  `.build-aigametools/gen-helps.py`): toda mudança de campo deve regenerar
  `aigametools help <grupo>` para manter a correspondência form↔CLI 1:1.

## Integração entre ferramentas (cadeias)

Fonte única de verdade: `useArtifactActions(artifact, sourceToolId)` em
`components/ArtifactViews.tsx`. Mapa vigente:

| Origem (saída) | Ação | Alvo (entrada) |
|---|---|---|
| Imagem (criar/editar/prévia do 3D) | "Editar esta imagem" / "Continuar editando…" | `image.edit` → `ref_image` |
| Imagem (criar/editar/prévia do 3D) | "Imagem para 3D" | `model3d.create` → `image` |
| GLB do 3D | "Rigar esta malha" | `rig.create` → `input` |
| GLB do Rig | "Animar este modelo" | `animation.create` → `target` |
| GLB (Shape/Textura/Rig/Animação) | "Deixar watertight" | `mesh.cleanup` → `mesh` |
| GLB (Shape/Textura/Rig/Animação) | "Gerar LODs" | `mesh.lod` → `mesh` |
| GLB rigado (CLI/Assets) | (histórico) | `animation.retarget` (server-side, tipo 3D) |
| GLB da Animação | "Adicionar mais animações" | `animation.create` → `target` |
| Fala / Sound Effect | "Usar como referência musical" | `audio.music` → `reference_audio` |
| GLB do Rig / WAV da Música | (endpoint — só download) | — |

Regras:

- **As ações sempre aparecem** (mesmo com o usuário já na ferramenta alvo);
  o label pode se adaptar ("Continuar editando a partir deste").
- O fluxo técnico é sempre o mesmo: baixa o artifact (`fetch`) → envia via
  `/api/upload` → `setFile` na ferramenta alvo → troca de ferramenta → toast
  com o destino.
- Pontos de exposição das ações:
  1. **Barra flutuante do viewport** (`FloatingActions`) — botões `.va-chain`
     com label, além de ampliar/download e o ícone de info que abre o
     popover de detalhes.
  2. **Popover de detalhes** (`JobDetailsPopover`, ancorado na barra) — seção
     "Enviar para…" para assets fora do viewport, além de todas as entradas
     usadas (prompt, arquivos-base com path e preview, jobs referenciados) e
     parâmetros/avançados.
- **Botão "usar do canvas"** (`CanvasSourceButton`): abaixo do upload em
  ferramentas com entrada compatível; **condicional** — só aparece se houver
  artifact do tipo aceito no job selecionado no viewport (imagem p/
  Editar/3D, modelo p/ Rig).
- **Drag & drop de assets**: cards de Assets são `draggable` com payload
  `application/x-aigametools-asset` (JSON: `url`, `name`, `type`);
  `UploadArea` aceita o drop (baixa → upload → setFile) **sem quebrar** o
  drop de arquivos comuns.

## Ações de artifact e ferramentas de pós-processamento

Todas as ferramentas do catálogo (`tools.json`) aparecem diretamente no
ToolRail no tipo correspondente (`tools.json.types`) — inclusive
`mesh.cleanup`, `mesh.lod`, `model3d.background` e `animation.retarget`. As
cadeias de `useArtifactActions` continuam como atalhos no viewport/rodapé
(ex.: "Deixar watertight", "Gerar LODs", "Rigar esta malha"), mas não
substituem a entrada no rail.

`ui.hidden: true` permanece apenas como escape para aliases de integração sem
tela própria; não usar para esconder ferramentas do catálogo. A aba **Animação**
client-side (`animation.create`) e o **Retarget** server-side
(`animation.retarget`, Blender) ficam ambos no tipo **3D**.

## Viewport e sistema de canvas

- Fundo escuro full-bleed (`--viewport`). É a área principal de trabalho.
- **Seleção manda no viewport**: se há job selecionado (Assets, Histórico,
  fila ou `?jobid=`) o viewport renderiza esse job **antes** de qualquer
  workspace client-side. `AnimationWorkspace` só aparece com
  `animation.create` ativo e sem job selecionado; clicar diretamente em uma
  tool `ui.client` no rail limpa a seleção, mas trocar o **tipo no header**
  preserva o job selecionado (há botão "Voltar para …" quando um asset é
  exibido com a tool client-side ativa).
- `pickArtifact(job, assetKey)` em `tools/shared.ts` continua sendo a única
  regra de seleção (asset selecionado → primário → primeiro).
- **CanvasWorkbench** (`components/canvas/CanvasWorkbench.tsx`) organiza o job
  terminal em três camadas:
  1. palco principal (`foco`) para o asset selecionado;
  2. dock inferior de cards quadrados quando há múltiplos assets, usado para
     navegar entre todos os resultados disponíveis (não existe modo Grade).
- **Roteamento por tipo de artifact**, não por ID de ferramenta: imagem
  (lightbox/comparação), áudio (waveform), modelo (viewer 3D com animação
  embutida) e arquivo (card com download). Extras específicos de ferramenta
  entram por metadados/contexto (ex.: comparação), nunca duplicando o layout
  base no `Viewport`.
- **Cards quadrados de assets**: `ArtifactGallery` + `ArtifactCard`
  (`components/canvas/ArtifactGallery.tsx`) em proporção `1:1`, com badge de
  papel (`model`, `preview`, `texture`, `normal-map`, `lod`, `audio`, `file`),
  seleção destacada, numeração de variação e fallback visual por tipo. Texturas
  usam fundo xadrez e `contain`; modelos usam thumbnail quando disponível;
  áudio usa waveform/ícone. Apenas o asset selecionado (e no máximo o par de
  comparação) cria contexto 3D.
- **Papéis de artifact**: `Artifact.role` é opcional e preenchido no servidor a
  partir dos padrões/publicação, com fallback no cliente para jobs antigos.
  Novos tipos de saída devem declarar `role` em `tools.json`/classificação para
  aparecerem agrupados corretamente nos cards e comparações.
- **Comparação antes/depois**: botão `A/B` no palco 2D e grupo `Comparar` no
  toolbar 3D. Fontes vêm de `getCompareCandidate` (entrada do job via
  `/api/jobs/:id/inputs/:field` ou job referenciado por `source_job`).
  - imagens/texturas: cortina arrastável com teclado (`CompareSlider`);
  - modelos/malhas/LODs/rigs: dois GLBs na mesma cena, com `Lado a lado` ou
    alternância `A`/`B` e câmera compartilhada;
  - mídias incompatíveis (ex.: imagem de entrada → modelo 3D) não usam cortina;
    a referência aparece como card/PiP.
- **Cluster 3D no canto (nunca no centro)**: `viewer-corner-cluster` no canto
  superior direito com:
  - **gizmo de orientação estilo Blender** (`OrientationGizmo`): círculo maior
    com eixos `X/Y/Z` e `-X/-Y/-Z` clicáveis; clique em eixo anima a câmera para
    a vista correspondente, arraste dentro do círculo orbita, roda do mouse
    aproxima/afasta e o centro enquadra a vista. Eixos voltados para trás ficam
    mais discretos; o gizmo acompanha a câmera em tempo real sem novo contexto
    WebGL;
  - **rail vertical de botões pequenos icon-only** abaixo do gizmo
    (`ViewerControlRail` + `RailButton`), com tooltip e estado ativo:
    enquadrar, auto-rotação, projeção, shading (`Tx`/`Cl`/`Wire`), grid,
    ossos, iluminação e comparação A/B; em cenas editáveis também os modos de
    transformação (gizmo/mover/rotar/escalar, mundo/local, snap) e ações de
    enquadramento/foco específicas de animação/rig.
  - O grupo “Visão/Vista” foi removido de todos os viewers: vistas ortogonais
    são responsabilidade exclusiva do gizmo de orientação. Não usar
    `SceneToolbar` central sobre modelos; ele fica restrito aos controles 2D do
    canvas (`A/B` de comparação de imagem).
- **Preferências do viewport 3D** (`viewerPrefs`) ficam no user state
  (`ui-state.json`, seção `viewer`) e valem para todos os previews:
  `auto_rotate`, `skeleton`, `grid`, `lighting`, `shading`, `projection`
  (e `wireframe` legado). O servidor valida os valores permitidos. Botões só
  aparecem quando a capacidade existe (ossos só com esqueleto, animação só com
  clipes).
- **Cenas 3D compartilham setup**: `components/canvas/viewerStage.ts` aplica
  iluminação, grid, shading/material override e enquadramento; luzes e grid dos
  engines (`rigEngine`, `animation/engine.ts`) são marcados com
  `userData.stageLight`/`stageGrid` para obedecer às mesmas preferências.
- Alturas: o palco usa o espaço disponível com dock em fluxo (sem sobrepor a
  barra de ações) e cap de imagem (`max-height: calc(100vh - 250px)` na área de
  trabalho). A barra flutuante de ações mantém no máximo 2 ações visíveis; as
  demais ficam em **Mais**.
- **Barra flutuante de ações**: no máximo **2 ações** visíveis; as demais ficam
  no botão **Mais** (ícone, dropdown acima da barra). Em viewports estreitos os
  botões viram somente ícone e o nome do arquivo some, para a barra nunca sair
  da tela (container query em `.viewport`).
- Empty state contextual por ferramenta, citando as cadeias possíveis; erros,
  cancelados, sem artefatos e carregamento do job nunca deixam o viewport vazio.

### Estados de carregamento por tipo de asset

Fonte única: `components/canvas/LoadingStage.tsx`
(`loadingPresetFor` + `AssetLoadingStage`). O loading tem a forma do preview
final, usa input real quando disponível e nunca é só spinner genérico.

| Contexto | Visual de carregamento |
|---|---|
| `audio.speak` / `audio.music` / `audio.effect` | Skeleton de waveform no formato do player (`speak` com pulsos de fala, `effect` irregular, `music` com grade rítmica/camadas). |
| `image.create` | Palco quadrado com manchas de cor/imagem desfocadas que ganham foco/nitidez em loop; grade de cards skeleton em lotes. |
| `image.edit` / `model3d.background` | Imagem original real (`ref_image`/input) no palco com linha de comparação percorrendo em loop; lado “depois” recebe blur/contraste/cor. Fallback abstrato se o input não carregar. |
| `model3d.create` | Palco 3D com grade, câmera orbital e wireframe/pontos procedurais se montando com plano de scan. |
| `model3d.shape` | Referência de imagem em PiP + silhueta 3D procedural extrudando; imagem borrada/scan. |
| `model3d.texture` | Shape/modelo de origem (quando disponível) com varredura de textura/luz; fallback em card quadrado xadrez sendo “pintado”. |
| `mesh.cleanup` | Malha original no canvas 3D com plano/onda de scan e contornos sendo fechados visualmente. |
| `mesh.lod` | Malha original com anéis/estágios de simplificação progressiva (LOD). |
| `rig.create` / `rig.manual` | Modelo original no canvas 3D, dessaturado, com esqueleto/juntas sendo desenhados e heatmap de pesos por varredura. |
| `animation.create` / `animation.retarget` | Modelo alvo com ghost de esqueleto/origem, mini-timeline e rastro de movimento. |
| Arquivo/genérico | Card skeleton neutro no formato do preview de arquivo. |

Regras obrigatórias:

- `queued`: skeleton em repouso/pulso lento com texto “Na fila”; `running`:
  animação ativa com mensagem real do job. Não exibir percentual fictício;
  progresso real só se o backend expor `progress` no snapshot.
- Transição para o resultado com crossfade curto mantendo dimensões; erro ou
  cancelamento interrompe a animação e cai no `JobStatusPanel`.
- Respeitar `prefers-reduced-motion`: versão estática do skeleton + texto de
  status; acessibilidade com `role="status"`/`aria-live="polite"`.
- Performance: efeitos 2D em CSS/SVG; efeito 3D usa no máximo um canvas
  leve/renderer existente; nunca criar WebGL por card.
- A tela de loading não bloqueia cancelamento na fila/topbar nem navegação.
- Nova ferramenta deve escolher um `LoadingPresetId` (ou fallback `file`) e,
  se necessário, definir quais inputs reais alimentam o loading.

## Fila e histórico (CLI ↔ UI)

- **Popover único** aberto por **um botão só-ícone** na Topbar (relógio + badge
  com o total de jobs ativos). Sem drawer separado e sem texto no botão —
  padrão: **popover > drawer** para overlays transitórios.
- Grupos dentro do popover:
  1. **"Fila"** — visível apenas quando existem jobs em execução/aguardando
     (linhas com cancelar).
  2. **"Histórico"** — jobs terminais, **paginados no server**:
     `GET /api/jobs?limit=10&offset=N&terminal=1` → `{jobs, total}`; botão
     "Ver mais" carrega a próxima página e some em `offset >= total`.
- Sem params, `GET /api/jobs` segue devolvendo a lista completa (compat).
- Polling global continua a cada 2,5s (badges, tool rail, assets) — a
  paginação é só para o histórico do popover.
- Clique em um item carrega o resultado no viewport e fecha o popover; geração
  nunca bloqueia a navegação.
- **CLI participando da mesma fila** (mesma máquina, via AppImage): toda
  geração da CLI com `-o` é registrada em `<data>/jobs/` e aparece em tempo
  real no Histórico/Assets da UI. O server é o executor quando vivo
  (heartbeat `server.json` + adoção de metas `queued` de CLI pelo worker);
  sem UI, a CLI executa localmente sob o lock `queue.lock` — nunca há duas
  gerações simultâneas no mesmo data dir. Detalhes: `aigametools help` →
  "Registro e histórico".

## Painel de Assets

- Colapso/expansão **somente pelo header** (`IconAssets`, estado persistido).
  Com o painel recolhido não há faixa lateral de reabertura; o toggle no header
  expande novamente. O mesmo vale para o painel de criação (toggle hambúrguer).
- Apenas a **grade de assets** (sem abas). Os detalhes ficam no popover
  aberto pelo ícone de info na barra inferior do viewport, para todo job
  terminal (inclusive erro/cancelado/sem artefatos).
- **Paginação no servidor**: `GET /api/assets?limit=10&offset=N&filter=...&favorites=0|1`
  devolve `{jobs, total}` já filtrado/paginado (um card por job, incluindo os
  artifacts internos ocultos e a regra de fallback de mídia/arquivos). A grade
  carrega os primeiros 10 e usa `IntersectionObserver` para buscar +10 ao rolar;
  mudar filtro/Favoritos reinicia a paginação.
- Grade de thumbnails com filtros por tipo; card selecionado destacado e
  refletido no viewport. Cada card representa um job; o nome principal usa
  `artifact.title` do asset em destaque quando a nomeação local estiver ativa,
  com fallback para `job.title` (comportamento anterior), mantendo o filename
  real (`artifact.name`) como subtítulo/detalhe.
- **Nomes de IA local**: `job.title` (nome do job) aparece em fila/histórico/
  detalhes e `artifact.title` (nome do asset) em players, seletores de modelo/
  imagens e detalhes do asset. `artifact.name` continua sendo o filename real
  (`<asset_slug>.<ext>` para assets de mídia nomeados; arquivos internos como
  thumbnails, `lods.json` e `*.report.json` não recebem nome gerado).
- Assets são somente mídia (`image`/`audio`/`model`). O contador do card, a
  grade de Assets e o preview/galeria do canvas consideram apenas esses
  artifacts; arquivos `type: "file"` e JSONs/metadados não contam nem aparecem
  no preview. Jobs sem assets de mídia mostram placeholder e abrem o estado
  "Sem artefatos" (nunca tela em branco).
- **Arquivos internos** (JSONs/metadados, `.report.json`, `lods.json`,
  thumbnails/previews, intermediários de pipeline e imagens de referência
  pré-processadas, marcados com `"internal": true` em `tools.json` ou detectados
  automaticamente como `.json`) não aparecem em nenhum filtro/card da grade de
  Assets e não contam no chip de quantidade do card; ficam acessíveis para
  download na seção "Arquivos internos" do popover de detalhes do job.
- Popover de detalhes: status, arquivo/path, ferramenta, datas, duração,
  formato, tamanho, todas as entradas usadas (prompt, arquivos-base com path
  selecionável e preview via `/api/jobs/<id>/inputs/<campo>`, jobs
  referenciados com preview), outros parâmetros, avançado/comando, e ações
  (baixar, restaurar no formulário, cancelar, "Enviar para…").

## Checklist para nova ferramenta ou capacidade

Ex.: nova ferramenta de vídeo, ou uma capacidade client-side como Animação:

1. **`src/ui/tools.json`**: cadastrar a tool (id, command, fields com
   `group`, `required`, `accept`, `ui.icon`, `ui.tagline`). Não versionar
   pesos; campos de entrada com os `accept` corretos.
2. **`tools/<Tool>Tool.tsx`**: componente só com o **conteúdo de configuração**
   (sem GenerateBar, sem resultado) + registro em `tools/index.ts`
   (`TOOL_COMPONENTS`).
3. **Tipos/ToolRail**: inclua o tool em `types` (grupo Áudio/Imagem/3D) e em
   `categories` (metadados de cor); defina um `ui.icon` exclusivo em
   `ToolRail.tsx` (`ICONS`). Preencha `ui.tagline` (até 2 linhas),
   `ui.source` e `label` curto no `tools.json`.
4. **Viewport/Canvas**: o viewer é escolhido pelo tipo do artifact
   (`image`/`audio`/`model`/`file`), não por ID de tool; use
   `CanvasWorkbench`/`ArtifactGallery` e só adicione extras via metadados ou
   `getCompareCandidate`. Defina `Artifact.role` para novas saídas. Valide o
   clique em cada card (dock, Assets/Histórico) e a comparação A/B quando houver
   entrada compatível.
5. **Loading**: escolha o `LoadingPresetId` em `LoadingStage.tsx` (ou fallback
   `file`) e defina os inputs reais que alimentam o skeleton. Valide `queued`,
   `running`, reduced motion, fallback sem input e transição para o resultado.
6. **Cadeias**: se a saída puder alimentar outra ferramenta, adicionar no
   `useArtifactActions` (linha da tabela acima); se aceitar entradas, incluir
   `CanvasSourceButton` no form e garantir que o `accept` do campo
   funcione com drag & drop.
7. **Mock**: atualizar `src/ui/mock_tool.py` para gerar artifact de teste do
   novo tipo (mantém o dev viável sem runtimes).
8. **Validar**: `tsc --noEmit`, geração real no dev container, cadeia
   ida-e-volta pela UI (ver `README.md` → Desenvolvimento da UI).

## Ferramentas client-side (ex.: Animação)

Ferramentas que rodam no navegador usam `ui.client: true` em `tools.json`:

- **Não** geram job de CLI (`server.py` rejeita `POST /api/jobs` para elas).
- O arquivo final é enviado por `POST /api/artifacts?tool=<id>` (header
  `X-Filename`, corpo binário, `X-Meta` opcional em JSON) e entra no
  histórico/assets como job `done` (`JobManager.import_artifact`).
- No `ConfigPanel`, o rodapé fixo usa o componente de ação da ferramenta
  (`AnimationActionBar`) em vez do `GenerateBar`.
- O estado de edição vive no motor client-side (`src/ui/web/src/animation/`),
  compartilhado entre painel e viewport via `useSyncExternalStore`.
- Ativar uma tool `ui.client` limpa `selectedJobId`/`selectedAssetKey` para o
  workspace aparecer; clicar em um asset com ela ativa mostra o asset no
  viewport e oferece "Voltar para …" (além de clicar novamente no rail).
- Presets auxiliares (ex.: mapeamento de ossos) podem ser persistidos no
  workspace em `.aigametools/presets/<tipo>` via endpoints dedicados
  (`/api/presets/bonemap`).
- **Preferências do viewport 3D** (`auto_rotate`, `skeleton`, `grid`,
  `lighting`, `shading`, `projection` e `wireframe` legado) ficam no user state
  (`ui-state.json`, seção `viewer`) e valem para todos os previews. Os botões só
  aparecem quando a capacidade existe (ossos só quando o GLB tem esqueleto;
  shape com bones anexados também mostra).
- Passos 2–5 e 7 do checklist continuam valendo; o passo 6 (mock) não se
  aplica (não há runtime/processo).

### Aba Animação: duas fontes

- **Modelo rigado** fica sempre visível, **acima das abas** (fora delas).
- **Abas `Upload` e `Catálogo`**: `Upload` carrega um arquivo animado para uso
  imediato (não persiste no catálogo); `Catálogo` aplica clipes prontos ao modelo
  já carregado (se faltar, mostra aviso passivo).
- Catálogo estático servido de `public/animation-catalog/` (GLBs CC0,
  `catalog.json`, thumbnails SVG). Os cards são agrupados em **accordions por
  rig** (`Collapsible`, abertos por padrão) e exibidos em **grade**
  (`.asset-card`/`.asset-thumb`). Busca por nome/tag/rig + chips de loop/root
  motion (`src/animation/catalog.ts`); sem filtro de tags/rig por enquanto.
- Sem scroll interno: o `.config-scroll` rola os grupos e cards.
- Estado da fonte no motor: `sourceKind: "upload" | "catalog"`, `sourceRig`,
  `catalogKey`. O efeito de limpeza só zera a fonte de **upload**; trocar para o
  catálogo não apaga a seleção de forma inesperada.
- **Mapeamento/alvo**: o rig do SkinTokens sai com ossos genéricos (`bone_N`).
  Quando o auto-map por nome falha, o motor aplica automaticamente o
  **auto-map por posição/hierarquia** (`mapBonesByPosition`) e marca
  `mappingSource: "position"`; o botão **Posição** refaz e o **Nomes** tenta por
  nomes. O painel mostra a contagem e o botão de olho destaca o osso-alvo no
  viewport (`highlightTargetBone`).
- **Compatibilidade**: o alvo é classificado (`humanoid`/`quadruped`/`bird`/
  `other`). O catálogo recomenda os grupos compatíveis e mostra um **aviso**
  quando nenhum grupo serve (`src/animation/kinds.ts`). Se não houver tracks,
  o rodapé desabilita o export com dica.
- `server.py` serve `.glb`/`.gltf`/`.bin` estáticos com MIME próprio; o
  catálogo é gerado por `build/vendor-mesh2motion-animations.py` (commit pinado).

## Prontidão de ferramentas e modal de configurações

- O status de dependências vive no `WorkspaceProvider` (polling adaptativo de
  `/api/dependencies`: ~1 s com download ativo, ~3 s ocioso, 10 s com a aba
  oculta), compartilhado por `ToolRail`, ações de cadeia e `SettingsModal`. Um
  pacote está pronto quando `status` é `installed` ou `embedded`; cada `ui_tools`
  do pacote herda esse estado.
- O `ToolRail` lista diretamente as ferramentas prontas (`isToolReady`) do
  `activeType`; o switch do topo desabilita tipos sem nenhuma ferramenta
  pronta. Se a ferramenta ativa ficar indisponível, seleciona a primeira pronta
  do tipo (ou global); se nenhuma estiver pronta, `toolId` fica nulo e o
  `ConfigPanel` mostra orientação para abrir Configurações → Ferramentas.
- `useArtifactActions` também filtra ações de cadeia (`Enviar para…`,
  `Imagem para Shape 3D`, `Texturizar`, etc.) cujo `targetToolId` não está pronto.
- `localai` (prompts e nomeação) não possui `ui_tools` e não bloqueia nenhuma
  ferramenta nem o botão de extensão.
- `settingsOpen`/`settingsTab` ficam no `WorkspaceProvider`: a engrenagem da
  Topbar abre em **Geral**; o botão **Extensões** do trilho abre em
  **Ferramentas**. `SettingsModal` é renderizado pelo `StudioLayout` e usa o
  mesmo estado de dependências do workspace.

## Configurações (modal) e dependências externas

A engrenagem da Topbar abre `SettingsModal` (modal, nunca popover):

- Overlay com `role="dialog"`, `aria-modal`, foco no fechar, `Esc` e clique no
  backdrop; body com scroll, header/tabs fixos.
- Abas **Geral** e **Ferramentas**.
- **Geral** lê `/api/health` e `/api/ui-state`: modo, versão, endpoint,
  workspace, uploads, saídas, data dir, runtimes dir, disco, GPU (vendor/arquitetura),
  arquitetura e o toggle `naming.auto` (nomear jobs/assets automaticamente com
  o modelo local Bonsai 2 2B; padrão ligado).
- **Ferramentas** lê `/api/dependencies` e mostra um card por pacote do
  `src/cli/dependencies.json`: modelo/licença/origem, partes `runtime` e
  `models`, tamanho, status, progresso e log.
- Gerenciador de downloads no topo da aba: operação ativa com barra de
  progresso, bytes, velocidade, ETA, etapa e botões **Pausar/Retomar/Cancelar**;
  fila de operações com posição e remoção.
- Ações por card: baixar runtime/modelos/tudo, reinstalar, remover (confirmação,
  com limpeza de cache) e cancelar. Downloads são enfileirados e executados um
  por vez; o card mostra “Na fila”, “Baixando” ou “Pausado”.
- Token externo (TRELLIS.2/DINOv3) é pedido **no card** ao iniciar o download,
  em campo `password`; não é persistido. Espelho público é opcional.
- As ações só somem quando o pacote está realmente embutido (`embedded`), como
  no AppImage offline antigo; a casca do AppImage e o container são
  `installable`.
- Status é polling leve (`/api/dependencies`, com `since` para logs) e o backend
  serializa instalações numa fila persistente (`setup/state.json`); jobs não
  instalam runtimes silenciosamente (`AIGAMETOOLS_FETCH_ON_JOB=0`).
- Receitas novas: adicionar entrada no manifesto, script em
  `src/cli/recipes/`, assets pequenos no manifesto e testar status/instalação
  sem commitar pesos.
- O pacote **`localai`** (IA local) segue o mesmo card genérico, com
  `ui_tools: []`: em container permite baixar/remover runtime (`llama.cpp` CPU)
  e pesos (`Ternary-Bonsai-2-2B-Q2_0.gguf`); no AppImage aparece como “Incluído”.
  Sem o pacote ou com `naming.auto=false`, o server/CLI mantém os nomes atuais
  (título do prompt e arquivos `<tool>-<jobid>.<ext>`) sem tentar baixar nada.

## Editor padrão de prompts e IA local

- Todos os campos `textarea` dos formulários usam `PromptTextarea`
  (`src/ui/web/src/components/PromptTextarea.tsx`), que concentra auto-resize,
  contador de caracteres, estado de restauração e os dois botões de IA no canto
  inferior direito: **T** (traduzir para inglês, tooltip “Traduzir para inglês”)
  e **Melhorar** (ícone de varinha, traduz antes de melhorar).
- Os botões ficam desabilitados com texto vazio, durante a requisição, ao
  restaurar um job e quando `localaiReady` é falso; nesse último caso o tooltip
  orienta instalar o pacote em Configurações → Ferramentas. Enquanto a ação roda,
  o textarea é bloqueado e a resposta de requisições antigas é descartada.
- `POST /api/prompts/translate` traduz via `llama-completion` do pacote
  `localai`; `POST /api/prompts/improve` sempre traduz primeiro e depois:
  - em `audio.music` (`prompt`/`lyrics`), prefere o comando nativo
    `acestepmusic format-input` (format_sample do LM da ferramenta, sem carregar
    DiT nem gerar áudio) quando o runtime o expõe;
  - nas demais ferramentas/campos, usa o modelo local com `PROMPT_GUIDES`
    específicos (FLUX.2 Klein 4B, MOSS SoundEffect v2, Piper TTS, ACE-Step).
- O campo `negative` é refinado como termos negativos, não como descrição
  positiva; o contexto inclui `tool_id` e `field`, e o backend valida que o
  campo existe e é `textarea`. Falhas retornam erro em toast; o resultado
  substitui o conteúdo do campo diretamente.
- Para o provider nativo, o wrapper `acestepmusic` expõe
  `format-input --prompt/--lyrics [--json]`; o `cli_format.py` carrega somente o
  `LLMHandler`/`format_sample`. Runtimes antigos sem o comando continuam usando
  o fallback local automaticamente.

## Ambientes de execução

- **Dev**: `./build-container.sh --dev` — backend real em :7861 (runtimes e
  pesos baixados pela UI no volume `/data/state`, GPU RDNA3), frontend Vite com
  HMR em :7860. Sem mock (`AIGAMETOOLS_UI_MOCK=0`).
- **Compilado/AppImage**: `dist` gerado com `npm run build` (dentro do
  container dev ele grava no host) — servido por `server.py`. O AppImage é uma
  casca: usa o Python do host quando compatível ou baixa um portátil, e as
  dependências vão para `~/.local/share/aigametools`.
