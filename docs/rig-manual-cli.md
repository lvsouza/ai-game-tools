# Rig manual via CLI — guia completo (presets Mesh2Motion)

Este guia explica como usar todos os recursos de **rig manual** (`rig.manual`)
pela CLI: presets de esqueleto do Mesh2Motion, ajuste de juntas, binding/skinning
automático, weight painting determinístico por JSON e inclusão de clipes do
catálogo. A mesma engine roda no navegador (`aigametools ui` → Rig → Manual);
na UI você edita visualmente e exporta um `rig-layout.json` para reproduzir no
CLI.

## 1. Dois modos de riggin no AIGameTools

| Comando | Motor | Quando usar |
|---|---|---|
| `aigametools rig create` | SkinTokens (IA, ROCm) | Gerar esqueleto + skin automaticamente por IA. |
| `aigametools rig manual create` | Blender headless + presets Mesh2Motion (CPU) | Você quer escolher um rig conhecido (humano, raposa, pássaro, dragão, kaiju, aranha, cobra, peixe, cavalo), posicionar ossos manualmente, controlar pesos e pintar/ajustar weights. |

Os presets são os mesmos do [Mesh2Motion](https://github.com/Mesh2Motion/mesh2motion-app)
(assets CC0). A UI e o CLI compartilham o diretório `rig-presets`.

## 2. Requisitos e ambiente

- **AppImage**: tudo incluso (`meshtools` + Blender + presets + catálogo).
- **Container/dev**: baixe o runtime do meshtools e o catálogo de animações em
  **Configurações → Ferramentas**, ou via deps:
  ```bash
  aigametools deps install meshtools --parts runtime
  aigametools deps install animationcatalog --parts models
  ```
- Não precisa de GPU. O rig manual usa CPU via Blender headless.

## 3. Conceitos

- **Preset**: esqueleto base (`human`, `fox`, `bird`, `dragon`, `kaiju`,
  `spider`, `snake`, `shark`, `horse`).
- **Variante de mão** (humano): `all-fingers`, `thumb-and-index`,
  `simplified-hand`, `single-bone`.
- **Escala/auto-fit**: `--scale auto` mede a malha e o esqueleto e encaixa
  (altura, centro e chão).
- **Layout (`rig-layout.json`)**: snapshot reproduzível do rig: preset, mão,
  escala/offset/rotação, posições dos ossos, opções de skin, overrides de pesos
  e clipes. Exportado da UI ou escrito à mão.
- **Skinning**: pesos automáticos com o mesmo pipeline do Mesh2Motion (distância
  por midpoint de osso, correção de extremidades, suavização categorizada,
  normalização e correção opcional de cabeça para humanos).
- **Weight painting**: o CLI aplica overrides determinísticos
  (`--weights`) e/ou operações declarativas (`--paint-script`). A pintura com
  brush interativo é feita na UI; exporte o layout para reproduzir o resultado.
- **Clipes**: opcionalmente importa clipes do catálogo Mesh2Motion (mesmos nomes
  de ossos do preset) e exporta o GLB já com animações.

## 4. Fluxo recomendado (passo a passo)

### 4.1 Listar presets

```bash
aigametools rig manual list-presets
aigametools rig manual list-presets --json
```

As imagens de referência de cada preset ficam em
`src/ui/web/public/rig-presets/<preset>/reference.png` (ou no payload do
runtime).

### 4.2 Criar um rig base com auto-fit

```bash
aigametools rig manual create personagem.glb \
  --preset human \
  --hand all-fingers \
  --scale auto \
  -o personagem-rigged.glb
```

Resultado: GLB com armature do preset, malha vinculada (skin), pesos automáticos
e preview 3D no Assets/Histórico da UI.

### 4.3 Ajustar juntas manualmente

Use flags diretas para ajustes pontuais (coordenadas em **glTF/Three Y-up**):

```bash
aigametools rig manual create personagem.glb \
  --preset human \
  --scale auto \
  --bone-pos head=0,1.72,0 \
  --bone-pos hand_l=-0.42,1.02,0 \
  --bone-rot upperarm_l=0,0,-25 \
  --bone-quat spine_02=0,0,0,1 \
  -o personagem-rigged.glb
```

- `--bone-pos OSSO=x,y,z`: move a cabeça do osso no mundo.
- `--bone-rot OSSO=rx,ry,rz`: incrementa rotação em graus (pose).
- `--bone-quat OSSO=x,y,z,w`: define quaternion de pose.
- `--skeleton-offset x,y,z` / `--skeleton-rotation rx,ry,rz`: desloca/rotaciona o
  esqueleto inteiro.
- Opcionalmente `--head-correction --head-plane 1.4` para personagens com cabeça
  grande (preset humano).

> Para ajustes visuais precisos, o fluxo mais produtivo é abrir **Rig → Manual**
> na UI, posicionar com gizmo/arrastar na malha, exportar `rig-layout.json` e
> usar `--layout rig-layout.json` no CLI.

### 4.4 Reproduzir um layout exportado da UI

Na UI:
1. Ajuste preset, escala, juntas, skin, pesos e clipes.
2. Em **Layout / CLI**, clique **Exportar layout JSON** (`rig-layout.json`).
3. Opcionalmente clique **Copiar comando CLI** para copiar o comando pronto.

No terminal:

```bash
aigametools rig manual create personagem.glb \
  --layout rig-layout.json \
  -o personagem-rigged.glb
```

O `--layout` já contém `preset`, `hand_variant`, `skeleton`, `skinning`,
`weight_overrides` e `clips`; as flags explícitas sobrescrevem o que for
informado.

### 4.5 Weight painting pelo CLI

#### a) Aplicar overrides exportados da UI / escritos à mão

Formato (`weights.json`):

```json
{
  "weight_overrides": {
    "0": {
      "123": [
        { "bone": "spine_03", "weight": 1.0 }
      ],
      "124": [
        { "bone": "spine_03", "weight": 0.7 },
        { "bone": "spine_02", "weight": 0.3 }
      ]
    }
  }
}
```

Uso:

```bash
aigametools rig manual create personagem.glb \
  --preset human \
  --weights weights.json \
  -o personagem-rigged.glb
```

A chave de primeiro nível é o **índice da geometria/malha** (ordem de importação;
para modelos de uma malha é sempre `"0"`) e o segundo nível é o **índice do
vértice**. Os pesos são normalizados e limitados às 4 maiores influências
(glTF).

#### b) Script de pintura declarativo (`--paint-script`)

Permite adicionar/subtrair/suavizar pesos sem UI. Cada operação pode agir em
vértices explícitos ou numa esfera no espaço do modelo (Y-up):

```json
{
  "operations": [
    {
      "mode": "add",
      "bone": "spine_03",
      "mesh": 0,
      "center": [0, 1.35, 0],
      "radius": 0.18,
      "strength": 0.7
    },
    {
      "mode": "subtract",
      "bone": "pelvis",
      "mesh": 0,
      "vertices": [{ "index": 123, "falloff": 0.8 }],
      "strength": 0.5
    },
    {
      "mode": "smooth",
      "mesh": 0,
      "center": [0, 1.0, 0],
      "radius": 0.15,
      "strength": 0.6
    }
  ]
}
```

```bash
aigametools rig manual create personagem.glb \
  --preset human --scale auto \
  --paint-script paint.json \
  -o personagem-rigged.glb
```

- `add`: aproxima o peso do osso de `1.0`; `subtract`: reduz em direção a `0`;
  `smooth`: mistura com a média dos vértices vizinhos.
- `vertices`: lista de índices ou `{index, falloff}` (falloff 0..1).
- `center` + `radius`: seleciona vértices por distância no espaço 3D (falloff
  smoothstep).
- Após cada alteração os pesos são renaturalizados e limitados a 4 influências.

### 4.6 Incluir clipes do catálogo no GLB

```bash
aigametools rig manual create personagem.glb \
  --preset human --scale auto \
  --clips human/idle,human/walk \
  -o personagem-animado.glb
```

- `--clips none`: exporta apenas o rig.
- `--clips all`: inclui todos os clipes do preset.
- `--clips id1,id2`: lista específica; consulte com
  `aigametools animation catalog list --rig human --query walk`.
- O catálogo precisa estar disponível no runtime/`AIGAMETOOLS_HOME` ou informe
  `--catalog-dir`.

Se precisar retarget de um esqueleto diferente do preset, exporte o rig sem
clipes e use o CLI de animação:

```bash
aigametools animation create personagem-rigged.glb \
  --source animacao.glb \
  --map auto \
  --bone-map Hips=pelvis,Spine=spine_01,Head=head \
  --root-motion \
  -o personagem-final.glb
```

`--bone-map` aceita pares `origem=destino`; `--mapping-file` aceita JSON
`{ "origem": "destino" }` (o preset de mapeamento de ossos salvo na UI). Use
`--map names|position|auto`, `--mode retarget|simple` e `--clips` /
`--target-clips` conforme necessário.

## 5. Esquema do `rig-layout.json`

```json
{
  "version": 1,
  "preset": "human",
  "hand_variant": "all-fingers",
  "meshes": ["mesh-0"],
  "skeleton": {
    "scale": 1.0,
    "offset": [0, 0, 0],
    "rotation_deg": [0, 0, 0],
    "bones": {
      "root": {
        "parent": null,
        "head": [0, 0, 0],
        "position": [0, 0, 0],
        "quaternion": [0, 0, 0, 1],
        "scale": [1, 1, 1]
      }
    }
  },
  "skinning": {
    "head_correction": false,
    "head_plane_height": 1.4
  },
  "weight_overrides": {},
  "clips": []
}
```

- `head` está em coordenadas **Y-up** (mesmas do glTF/Three).
- `position`, `quaternion` e `scale` são transforms locais do osso (usados ao
  importar de volta na UI).
- `weight_overrides` usa os índices de geometria/vértice descritos acima.

## 6. Boas práticas para melhores resultados

1. **Pose de entrada**: envie o modelo em T-pose ou A-pose, ereto, com braços
   afastados do tronco e pernas separadas. Isso melhora bastante os pesos
   automáticos.
2. **Escolha do preset**: use o mais próximo da anatomia (humano, quadrúpede,
   ave, peixe, cobra etc.); confira a imagem de referência em
   `rig-presets/<preset>/reference.png`.
3. **Escala/auto-fit**: deixe `--scale auto` como padrão; use `--scale N` apenas
   para compensar modelos com unidades inesperadas.
4. **Juntas**: no CLI, use `--layout` produzido pela UI para posicionamento
   fino. Ajustes manuais de juntas no CLI são boas para correções pequenas e
   reprodutibilidade.
5. **Mãos**: no humano, `all-fingers` preserva todos os dedos;
   `thumb-and-index`, `simplified-hand` e `single-bone` reduzem ossos e deixam o
   skinning mais simples/rápido.
6. **Cabeça grande**: ative `--head-correction` e ajuste `--head-plane` para a
   altura do pescoço (em Y-up). Vérebices acima do plano deixam de ser puxados
   pelos braços.
7. **Weight painting**: comece pelos pesos automáticos; use `subtract`/`smooth`
   em ombros, quadril, joelhos e pescoço; use `weights.json` para correções
   pontuais e versionáveis.
8. **Clipes**: se o preset é o mesmo do catálogo, inclua direto com `--clips`;
   se o rig foi editado manualmente e algum osso foi removido, verifique o
   resultado na aba Animação.
9. **Reprodutibilidade**: salve `rig-layout.json`, `weights.json` e
   `paint.json` junto do modelo no controle de versão; o mesmo comando gera o
   mesmo rig/weights.

## 7. Documentação auxiliar e troubleshooting

- **Presets não encontrados**: rode
  `python3 build/vendor-mesh2motion-rig-presets.py --verify` no checkout ou
  passe `--preset-dir`.
- **Catálogo não encontrado**: instale `animationcatalog` nas dependências ou
  passe `--catalog-dir`; no checkout,
  `node src/ui/web/scripts/decompress-animation-catalog.mjs`.
- **Modelo com várias malhas**: os overrides de pesos usam o índice da malha na
  ordem importada; prefira um mesh por arquivo ou valide os índices.
- **Vértices sem peso**: o solver garante ao menos uma influência; se um osso
  foi removido pela variante de mão, pesos antigos desse osso são ignorados.
- **GLB com `EXT_meshopt_compression`**: o Blender não importa compressão
  meshopt; use o catálogo CLI descomprimido ou um GLB sem compressão.
- **Jobs e histórico**: todo comando com `-o` registra job no histórico/Assets da
  UI (mesma fila compartilhada); `--no-record` desliga o registro.

## 8. Exemplos completos

```bash
# Humano T-pose com auto-fit e correção de cabeça
aigametools rig manual create heroi.glb \
  --preset human --hand all-fingers --scale auto \
  --head-correction --head-plane 1.45 \
  -o heroi-rigged.glb

# Layout da UI + overrides de peso + clipes
aigametools rig manual create heroi.glb \
  --layout rig-layout.json \
  --weights weights.json \
  --clips human/idle,human/walk \
  -o heroi-final.glb

# Quadrúpede com ajuste de juntas e depois animação
aigametools rig manual create lobo.glb \
  --preset fox --scale auto \
  --bone-pos head=0,0.95,0.55 \
  -o lobo-rigged.glb
aigametools animation create lobo-rigged.glb \
  --catalog fox/walk,fox/run --root-motion \
  -o lobo-animado.glb
```
