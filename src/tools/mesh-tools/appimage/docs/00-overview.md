# meshtools — pós-processamento de malhas 3D

Runtime **Blender headless** (4.5 LTS) para deixar os GLBs gerados pelo
AIGameTools prontos para um jogo: limpeza/watertight e LODs.

## Comandos

```bash
meshtools cleanup modelo.glb -o modelo_clean.glb
meshtools cleanup modelo.glb -o modelo_clean.glb --mode solid --target-faces 50000
meshtools lod modelo.glb -o modelo_lod0.glb --preset desktop
meshtools lod modelo.glb --out-dir out/ --levels 4 --bake-normals
meshtools inspect modelo.glb --json
```

## Modos de limpeza

- `preserve` (padrão): merge de vértices, buracos, degenerados, loose, faces
  internas, normais e decimação opcional. **Mantém UV, materiais, rig, pesos e
  animações.**
- `solid`: junta as malhas, aplica voxel remesh (garante superfície fechada) e
  depois decima. **Destrói UV/rig/animação** — use para props estáticos.

O relatório (`*.report.json`) traz `watertight`, `boundary_edges`,
`non_manifold_edges`, componentes e contagem de ossos/animações antes e depois.
Malhas abertas legítimas (folhagem, tecido, planos) continuam abertas em
`preserve`; o relatório apenas informa.

## LODs

- `--preset mobile|desktop|hero` escolhe ratios padrão; `custom` usa
  `--ratios` (ex.: `0.5,0.25,0.125`) ou `--faces` (ex.: `50000,15000,5000`).
- Saída: `<base>_lod0.glb` … `<base>_lodN.glb`, `lods.json` e, se o bake
  estiver ligado, `<base>_lodN_normal.png`.
- O bake de normal map roda em **Cycles CPU** (selecionado→ativo). Se faltar UV
  no nível baixo, é feito um `smart_project`. Falhas de bake não abortam o job:
  o LOD sai sem normal map e o motivo fica em `warnings`.
- Rig/animação são preservados nos LODs (o modificador Armature continua alvo).

## Formato de entrada

Aceita `.glb`, `.gltf`, `.obj` e `.fbx`. O eixo do glTF é mantido (`export_yup`),
sem reescala automática.

## Variáveis

- `MESHTOOLS_BLENDER`: caminho explícito do binário do Blender.
- `MESHTOOLS_DATA_DIR`: config/scripts/temp do Blender (padrão no data dir).

## Animação (retarget)

O comando `meshtools animation create TARGET.glb` aplica clipes em um rig
usando o mesmo Blender embutido. Fontes aceitas: arquivo `.glb/.gltf/.fbx` com
clipes ou o catálogo Mesh2Motion (`--catalog human/walk`).

- `--map auto|names|position` e `--bone-map origem=alvo` controlam o mapeamento.
- `--mode retarget` compensa a rest-pose; `simple` copia as rotações locais.
- `--root-motion/--no-root-motion` controla a translação do osso raiz.
- `animation catalog list|search` lê o catálogo; `animation inspect` resume um GLB.
- O catálogo original usa `EXT_meshopt_compression`, que o Blender não importa.
  A build gera `ui/dist/animation-catalog-cli` descomprimido com
  `src/ui/web/scripts/decompress-animation-catalog.mjs`.
