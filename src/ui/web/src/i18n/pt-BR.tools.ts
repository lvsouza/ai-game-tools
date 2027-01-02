/**
 * Brazilian Portuguese catalog for the tools, hooks and animation catalog.
 * Keys are the canonical English strings used in the code; missing entries
 * fall back to English.
 */
export const PT_BR_TOOLS: Record<string, string> = {
  // tools/shared.ts
  "In queue · #{position}": "Na fila · #{position}",
  "In queue": "Na fila",
  "Running": "Executando",
  "Completed": "Concluído",
  "Error": "Erro",
  "Canceled": "Cancelado",
  "Interrupted": "Interrompido",

  // hooks/useJobDetail.ts
  "Generation completed.": "Geração concluída.",
  "Generation failed.": "A geração falhou.",
  "Job canceled.": "Job cancelado.",

  // hooks/useRemoveBackground.ts
  "timed out removing the background": "tempo esgotado removendo o fundo",
  "failed to remove the background": "falha ao remover o fundo",
  "the background job did not generate an image": "o job de fundo não gerou uma imagem",

  // hooks/useSubmitJob.ts
  "Fill in the required fields: {fields}": "Preencha os campos obrigatórios: {fields}",
  "Job submitted to the queue.": "Job enviado para a fila.",
  "Job submitted to the queue (seed {seed}).": "Job enviado para a fila (seed {seed}).",

  // tools/AnimationRetargetTool.tsx
  "Rigged model": "Modelo rigado",
  "Source animation": "Animação de origem",
  "Use a file with clips or provide catalog IDs (e.g. horse/walk, human/idle). For scripts, use aigametools.animation.retarget(...).":
    "Use um arquivo com clipes ou informe IDs do catálogo (ex.: horse/walk, human/idle). Em scripts, use aigametools.animation.retarget(...).",

  // tools/AnimationTool.tsx
  "Catalog": "Catálogo",
  "Animation source": "Fonte da animação",
  "Animation (GLB/GLTF/FBX)": "Animação (GLB/GLTF/FBX)",
  "Send a file with clips (including rigs/animated files made in Mixamo) to apply to the model above. The animation is used on the fly and is not added to the catalog.":
    "Envie um arquivo com clipes (inclusive rigs/arquivos animados feitos no Mixamo) para aplicar ao modelo acima. A animação é usada na hora e não é adicionada ao catálogo.",
  "Source: catalog · {name}": "Fonte: catálogo · {name}",
  "Mapping: {bones} bones · {clips} clip with tracks.":
    "Mapeamento: {bones} ossos · {clips} clipe com tracks.",
  "Mapping: {bones} bones · {clips} clips with tracks.":
    "Mapeamento: {bones} ossos · {clips} clipes com tracks.",
  "Auto-mapping by position applied — review in the panel.":
    "Auto-mapeamento por posição aplicado — revise no painel.",
  "Auto-mapping completed by position — review in the panel.":
    "Auto-mapeamento completado por posição — revise no painel.",
  "No track generated: use Names/Position or map manually.":
    "Nenhum track gerado: use Nomes/Posição ou mapeie manualmente.",
  "Animated bone \"{source}\" is not mapped.":
    "Osso animado \"{source}\" não está mapeado.",
  "Animations (1 selected)": "Animações (1 selecionada)",
  "Animations ({count} selected)": "Animações ({count} selecionadas)",
  "Include in preview and export": "Incluir no preview e na exportação",
  "Preview this clip": "Pré-visualizar este clipe",
  "source": "origem",

  // tools/BackgroundTool.tsx
  "Image": "Imagem",
  "Removes the background from any image (JPG, PNG or WebP) with BiRefNet and generates an RGBA PNG. FP32 uses more VRAM but improves difficult edges.":
    "Remove o fundo de qualquer imagem (JPG, PNG ou WebP) com BiRefNet e gera um PNG RGBA. FP32 usa mais VRAM, mas melhora bordas difíceis.",
  "FP16 (fast, ~2.5 GB VRAM)": "FP16 (rápido, ~2,5 GB VRAM)",
  "FP32 (more accurate, ~5 GB VRAM)": "FP32 (mais preciso, ~5 GB VRAM)",

  // tools/Model3D*.tsx — work profiles
  "Automatic (recommended)": "Automático (recomendado)",
  "Current quality (no loss)": "Qualidade atual (sem perda)",
  "Economy (low VRAM/RAM)": "Econômico (pouca VRAM/RAM)",
  "Emergency (last resort)": "Emergencial (último recurso)",

  // tools/ImageCreateTool.tsx
  "Generation format": "Formato da geração",
  "Aspect ratio": "Proporção",
  "Art direction": "Direção artística",
  "Negative prompt (what to avoid)": "Negative prompt (o que evitar)",

  // tools/ImageEditTool.tsx
  "Original image": "Imagem original",
  "Edit": "Edição",

  // tools/ManualRigTool.tsx
  "Model": "Modelo",
  "Joints": "Juntas",
  "Weights": "Pesos",
  "Test": "Testar",
  "Drag": "Arrastar",
  "Drag on the mesh": "Arrastar na malha",
  "Move model": "Mover modelo",
  "Undo (Ctrl+Z)": "Desfazer (Ctrl+Z)",
  "Redo (Ctrl+Shift+Z)": "Refazer (Ctrl+Shift+Z)",
  "Add": "Adicionar",
  "Subtract": "Subtrair",
  "Smooth": "Suavizar",
  "Manual rig steps": "Etapas do rig manual",
  "Loading…": "Carregando…",
  "Model to rig (.glb/.gltf/.fbx)": "Modelo para rigar (.glb/.gltf/.fbx)",
  "Send a mesh without a rig. The chosen skeleton will be fitted inside it with manual positioning and weight binding.":
    "Envie uma malha sem rig. O esqueleto escolhido será ajustado dentro dela com posicionamento manual e binding de pesos.",
  "Model loaded": "Modelo carregado",
  "Move model in viewport": "Mover modelo no viewport",
  "Hand variant": "Variante de mão",
  "Skeleton scale": "Escala do esqueleto",
  "Scale": "Escala",
  "Preset: {preset} · tracking bone: {bone}":
    "Preset: {preset} · osso de rastreamento: {bone}",
  "Fit to model": "Ajustar ao modelo",
  "Reset": "Resetar",
  "Load the model and choose a preset before positioning the joints.":
    "Carregue o modelo e escolha um preset antes de posicionar as juntas.",
  "Edit mode": "Modo de edição",
  "Joint edit mode": "Modo de edição das juntas",
  "Mirror sides": "Espelhar lados",
  "Copies movement/rotation to the opposite bone.":
    "Copia movimento/rotação para o osso oposto.",
  "Move child independently": "Mover filho independente",
  "Children stay still when moving the parent.": "Filhos ficam parados ao mover o pai.",
  "Align": "Alinhar",
  "Bones ({count})": "Ossos ({count})",
  "Filter": "Filtrar",
  "Bone name…": "Nome do osso…",
  "Calculating… {percent}%": "Calculando… {percent}%",
  "Calculate weights and bind": "Calcular pesos e vincular",
  "Generate the automatic weights before painting manually. You can enable head correction for characters with a large head.":
    "Gere os pesos automáticos antes de pintar manualmente. Você pode ativar a correção de cabeça para personagens com cabeça grande.",
  "Head weight correction": "Correção de peso da cabeça",
  "Available for the Human preset.": "Disponível para preset Humano.",
  "Head cut plane height": "Altura do plano de corte da cabeça",
  "Calculate weights (Bind)": "Calcular pesos (Bind)",
  "The skeleton changed after binding. Recalculate the weights to update.":
    "O esqueleto foi alterado depois do bind. Recalcule os pesos para atualizar.",
  "Recalculate weights": "Recalcular pesos",
  "Weight colors: {value}": "Cores de peso: {value}",
  "Stop painting": "Parar de pintar",
  "Start painting": "Iniciar pintura",
  "Bone": "Osso",
  "select…": "selecione…",
  "Paint mode": "Modo de pintura",
  "Brush radius": "Raio do brush",
  "Strength": "Força",
  "Mirror painting": "Espelhar pintura",
  "Paints the opposite side with the mirrored bone.":
    "Pinta o lado oposto com o osso espelhado.",
  "Clear painting": "Limpar pintura",
  "{count} vertex(es) with manual painting. Smooth mode does not depend on the selected bone.":
    "{count} vértice(s) com pintura manual. Modo suavizar não depende do osso selecionado.",
  "Bind/skin before testing animations.": "Faça o bind/skinning antes de testar animações.",
  "Preset clips ({count})": "Clipes do preset ({count})",
  "Include in exported GLB": "Incluir no GLB exportado",
  "Preview clip": "Pré-visualizar clipe",
  "No clip found for this preset.": "Nenhum clipe encontrado para este preset.",
  "Stop preview": "Parar preview",
  "Select the clips that should go into the exported GLB and use the action button at the bottom to export.":
    "Selecione os clipes que devem entrar no GLB exportado e use o botão de ação no rodapé para exportar.",
  "Export layout JSON": "Exportar layout JSON",
  "Import layout JSON": "Importar layout JSON",
  "The layout stores preset, joints, skin options, painted weights and clips for reuse in the browser workspace.":
    "O layout guarda preset, juntas, opções de skin, pesos pintados e clipes para reutilizar no workspace do navegador.",
  "Weights calculated and model bound.": "Pesos calculados e modelo vinculado.",
  "Layout exported as rig-layout.json.": "Layout exportado como rig-layout.json.",
  "Layout imported.": "Layout importado.",
  "Failed to import layout: {error}": "Falha ao importar layout: {error}",
  "Manual painting cleared; automatic weights recalculated.":
    "Pintura manual limpa; pesos automáticos recalculados.",

  // tools/MeshCleanupTool.tsx
  "Input mesh": "Malha de entrada",
  "Preserves UV, materials, rig and animation. Legitimate open meshes stay open; the report shows the status.":
    "Preserva UV, materiais, rig e animação. Malhas abertas legítimas continuam abertas; o relatório informa o status.",
  "Cleanup": "Limpeza",

  // tools/RetopoTool.tsx
  "Retopology": "Retopologia",
  "Rebuilds the topology as quads with QuadriFlow. Drops rig, UV and animation; unwraps new UVs at the end.":
    "Reconstrói a topologia em quads com QuadriFlow. Descarta rig, UV e animação; desdobra novas UVs no final.",

  // tools/InspectTool.tsx
  "Read-only report: faces, vertices, watertight, boundary/non-manifold edges, components, rig and animations.":
    "Relatório somente leitura: faces, vértices, watertight, arestas de borda/não-manifold, componentes, rig e animações.",

  // tools/MeshLodTool.tsx
  "Generates LOD0 (clean mesh) + reduced levels, `lods.json` and normal maps baked from LOD0. LOD0 is the primary artifact; the rest go alongside.":
    "Gera LOD0 (malha limpa) + níveis reduzidos, `lods.json` e normal maps assados do LOD0. O LOD0 é o artefato principal; os demais ficam ao lado.",
  "Custom: fill in the ratios or target faces.": "Custom: preencha os ratios ou as faces alvo.",
  "Preset {preset}: default ratios are used when the fields are empty.":
    "Preset {preset}: ratios padrão são usados quando os campos estão vazios.",

  // tools/Model3DShapeTool.tsx
  "Input image": "Imagem de entrada",
  "Generates only the mesh and preserves state.pt to texture later in the Texture 3D tab.":
    "Gera só a malha e preserva state.pt para texturizar depois na aba Textura 3D.",
  "Generates the shape then the texture using the saved state. The steps are preserved.":
    "Gera o shape e depois a textura usando o state salvo. As etapas ficam preservadas.",
  "Runs the integrated pipeline in one pass. Does not preserve shape/state for retexturing.":
    "Executa a pipeline integrada em uma passada. Não preserva shape/state para retexturizar.",
  "Integrated texture": "Textura integrada",
  "Texture": "Textura",

  // tools/Model3DTool.tsx
  "Quick mode: generates the textured GLB in one pass without saving shape/state. To choose a shape without texture or retexture later, use Shape 3D.":
    "Modo rápido: gera o GLB texturizado em uma passada, sem salvar shape/state. Para escolher shape sem textura ou retexturar depois, use Shape 3D.",
  "3D generation": "Geração 3D",

  // tools/MusicTool.tsx
  "Music reference": "Referência musical",
  "Reference audio": "Áudio de referência",
  "The composition follows the style/rhythm of the reference audio (sent from Speak or Sound Effect, or chosen here).":
    "A composição segue o estilo/ritmo do áudio de referência (enviado de Falar ou Sound Effect, ou escolhido aqui).",
  "Composition": "Composição",

  // tools/RigTool.tsx
  "Accepted formats: .glb, .gltf, .obj, .fbx. Generate the texture before rigging to preserve it; the rig transfers texture/scale from the input GLB.":
    "Formatos aceitos: .glb, .gltf, .obj, .fbx. Gere a textura antes de rigar para preservá-la; o rig transfere textura/escala do GLB de entrada.",
  "Preparation": "Preparação",

  // tools/SoundEffectTool.tsx
  "Describe the sound effect": "Descreva o efeito sonoro",
  'Prompts in English or Chinese describe the desired effect best. E.g. "heavy rain on a tent, distant thunder".':
    'Prompts em inglês ou chinês descrevem melhor o efeito desejado. Ex.: "heavy rain on a tent, distant thunder".',
  "Effect": "Efeito",

  // tools/SpeakTool.tsx
  "Voice": "Voz",

  // tools/Model3DTextureTool.tsx
  "Texture source": "Origem da textura",
  "Project shape": "Shape do projeto",
  "External mesh": "Malha externa",
  "Source shape": "Shape de origem",
  "Reuses the mesh and state.pt from the shape to generate new texture variations without redoing the geometry.":
    "Reutiliza o mesh e o state.pt do shape para gerar novas variações de textura sem refazer a geometria.",
  "Mesh to texture": "Malha para texturizar",
  "Accepts .glb/.gltf/.obj. To keep the rig, texture before rigging.":
    "Aceita .glb/.gltf/.obj. Para manter o rig, texturize antes de rigar.",
  "Project reference (optional)": "Referência do projeto (opcional)",
  "Reference image (optional)": "Imagem de referência (opcional)",
  "A reference is required: use the selected job's background or upload an image.":
    "É necessária uma referência: use o background do job selecionado ou envie uma imagem.",
  "No completed shape yet.": "Nenhum shape concluído ainda.",
  "Use canvas job": "Usar job do canvas",
  "Clear source": "Limpar origem",

  // animation/catalog.ts
  "Catalog not available ({status}). Install it in Settings → Animation (or run build/vendor-mesh2motion-animations.py in the checkout).":
    "Catálogo não disponível ({status}). Instale em Configurações → Animação (ou rode build/vendor-mesh2motion-animations.py no checkout).",

  // tools/ArdyTool.tsx + components/ArdyWorkspace.tsx
  "Motion": "Movimento",
  "For scripts, use aigametools.animation.ardy(...).": "Em scripts, use aigametools.animation.ardy(...).",
  "Timeline: author constraints and arrange generated clips.":
    "Timeline: crie constraints e organize os clipes gerados.",
  "Export timeline": "Exportar timeline",
  "Select a generated clip to preview it here.": "Selecione um clipe gerado para pré-visualizar aqui.",
  "Segment": "Trecho",
  "Waypoint": "Waypoint",
  "Pose keyframe": "Keyframe de pose",
  "Playhead: {time}s": "Cursor: {time}s",
  "Prompt": "Prompt",
  "Constraints": "Constraints",
  "Clips": "Clipes",
  "empty prompt": "prompt vazio",
  "A person walks forward.": "Uma pessoa anda para frente.",
  "Generated clips": "Clipes gerados",
  "No ARDY result yet. Generate a segment to see clips here.":
    "Nenhum resultado do ARDY ainda. Gere um trecho para ver os clipes aqui.",
  "No constraints yet.": "Nenhuma constraint ainda.",
  "Root waypoint": "Waypoint de raiz",
  "Heading (degrees)": "Direção (graus)",
  "Prompt segments": "Trechos de prompt",
  "Select a clip in the timeline first.": "Selecione um clipe na timeline primeiro.",
  "This clip has no stored motion file.": "Este clipe não tem arquivo de movimento salvo.",
  "Upload a rigged model in the form first.": "Envie um modelo rigado no formulário primeiro.",
  "Write a prompt for the segment.": "Escreva um prompt para o trecho.",
  "ARDY segment submitted to the queue.": "Trecho do ARDY enviado para a fila.",
  "Add at least one generated clip to the timeline.": "Adicione ao menos um clipe gerado à timeline.",
  "Timeline export submitted to the queue.": "Export da timeline enviado para a fila.",
  // ARDY editor / batch workflow
  "Load a rigged model, click \"Open editor\" and build as many named animations as you need in the ARDY timeline. All clips are generated by a single ARDY batch and exported together in one GLB.":
    "Carregue um modelo rigado, clique em \"Abrir editor\" e crie quantas animações nomeadas precisar na timeline do ARDY. Todos os clipes são gerados em um único lote do ARDY e exportados juntos em um GLB.",
  "Load a rigged model, click \"Open editor\" and create animation tabs. Each tab can hold several prompts in sequence and is generated as one named animation inside the same editor job.":
    "Carregue um modelo rigado, clique em \"Abrir editor\" e crie abas de animação. Cada aba pode conter vários prompts em sequência e é gerada como uma animação nomeada dentro do mesmo job do editor.",
  "Open the ARDY timeline editor": "Abrir o editor de timeline do ARDY",
  "Upload a rigged model first": "Envie um modelo rigado primeiro",
  "Upload a rigged model first.": "Envie um modelo rigado primeiro.",
  "Export a new GLB with all named animations": "Exportar um novo GLB com todas as animações nomeadas",
  "Generating…": "Gerando…",
  "Waiting for ARDY…": "Aguardando o ARDY…",
  "Some animations are missing their source file. Regenerate them.":
    "Algumas animações estão sem o arquivo de origem. Regenere-as.",
  "Open editor": "Abrir editor",
  "Back to editor": "Voltar ao editor",
  "Upload a rigged model and click \"Open editor\" to build prompts, animations and constraints in the ARDY timeline.":
    "Envie um modelo rigado e clique em \"Abrir editor\" para criar prompts, animações e constraints na timeline do ARDY.",
  "ARDY editor": "Editor ARDY",
  "Playback": "Reprodução",
  "Previous frame (J)": "Frame anterior (J)",
  "Next frame (K)": "Próximo frame (K)",
  "Play (Space)": "Reproduzir (Espaço)",
  "Pause (Space)": "Pausar (Espaço)",
  "Playhead": "Cursor",
  "Waypoint mode: click the ground to add a 2D Root waypoint":
    "Modo waypoint: clique no chão para adicionar um waypoint 2D Root",
  "Add a prompt segment": "Adicionar um trecho de prompt",
  "Zoom out": "Diminuir zoom",
  "Zoom in": "Aumentar zoom",
  "Generating animations…": "Gerando animações…",
  "Add or edit a prompt to generate animations": "Adicione ou edite um prompt para gerar animações",
  "Generate all pending prompts in one ARDY batch":
    "Gerar todos os prompts pendentes em um único lote do ARDY",
  "Gerar animações": "Gerar animações",
  "Gerando…": "Gerando…",
  "Name": "Nome",
  "Text": "Texto",
  "Start (s)": "Início (s)",
  "Duration (s)": "Duração (s)",
  "queued": "na fila",
  "generating": "gerando",
  "error": "erro",
  "pending": "pendente",
  "ready": "pronto",
  "Split prompt at the playhead": "Dividir prompt no cursor",
  "Remove prompt": "Remover prompt",
  "Animation": "Animação",
  "Trim in (s)": "Corte inicial (s)",
  "Trim out (s)": "Corte final (s)",
  "Remove animation": "Remover animação",
  "Frame": "Frame",
  "End frame": "Frame final",
  "Heading": "Direção",
  "End X": "X final",
  "End Z": "Z final",
  "Dense": "Denso",
  "captured from clip": "capturado do clipe",
  "No source clip": "Sem clipe de origem",
  "Remove constraint": "Remover constraint",
  "Clear selection": "Limpar seleção",
  "{count} prompt(s) in this batch · the editor is locked meanwhile":
    "{count} prompt(s) neste lote · o editor fica bloqueado enquanto isso",
  "You can cancel through the queue button in the top bar.":
    "Você pode cancelar pelo botão da fila na barra superior.",
  "Add prompts to the timeline and click \"Gerar animações\" to create the first clip.":
    "Adicione prompts à timeline e clique em \"Gerar animações\" para criar o primeiro clipe.",
  "No generated animation covering this frame yet.":
    "Nenhuma animação gerada cobrindo este frame ainda.",
  "{count} animation(s) ready · export from the sidebar to build the final GLB.":
    "{count} animação(ões) pronta(s) · exporte pela sidebar para montar o GLB final.",
  "No animations generated yet.": "Nenhuma animação gerada ainda.",
  "Batch in progress…": "Lote em andamento…",
  "ARDY batch queued ({count} prompt(s)).": "Lote ARDY enviado para a fila ({count} prompt(s)).",
  "The ARDY batch finished without a draft report.":
    "O lote ARDY terminou sem o relatório de rascunho.",
  "Could not read the draft report.": "Não foi possível ler o relatório de rascunho.",
  "ARDY generated {count} animation(s).": "O ARDY gerou {count} animação(ões).",
  "Batch generation canceled.": "Geração em lote cancelada.",
  "Batch generation failed.": "Falha na geração em lote.",
  "Animation timeline": "Timeline de animação",
  "Timeline": "Timeline",
  "Prompts": "Prompts",
  "Animations": "Animações",
  "Double-click here or use Add prompt": "Clique duas vezes aqui ou use Adicionar prompt",
  "Generated clips appear here": "Os clipes gerados aparecem aqui",
  "click waypoint": "clique para waypoint",
  "click pose": "clique para pose",
  "Click or drag to move the playhead": "Clique ou arraste para mover o cursor",
  "Click to add a waypoint · Ctrl/Cmd+click for a trajectory interval · right-click to delete":
    "Clique para adicionar um waypoint · Ctrl/Cmd+clique para um intervalo de trajetória · clique direito para excluir",
  "Click inside a generated clip to add a pose target · right-click to delete":
    "Clique dentro de um clipe gerado para adicionar uma pose · clique direito para excluir",
  "Place a pose keyframe inside a generated animation.":
    "Posicione o keyframe de pose dentro de uma animação gerada.",
  "2D Root": "Raiz 2D",
  "Full Body": "Corpo inteiro",
  "Left Hand": "Mão esquerda",
  "Right Hand": "Mão direita",
  "Left Foot": "Pé esquerdo",
  "Right Foot": "Pé direito",
  "Upload a rigged model to preview it here.": "Envie um modelo rigado para pré-visualizar aqui.",
  "Loading preview…": "Carregando pré-visualização…",
  "Could not load the model.": "Não foi possível carregar o modelo.",
  "Click the ground to add a waypoint": "Clique no chão para adicionar um waypoint",
  "Frame model": "Enquadrar modelo",
  "Auto rotate": "Rotação automática",
  "Grid": "Grade",
  "Skeleton": "Esqueleto",
  "Lighting": "Iluminação",
  "Reset camera": "Redefinir câmera",
  "Target model": "Modelo alvo",
  "Could not load the model in the ARDY preview: {error}":
    "Não foi possível carregar o modelo na pré-visualização do ARDY: {error}",
  "WebGL is unavailable in this browser{detail}.":
    "WebGL não está disponível neste navegador{detail}.",
  "Each tab is one named animation with its own prompts and constraints.": "Cada aba é uma animação nomeada com seus próprios prompts e constraints.",
  "Add animation": "Adicionar animação",
  "Result": "Resultado",
  "Generate this animation to see its clip here": "Gere esta animação para ver o clipe aqui",
  "Trim start": "Corte inicial",
  "Trim end": "Corte final",
  "Generate this animation first to capture a pose keyframe.": "Gere esta animação primeiro para capturar um keyframe de pose.",
  "This generated animation has no stored motion file.": "Esta animação gerada não tem arquivo de movimento salvo.",
  "Animation waiting in queue…": "Animação aguardando na fila…",
  "Generating animation…": "Gerando animação…",
  "The controls of this tab are locked while its variation runs.": "Os controles desta aba ficam bloqueados enquanto a variação dela roda.",
  "You can switch tabs and keep editing the others.": "Você pode trocar de aba e continuar editando as outras.",
  "Edit the prompts inline in the timeline and click \"Gerar animações\" in this tab.": "Edite os prompts inline na timeline e clique em \"Gerar animações\" nesta aba.",
  "{clips} ready clip(s) in {tabs} animation tab(s).": "{clips} clipe(s) pronto(s) em {tabs} aba(s) de animação.",
  "No animations yet.": "Nenhuma animação ainda.",
  "Editor job": "Job do editor",
  "Write a prompt in the timeline first": "Escreva um prompt na timeline primeiro",
  "Write a prompt in the timeline first.": "Escreva um prompt na timeline primeiro.",
  "This animation is up to date": "Esta animação está atualizada",
  "Generate this animation in the editor job queue": "Gerar esta animação na fila do job do editor",
  "Variation queued in the editor job.": "Variação enfileirada no job do editor.",
  "ARDY editor job queued.": "Job do editor ARDY enfileirado.",
  "Animation \"{name}\" generated.": "Animação \"{name}\" gerada.",
  "The ARDY variation finished without a draft report.": "A variação ARDY terminou sem relatório de rascunho.",
  "No clip was returned for this animation.": "Nenhum clipe foi retornado para esta animação.",
  "Animation generation failed.": "Falha na geração da animação.",
  "Export ready.": "Exportação pronta.",
  "Export variation failed.": "Falha na variação de exportação.",
  "Final GLB exported.": "GLB final exportado.",
  "Exporting GLB…": "Exportando GLB…",
  "Client export could not finish; using an export variation in the editor job.": "A exportação no navegador não terminou; usando uma variação de exportação no job do editor.",
  "Export variation queued in the editor job.": "Variação de exportação enfileirada no job do editor.",
  "Export variation queued…": "Variação de exportação enfileirada…",
  "Generate the pending animation tabs before exporting.": "Gere as abas de animação pendentes antes de exportar.",
  "Loading target model…": "Carregando modelo alvo…",
  "Loading animation {index}/{count}…": "Carregando animação {index}/{count}…",
  "Na fila…": "Na fila…",
  "View final GLB": "Ver GLB final",
  "Export the model first to view the final GLB": "Exporte o modelo primeiro para ver o GLB final",
  "Open in editor": "Abrir no editor",
  "Back to preview": "Voltar ao preview",
  "Leave the editor and return to the preview": "Sair do editor e voltar para o preview",
  "ARDY tool is not ready.": "A ferramenta ARDY não está pronta.",
  "Job has no editor state": "O job não possui estado do editor.",
  "The variation report does not contain this animation.": "O relatório da variação não contém esta animação.",
  "Generate animations": "Gerar animações",
  "Queued…": "Na fila…",
  "Use + to create an animation tab.": "Use + para criar uma aba de animação.",
  "Edit the prompts inline in the timeline and click \"Generate animations\" in this tab.":
    "Edite os prompts inline na timeline e clique em \"Gerar animações\" nesta aba.",
  "In place": "Fixo no local",
  "In place: remove horizontal root motion; keep height and rotations":
    "Fixo no local: remove a translação horizontal da raiz; mantém altura e rotações",
  "Align to ground": "Alinhar ao chão",
  "Align to ground (manual, per session): Y up, origin at (0, 0, 0), lowest mesh point at y = 0":
    "Alinhar ao chão (manual, por sessão): Y para cima, origem em (0, 0, 0), ponto mais baixo da malha em y = 0",
  "Delete animation": "Excluir animação",
  "Delete animation?": "Excluir animação?",
  "Delete": "Excluir",
  "This permanently removes \"{name}\" and all of its generated assets. It cannot be undone.":
    "Isso remove permanentemente \"{name}\" e todos os assets gerados dela. Não é possível desfazer.",
  "The final exported GLB becomes outdated and is removed as well.":
    "O GLB final exportado fica desatualizado e também é removido.",
  "The target model and editor job are kept; a new empty animation tab will be created automatically.":
    "O modelo alvo e o job do editor são mantidos; uma nova aba de animação vazia será criada automaticamente.",
  "Animation deleted. A new empty tab was created.":
    "Animação excluída. Uma nova aba vazia foi criada.",
  "Animation and its assets were deleted.":
    "A animação e seus assets foram excluídos.",
  "Edit constraint": "Editar constraint",
  "Move": "Mover",
  "Rotate": "Girar",
  "Snap": "Snap",
  "Move marker": "Mover marcador",
  "Rotate marker": "Girar marcador",
  "Snap to 0.1 m and 15°": "Snap em 0,1 m e 15°",
  "Edited in 3D": "Editado em 3D",
  "Constraint": "Constraint",
  "draft": "rascunho",
  "canceled": "cancelado",
  "Click to add a pose target from the generated animation · right-click to delete":
    "Clique para adicionar um alvo de pose a partir da animação gerada · clique direito para excluir",
  "The editor is open — use Generate animations inside the editor, or return to preview.":
    "O editor está aberto — use Gerar animações dentro do editor ou volte ao preview.",
  "All animations downloaded.": "Todas as animações foram baixadas.",
  "No generated animations to download.":
    "Não há animações geradas para baixar.",
  "Wait for the ARDY job to finish before downloading all animations.":
    "Aguarde o job ARDY terminar antes de baixar todas as animações.",

  // Audio editor
  "Upload an audio file (or use one from the canvas), click \"Open editor\" and trim, cut, adjust volume and equalize it. Render creates a new job in the queue.":
    "Envie um arquivo de áudio (ou use um do canvas), clique em \"Abrir editor\" e corte o início/fim ou trechos internos, ajuste o volume e equalize. Renderizar cria um novo job na fila.",

  // Vegetation / Trees tool
  "Loading catalog…": "Carregando catálogo…",
  "Object": "Objeto",
  "Type": "Tipo",
  "Search species or model": "Buscar espécie ou modelo",
  "e.g. oak, boulder, blue fescue…": "ex.: carvalho, granito, festuca azul…",
  "Results": "Resultados",
  "No matching models.": "Nenhum modelo encontrado.",
  "Main settings": "Configurações principais",
  "Object settings": "Ajustes do objeto",
  "Exports": "Exportações",
  "Exports are generated in one job and saved to history/assets.":
    "As exportações são geradas em um único job e salvas no histórico/assets.",
  "Advanced recipe file": "Arquivo de receita avançado",
  "Recipe file (.json)": "Arquivo de receita (.json)",
  "Use branch sketches, bark/leaf painting and shader graphs from Python helpers or upload a full TreeGen JSON recipe.":
    "Use galhos, pintura de casca/folhas e shader graphs pelos helpers Python ou envie uma receita JSON completa do TreeGen.",
  "Trees": "Árvores",
  "Shrubs": "Arbustos",
  "Grasses": "Gramíneas",
  "Flowers": "Flores",
  "Crops": "Culturas",
  "Ferns": "Samambaias",
  "Cacti": "Cactos",
  "Succulents": "Suculentas",
  "Bamboo": "Bambu",
  "Tropical plants": "Plantas tropicais",
  "Fungi": "Cogumelos",
  "Forest debris": "Detritos florestais",
  "Mosses": "Musgos",
  "Aquatic plants": "Plantas aquáticas",
  "Climbers": "Trepadeiras",
  "Scrub": "Matagal",
  "Herbs": "Ervas",
  "Plantation crops": "Culturas de plantação",
  "Ornamentals": "Ornamentais",
  "Landscaping": "Paisagismo",
  "Carnivorous plants": "Plantas carnívoras",
  "Marine flora": "Flora marinha",
  "Berry plants": "Plantas frutíferas",
  "Epiphytes": "Epífitas",
  "Marsh plants": "Plantas de brejo",
  "Liverworts": "Hepáticas",
  "Lichens": "Líquens",
  "Shoreline": "Litoral",
  "Reef scenery": "Cenário de recife",
  "Rocks": "Rochas",
  "Width": "Largura",
  "Depth": "Profundidade",
  "Spread": "Envergadura",
  "Leaf colour": "Cor das folhas",
  "Tip colour": "Cor das pontas",
  "Bark colour": "Cor da casca",
  "Underside colour": "Cor do verso",
  "Autumn colour": "Cor de outono",
  "Autumn amount": "Intensidade do outono",
  "Leaf roughness": "Rugosidade das folhas",
  "Roundness": "Arredondamento",
  "Fractures": "Fraturas",
  "Pores": "Poros",
  "Lichen": "Líquen",
  "Grain": "Grão",
  "Relief": "Relevo",
  "Matrix colour": "Cor da matriz",
  "Mineral colour": "Cor mineral",
  "Pattern": "Padrão",
  "Detail": "Detalhe",
  "Texture resolution": "Resolução da textura",
  "Bark resolution": "Resolução da casca",
  "Habit": "Hábito",
  "Shape": "Forma",
  "Bark type": "Tipo de casca",
  "Foliage": "Folhagem",
  "Variation": "Variação",
  "Count": "Quantidade",
  "Branch cards": "Cartões de galho",
  "GLB": "GLB",
  "glTF": "glTF",
  "OBJ": "OBJ",
  "FBX": "FBX",
  "LODs": "LODs",
  "PBR maps": "Mapas PBR",
  "Impostor atlas": "Atlas de impostor",
  "Sprites": "Sprites",
  "PNG snapshot": "Snapshot PNG",
  "Engine/Nanite": "Engine/Nanite",
  "Rig + wind": "Rig + vento",
  "Growth report": "Relatório de crescimento",
  "Leaf transforms": "Transformações das folhas",
  "Shader graph": "Shader graph",
  "Collision": "Colisão",
  "Shader wind": "Vento com shader",

  // Character / GNM tool
  "Loading character catalog…": "Carregando catálogo de personagens…",
  "Experimental GNM: rigged characters with basic PBR materials. No skin textures, hair or clothing yet.":
    "GNM experimental: personagens rigados com materiais PBR básicos. Ainda sem texturas de pele, cabelo ou roupas.",
  "Character preset": "Preset de personagem",
  "Ready characters: pick one and adjust a few controls.":
    "Personagens prontos: escolha um e ajuste poucos controles.",
  "Character presets": "Presets de personagem",
  "Preset": "Preset",
  "Natural": "Natural",
  "Slim": "Esguia",
  "Athletic": "Atlética",
  "Robust": "Robusta",
  "Compact": "Compacta",
  "Tall": "Alta",
  "Classic": "Clássica",
  "Expressive": "Expressiva",
  "Balanced adult character in A-pose with neutral expression.":
    "Personagem adulto equilibrado em pose A com expressão neutra.",
  "Taller, leaner build with softer facial variation.":
    "Corpo mais alto e esguio, com variação facial mais suave.",
  "Stronger soft-tissue build and balanced proportions.":
    "Estrutura corporal mais forte e proporções equilibradas.",
  "Broad, heavier build with a fuller face.":
    "Estrutura mais larga e robusta, com rosto mais cheio.",
  "Shorter adult build with natural proportions.":
    "Personagem adulto mais baixo, com proporções naturais.",
  "Long-limbed adult character with darker complexion.":
    "Personagem adulto mais alto, com pele mais escura.",
  "Distinctive face variation with light eyes.":
    "Variação facial marcante com olhos claros.",
  "Ready-to-show character with a smiling expression.":
    "Personagem pronta para exibir, com expressão sorridente.",
  "Height (m)": "Altura (m)",
  "Build": "Porte",
  "Face variation": "Variação facial",
  "Expression": "Expressão",
  "Neutral": "Neutra",
  "Happy": "Feliz",
  "Smile wide": "Sorriso amplo",
  "Surprise": "Surpresa",
  "Squint": "Semicerrado",
  "Wink left": "Piscar esquerdo",
  "Wink right": "Piscar direito",
  "Sad": "Triste",
  "Pucker": "Biquinho",
  "Disgust": "Nojo",
  "Snarl": "Rosnado",
  "Tongue out": "Língua para fora",
  "Skin tone": "Tom de pele",
  "Light": "Claro",
  "Medium": "Médio",
  "Olive": "Oliva",
  "Brown": "Moreno",
  "Dark": "Escuro",
  "Eye color": "Cor dos olhos",
  "Blue": "Azul",
  "Green": "Verde",
  "Hazel": "Mel",
  "Gray": "Cinza",
  "PLY": "PLY",
  "GLB is rigged with skeleton, skin weights and PBR materials. recipe.json and summary.json are always saved.":
    "O GLB sai rigado com esqueleto, pesos de pele e materiais PBR. recipe.json e summary.json são sempre salvos.",
  "Advanced": "Avançado",
  "Expression strength": "Intensidade da expressão",
  "Include PBR materials": "Incluir materiais PBR",
  "Model variant": "Variante do modelo",
  "Full body": "Corpo completo",
  "Head only": "Somente cabeça",
  "Gender (head variant)": "Gênero (variante cabeça)",
  "Female": "Feminino",
  "Male": "Masculino",
  "Ethnicity (head variant)": "Etnia (variante cabeça)",
  "Middle Eastern": "Oriente Médio",
  "Asian": "Asiática",
  "White": "Branca",
  "Black": "Negra",
  "Include skeleton and skin weights": "Incluir esqueleto e pesos de pele",
  "Include twist helper joints": "Incluir joints auxiliares de torção",
  "Identity overrides (JSON)": "Ajustes de identidade (JSON)",
  "Expression vector (JSON)": "Vetor de expressão (JSON)",
  "Pose rotations (JSON)": "Rotações de pose (JSON)",
  "Root translation (JSON)": "Translação da raiz (JSON)",
  "Full identity, expression and pose controls are available through the Python SDK: aigametools.character.create(...).":
    "Controles completos de identidade, expressão e pose estão disponíveis pelo SDK Python: aigametools.character.create(...).",
};
