# Créditos, proveniência e licenças

AIGameTools é uma camada de integração/empacotamento. Todo o crédito pelas
ferramentas, modelos e bibliotecas é dos respectivos autores. Os componentes
abaixo são obtidos de repositórios públicos, com versões fixadas por commit
quando aplicável. Consulte o `LICENSE`/`LICENSES` de cada projeto para os termos
exatos; os arquivos de licença dos componentes vendorizados são mantidos junto
ao código.

Este projeto não é afiliado aos autores dos componentes listados. Marcas e nomes
pertencem aos seus respectivos donos.

## Ferramentas e runtimes

| Componente | Autores | Fonte | Versão/commit | Uso |
|---|---|---|---|---|
| ACE-Step 1.5 | ACE Music | https://github.com/ACE-Music/ACE-Step-1.5 | `ca1e85fe9430179831e6bc6be790c332190a3866` | geração de música |
| MOSS-TTS / MOSS SoundEffect v2 | OpenMOSS | https://github.com/OpenMOSS/MOSS-TTS | `6d24d68d3cb785c9ce8b627e18e1ae83c162c7f0` | efeitos sonoros |
| SkinTokens | VAST-AI-Research | https://github.com/VAST-AI-Research/SkinTokens | `273b691d35989d71cd17ff2895fdc735097b92d1` | rigging de malhas |
| TRELLIS.2 (consumer fork) | Microsoft / 4lbi3 | https://github.com/4lbi3/trellis2-consumer | `577fb7c8f57be2202d149188059ed5f76610f1a9` | imagem → 3D |
| Blender (headless, 4.5 LTS) | Blender Foundation | https://www.blender.org | `4.5.9` | limpeza/watertight e LODs |
| stable-diffusion.cpp | leejet | https://github.com/leejet/stable-diffusion.cpp | `da1c031c0b1b0d3c4ee1a8fdfaa124be8eb8c723` | inferência FLUX |
| Piper | rhasspy | https://github.com/rhasspy/piper | release `2023.11.14-2` | síntese de fala |
| piper-voices | rhasspy | https://huggingface.co/rhasspy/piper-voices | — | vozes ONNX |
| llama.cpp | ggml-org | https://github.com/ggml-org/llama.cpp | release `b11556` | runtime CPU da IA local (MIT) |

### Blender (GPL-3.0)

O runtime `meshtools` embute o Blender 4.5 LTS oficial. O Blender é distribuído
sob **GPL-3.0**; os scripts em `src/tools/mesh-tools/appimage/scripts/` usam a
API Python (`bpy`) e são disponibilizados sob **GPL-3.0-or-later** para manter a
compatibilidade. O conteúdo gerado pelos scripts (GLBs, relatórios, normal maps)
não é afetado pela licença do Blender.

## Toolchain baixado em tempo de execução

Quando o host não tem Python 3.10+, o AppImage baixa um CPython portátil do
[python-build-standalone](https://github.com/astral-sh/python-build-standalone)
(MPL-2.0). As receitas usam [`uv`](https://github.com/astral-sh/uv) (Astral,
Apache-2.0/MIT) e, em hosts sem root, [`micromamba`](https://github.com/mamba-org/micromamba-releases)
(BSD-3-Clause) com pacotes do conda-forge (cada pacote mantém sua licença) para
vendorizar bibliotecas nativas em `$AIGAMETOOLS_DATA_DIR`. PyTorch
(BSD-3-Clause) e os demais wheels seguem as licenças dos seus projetos,
incluindo as bibliotecas CUDA da NVIDIA (EULA da NVIDIA) quando aplicável.

## Pesos e modelos

Os pesos são baixados dos repositórios abaixo e não são versionados. Cada
modelo é distribuído sob a licença indicada em seu próprio repositório.

- ACE-Step: `ACE-Step/Ace-Step1.5`, `ACE-Step/acestep-v15-base`,
  `ACE-Step/acestep-5Hz-lm-0.6B`
- MOSS: `OpenMOSS-Team/MOSS-SoundEffect-v2.0`
- SkinTokens: `VAST-AI/SkinTokens`, `Qwen/Qwen3-0.6B`
- TRELLIS.2: `microsoft/TRELLIS.2-4B`, `microsoft/TRELLIS-image-large`,
  `ZhengPeng7/BiRefNet`, `facebook/dinov3-vitl16-pretrain-lvd1689m`
  (espelho público `camenduru/dinov3-vitl16-pretrain-lvd1689m`)
- FLUX.2 Klein: `leejet/FLUX.2-klein-4B-GGUF`,
  `leejet/FLUX.2-klein-base-4B-GGUF`, `unsloth/Qwen3-4B-GGUF`,
  `Comfy-Org/flux2-dev`
- IA local (opcional, prompts e nomeação): `prism-ml/Ternary-Bonsai-2-2B-gguf`
  (`Ternary-Bonsai-2-2B-Q2_0.gguf`) — **Apache-2.0**, derivado de
  `Qwen/Qwen3.5-2B` (Apache-2.0). O runtime `localai` usa `llama.cpp` release
  `b11556` (MIT). Os textos de licença/aviso do modelo e do llama.cpp são
  empacotados em `usr/share/doc/localai/` no runtime e o `NOTICE.txt` do modelo
  pede atribuição opcional: “Created using Bonsai by Prism ML.”.

## Ferramentas de build e empacotamento

- AppImage / appimagetool — https://github.com/AppImage/appimage.github.io
- uv — Astral — https://github.com/astral-sh/uv
- python-build-standalone — https://github.com/astral-sh/python-build-standalone
- AMD ROCm (`rocm[libraries,devel,device]`, wheels `rocm/whl-next`)
- Imagens base Ubuntu 24.04 e Python 3.10/3.12 oficiais
- PyTorch, torchvision, transformers, diffusers, Hugging Face Hub e demais
  dependências Python instaladas a partir dos requisitos fixados de cada projeto

## Código vendorizado

Dois diretórios foram originalmente clonados com histórico git próprio. Para
manter o repositório autocontido e evitar gitlinks quebrados em clones novos, os
`.git` aninhados foram removidos e as árvores foram vendorizadas. A proveniência
está em [`build/vendor-commits.txt`](build/vendor-commits.txt):

- `src/tools/piper-tts` — histórico local de desenvolvimento (sem remote).
- `src/tools/skin-tokens/app` — upstream `VAST-AI-Research/SkinTokens`
  (mantém `app/LICENSE`).

## Catálogo de animações da UI (Mesh2Motion)

As abas **Animação** e **Rig manual** embutem assets do projeto Mesh2Motion e
adaptam partes do seu solver/editor de rig (código MIT) para rodar no browser.

| Componente | Autores | Fonte | Versão/commit | Licença |
|---|---|---|---|---|
| Animações (GLB) do catálogo | Scott Petrovic / Mesh2Motion | https://github.com/Mesh2Motion/mesh2motion-app | `342da14956893dab0d2a4687588c2ce09f423e01` | CC0 1.0 |
| Presets de esqueleto (GLB) e imagens de referência | Scott Petrovic / Mesh2Motion | https://github.com/Mesh2Motion/mesh2motion-app | `342da14956893dab0d2a4687588c2ce09f423e01` | CC0 1.0 |
| Solver de skinning, weight painting e helpers de edição de rig (adaptados) | Scott Petrovic / Mesh2Motion | https://github.com/Mesh2Motion/mesh2motion-app | `342da14956893dab0d2a4687588c2ce09f423e01` | MIT |

- Fonte dos arquivos: `static/assets/<rig>/animations/*.glb` do commit acima,
  vendorizados em `src/ui/web/public/animation-catalog/` com `catalog.json`,
  thumbnails SVG (gerados a partir do esqueleto) e `LICENSE-CC0.MD`.
- **Não** incluímos `static/test-files/` (contém rigs Mixamo de teste, fora do
  acervo CC0) nem modelos/variantes do Mesh2Motion.
- Script de vendorização das animações: `build/vendor-mesh2motion-animations.py`;
  os thumbnails usam o `GLTFLoader`/`MeshoptDecoder` do three.js (MIT) via
  `src/ui/web/scripts/render-mesh2motion-thumbs.mjs`.
- Presets de rig: `build/vendor-mesh2motion-rig-presets.py` baixa
  `static/assets/<rig>/skeleton.glb` e `static/rig-reference/<rig>.png` para
  `src/ui/web/public/rig-presets/`.
- Código adaptado (MIT): `src/ui/web/src/rig/skinning/`,
  `src/ui/web/src/rig/weight-painting/` e
  `src/ui/web/src/rig/IndependentBoneMovement.ts`, originalmente em
  `src/lib/solvers/`, `src/lib/processes/weight-painting/` e
  `src/lib/processes/edit-skeleton/` do Mesh2Motion. Foram feitos ajustes de
  integração, correção de espaço de coordenadas e adaptação para React/TypeScript.
