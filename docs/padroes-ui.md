# Padrões de UI e integração — AIGameTools

Referência para implementações futuras (novas ferramentas, novas capacidades
como animação, etc.). Toda evolução da interface deve seguir estes padrões.

## Arquitetura do estúdio (4 regiões)

`src/ui/web/src/components/StudioLayout.tsx`:

1. **Topbar** — logo, workspace, Fila (popover), Histórico (drawer), Configurações
2. **ToolRail** — barra vertical estreita; **sem grupos de categoria**, apenas as
   ferramentas (nomes curtos em `SHORT_NAMES`), destaque no ativo
3. **ConfigPanel** (~320px, recolhível) — configuração da ferramenta ativa com
   scroll próprio (`.config-scroll`), botão **Gerar fixo no rodapé**
4. **Viewport** (flex-1) + **AssetsPanel** (~300px, recolhível)

Estado global em `state/store.tsx` (`WorkspaceProvider`): formulário por
ferramenta (`values`/`files`/`advanced` persistem ao trocar de ferramenta),
jobs (polling 2,5s), seleção de viewport (`selectedJobId`), colapso dos
painéis (persistido em localStorage). Cada job tem `label` (nome da tool) e
`title` (nome amigável derivado do prompt/entrada, com fallback para o label).

## Formulários (ConfigPanel)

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
| GLB rigado (CLI/Assets) | (histórico) | `animation.retarget` (oculto, server-side) |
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

## Ferramentas ocultas do rodapé de artifacts

Ferramentas de pós-processamento podem existir só como **ações de artifact**,
sem item no ToolRail: cadastre a tool em `tools.json` (fora de `categories`) com
`ui.hidden: true`, uma tela em `tools/<Tool>Tool.tsx` e a cadeia em
`useArtifactActions`. O clique navega para a tela de configuração, como
"Animar este modelo". O `ToolRail` ignora `ui.hidden`.

Ferramentas server-side ocultas também podem existir só para o histórico da CLI
(ex.: `animation.retarget`, que roda o retarget no Blender e publica o GLB). A
aba **Animação** client-side continua separada; o tool oculto não aparece no rail
e o viewport mostra o GLB como modelo 3D.

## Viewport

- Fundo escuro full-bleed (`--viewport`), sem cards — é a área principal.
- **Seleção manda no viewport**: se há job selecionado (Assets, Histórico ou
  fila), o viewport renderiza esse job **antes** de qualquer workspace
  client-side. `AnimationWorkspace` só aparece com `animation.create` ativo e
  sem job selecionado; ao ativar uma tool `ui.client` no rail, a seleção é
  limpa (e há botão "Voltar para …" quando um asset é exibido com a tool
  client-side ativa).
- `pickArtifact(job, assetKey)` em `tools/shared.ts` é a única regra de
  seleção (asset selecionado → primário → primeiro) usada por Viewport,
  Detalhes, CanvasSourceButton e FloatingActions.
- **Roteamento por tipo de artifact**, não por ID de ferramenta: imagem
  (galeria/lightbox/compare), áudio (waveform), modelo (viewer 3D com
  animação embutida) e arquivo (card com download). Assim toda tool nova que
  produza `image`/`audio`/`model`/`file` já tem preview correto; não adicione
  branches por `toolId` para isso.
- Fallbacks de estado: `error` (JobStatusPanel com log), `canceled`/
  `interrupted`, `done` sem artefatos e carregamento do job — nunca viewport
  vazio.
- Viewer 3D: orbit/zoom, grid, auto-rotate, wireframe, esqueleto e reprodução
  de `gltf.animations` (autoplay, play/pause, seletor quando há mais de um
  clipe). GLBs sem animação continuam estáticos. Fallback gracioso quando
  WebGL indisponível (nunca derrubar o app).
- Em jobs com mídias mistas, o artifact selecionado é o principal; modelos
  irmãos aparecem em um seletor (`.model-switch`) e imagens irmãs em tira
  clicável.
- Alturas: canvas sempre com **cap** (`max-height: calc(100vh - 300px)`) e
  `.viewport-body` com `padding-bottom: 88px` — a barra flutuante nunca
  sobrepõe o conteúdo.
- **Barra flutuante de ações**: no máximo **2 ações** visíveis; as demais ficam
  no botão **Mais** (ícone, dropdown acima da barra). Em viewports estreitos os
  botões viram somente ícone e o nome do arquivo some, para a barra nunca sair
  da tela (container query em `.viewport`).
- Empty state contextual por ferramenta, citando as cadeias possíveis.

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

- Colapso/expansão **também pelo header** (`IconPanelRight`, estado
  persistido); a faixa lateral `.assets-reopen` continua como reabrir.
- Apenas a **grade de assets** (sem abas). Os detalhes ficam no popover
  aberto pelo ícone de info na barra inferior do viewport, para todo job
  terminal (inclusive erro/cancelado/sem artefatos).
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
- Filtro **Todos**: só artifacts de mídia (`image`/`audio`/`model`); se o job
  não tiver mídia, mostra os arquivos. Jobs sem artifacts mostram placeholder e
  abrem o estado "Sem artefatos" (nunca tela em branco).
- **Arquivos internos** (`.report.json`, `lods.json` etc., marcados com
  `"internal": true` em `tools.json`) não aparecem em nenhum filtro/card da
  grade de Assets e não contam no chip de quantidade do card; ficam acessíveis
  para download na seção "Arquivos internos" do popover de detalhes do job.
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
3. **ToolRail**: ícone + nome curto (`ICONS`, `SHORT_NAMES`) — sem grupo.
4. **Viewport** (`ArtifactViewport`): o viewer é escolhido pelo tipo do
   artifact (`image`/`audio`/`model`/`file`), não pelo ID da tool. Adicione
   apenas extras específicos da tool (ex.: compare do `image.edit`). Valide o
   clique em **cada card** de Assets/Histórico, inclusive com uma tool
   client-side ativa.
5. **Cadeias**: se a saída puder alimentar outra ferramenta, adicionar no
   `useArtifactActions` (linha da tabela acima); se aceitar entradas, incluir
   `CanvasSourceButton` no form e garantir que o `accept` do campo
   funcione com drag & drop.
6. **Mock**: atualizar `src/ui/mock_tool.py` para gerar artifact de teste do
   novo tipo (mantém o dev viável sem runtimes).
7. **Validar**: `tsc --noEmit`, geração real no dev container, cadeia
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
- **Preferências do viewport 3D** (`auto_rotate`, `wireframe`, `skeleton`) ficam
  no user state (`ui-state.json`, seção `viewer`) e valem para todos os previews.
  Os botões só aparecem quando a capacidade existe: rotação/malha com modelo
  carregado e ossos só quando o GLB tem esqueleto (shape com bones anexados
  também mostra).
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

## Configurações (modal) e dependências externas

A engrenagem da Topbar abre `SettingsModal` (modal, nunca popover):

- Overlay com `role="dialog"`, `aria-modal`, foco no fechar, `Esc` e clique no
  backdrop; body com scroll, header/tabs fixos.
- Abas **Geral** e **Ferramentas**.
- **Geral** lê `/api/health` e `/api/ui-state`: modo, versão, endpoint,
  workspace, uploads, saídas, data dir, runtimes dir, disco, GPU/ROCm,
  arquitetura e o toggle `naming.auto` (nomear jobs/assets automaticamente com
  o modelo local Bonsai 2 2B; padrão ligado).
- **Ferramentas** lê `/api/dependencies` e mostra um card por pacote do
  `src/cli/dependencies.json`: modelo/licença/origem, partes `runtime` e
  `models`, tamanho, status, progresso e log.
- Ações por card: baixar runtime/modelos/tudo, reinstalar, remover (confirmação)
  e cancelar. Enquanto uma operação está ativa, as demais ficam desabilitadas.
- Token externo (TRELLIS.2/DINOv3) é pedido **no card** ao iniciar o download,
  em campo `password`; não é persistido. Espelho público é opcional.
- No AppImage as ações somem e o status é “Incluído”.
- Status é polling leve (`/api/dependencies`, ~2 s) e o backend serializa
  instalações com lock próprio; jobs não instalam runtimes silenciosamente
  (`AIGAMETOOLS_FETCH_ON_JOB=0` no container slim).
- Receitas novas: adicionar entrada no manifesto, script em
  `src/cli/recipes/`, assets pequenos no manifesto e testar status/instalação
  sem commitar pesos.
- O pacote **`localai`** (Nomeador local) segue o mesmo card genérico, com
  `ui_tools: []`: em container permite baixar/remover runtime (`llama.cpp` CPU)
  e pesos (`Ternary-Bonsai-2-2B-Q2_0.gguf`); no AppImage aparece como “Incluído”.
  Sem o pacote ou com `naming.auto=false`, o server/CLI mantém os nomes atuais
  (título do prompt e arquivos `<tool>-<jobid>.<ext>`) sem tentar baixar nada.

## Ambientes de execução

- **Dev**: `./build-container.sh --dev` — backend real em :7860 (runtimes e
  pesos montados do staging do AppImage, GPU RDNA3), frontend com HMR em
  :5173. Sem mock (`AIGAMETOOLS_UI_MOCK=0`).
- **Compilado/AppImage**: `dist` gerado com `npm run build` (dentro do
  container dev ele grava no host) — servido por `server.py`.
