// Headless TreeGen operations: full recipe control, catalog/schema discovery
// and every CPU-only upstream export (no WebGL renderer required).
import { installShim, strToBytes, bytesToStr } from './shim.mjs'
import * as T from 'three'
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js'
import { strToU8, unzipSync, zipSync } from 'fflate'
import {
  ThreeJSTreeGen,
  rules,
  limits,
  options,
  plantLimits,
  plantVariants,
  speciesCatalog,
  assetCatalog,
  findSpecies,
  findAssets,
  assetKind,
  variantRecipe,
  growthDefaults,
  growthLimits,
  growthSettings,
  simulateGrowth,
  createTreeRig,
  createWindClip,
  createTreeColliders,
  planTreeLODs,
  createMeshLOD,
  getLeafTransforms,
  foliageProfiles,
  phenologyId,
  shaderGraph,
  shaderStages,
  shaderNodes,
  shaderPresets,
  shaderGLSL,
  epiphyteDefaults,
  epiphyteLimits,
  epiphyteOptions,
  deadStubDefaults,
  deadStubLimits,
  siteLimits,
  propKinds,
  rootTypes,
  isCard,
  cardLayouts,
  plantKind,
  assetVariants,
  rockLimits,
  rockVariants,
  grassPresets,
  groundSettings,
  createGrassTile,
} from './.upstream/v2.22.0/src/index.js'
import { natureLimits, isRigid } from './.upstream/v2.22.0/src/nature/catalog.js'
import {
  generateGroundMaps,
  groundControls,
  groundRanges,
  soils as groundSoils,
} from './.upstream/v2.22.0/src/ground.js'
import { loadPaint } from './.upstream/v2.22.0/editor/paint/sheets.js'
import { textureStack } from './.upstream/v2.22.0/editor/paint/material.js'
import { resolveSpecies } from './.upstream/v2.22.0/src/plants/names.js'
import { soils as growthSoils, terrain as growthTerrain } from './.upstream/v2.22.0/src/growth-settings.js'
import { branchLimit, pointLimit } from './.upstream/v2.22.0/src/branch-sketch.js'
import {
  impostorDefaults,
  impostorLimits,
  impostorChoices,
  impostorSystems,
} from './.upstream/v2.22.0/src/impostor-settings.js'
import { wholeDay, dateOptions } from './.upstream/v2.22.0/src/phenology.js'
import { cardLimits, integers } from './.upstream/v2.22.0/src/designer.js'
import { shaderFiles, graphArchive } from './.upstream/v2.22.0/editor/shader/files.js'
import { leafDocument } from './.upstream/v2.22.0/editor/leaf-files.js'
import * as EX from './exports.mjs'
import { enginePack, ptt } from './pack.mjs'
import * as RENDER from './render.mjs'
import windSource from './wind-source.txt'

installShim()

const VERSION = 1
const MODEL_EXPORTS = ['glb', 'gltf', 'obj', 'obj_mesh', 'ptt', 'ply', 'stl', 'fbx', 'usdz', 'shader_wind']
const SUPPORTED_EXPORTS = [
  'glb', 'gltf', 'obj', 'obj_mesh', 'ptt', 'ply', 'stl', 'fbx', 'usdz', 'shader_wind',
  'lods', 'engine', 'maps', 'rig', 'shader_graph', 'leaves', 'growth', 'collision',
  'atlas', 'sprites', 'snapshot',
]
const CONDITIONAL_RECIPE_KEYS = [
  'growth', 'phenology', 'epiphytes', 'deadStubs', 'rootSite', 'branchSketch',
  'images', 'shader', 'paint', 'variant', 'prairieMesh', 'sterile', 'arching',
]
const IGNORED_PROJECT_KEYS = ['kind', 'version', 'name', 'lod']
const WIND_KEYS = ['strength', 'direction', 'flutter', 'flutterHz', 'speed']
const GROUND_EXPORTS = ['glb', 'maps', 'ground_json']
const RIGID_KINDS = new Set(['rock', 'cactus', 'succulent', 'moss', 'liverwort', 'fungus', 'debris', 'landscaping', 'lichen', 'shore', 'reef'])
const SCENERY_KINDS = new Set(['debris', 'fungus', 'landscaping', 'lichen', 'shore', 'reef'])
const CATALOG_SCOPES = ['all', 'plants', 'rocks', 'scenery']

let fileSink = null
const emitted = []

export function setFileSink(sink) {
  fileSink = sink
}

function installEmitter() {
  if (typeof fileSink !== 'function') {
    throw Error('Host file sink is not configured')
  }
}

function toBytes(data) {
  if (typeof data === 'string') return strToBytes(data)
  if (data instanceof Uint8Array) return data
  if (data instanceof ArrayBuffer) return new Uint8Array(data)
  if (ArrayBuffer.isView(data)) return new Uint8Array(data.buffer, data.byteOffset, data.byteLength)
  if (data && data.buffer instanceof ArrayBuffer)
    return new Uint8Array(data.buffer, data.byteOffset, data.byteLength)
  throw Error('Cannot convert export data to bytes')
}

function emitFile(name, data) {
  installEmitter()
  if (!name || !/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(name))
    throw Error('Unsafe output name: ' + name)
  const bytes = toBytes(data)
  fileSink(name, bytes)
  emitted.push({ name, size: bytes.length })
  return bytes.length
}

function jsonBytes(value) {
  return strToU8(JSON.stringify(value, null, 2))
}

function recipeKeysFor(species) {
  const keys = new Set(Object.keys(rules({ species })))
  for (const key of CONDITIONAL_RECIPE_KEYS) keys.add(key)
  for (const key of IGNORED_PROJECT_KEYS) keys.add(key)
  return keys
}

function validateSpecies(input) {
  if (!input || typeof input !== 'object' || Array.isArray(input))
    throw TypeError('Recipe must be a JSON object')
  if (typeof input.species !== 'string' || !input.species.trim())
    throw Error('Recipe requires a species name')
  const raw = input.species.trim()
  const resolved = resolveSpecies(raw)
  if (!Object.hasOwn(assetKind, resolved)) {
    const words = raw.split(/\s+/).filter(Boolean).slice(0, 4).join(' ')
    const matches = findAssets(words ? { search: words } : {}).slice(0, 8).map((item) => item.name)
    throw Error(
      `Unknown species "${raw}".` + (matches.length ? ' Try: ' + matches.join(', ') : ''),
    )
  }
  return resolved
}

function validateRecipe(input) {
  const resolved = validateSpecies(input)
  const allowed = recipeKeysFor(resolved)
  const unknown = Object.keys(input).filter((key) => !allowed.has(key))
  if (unknown.length)
    throw Error(
      `Unknown recipe field${unknown.length > 1 ? 's' : ''}: ${unknown.join(', ')}. ` +
        'Use aigametools.vegetation.schema(species) to list valid controls.',
    )
  for (const sourceKey of ['leafSource', 'barkSource']) {
    const value = input[sourceKey]
    if (value === undefined || value === null || value === '') continue
    const choices = options[sourceKey] || []
    if (!choices.includes(value))
      throw Error(
        `Invalid ${sourceKey} "${value}". Use "native" or one of the catalog species names ` +
          '(see aigametools.vegetation.schema().options).',
      )
  }
  if (input.paint !== undefined && input.paint !== null && input.paint !== false) {
    if (typeof input.paint !== 'object' || Array.isArray(input.paint))
      throw TypeError('paint must be an object with layers/textures')
    try {
      loadPaint(input.paint)
      loadPaint(input.paint, true)
    } catch (error) {
      throw Error('Invalid paint: ' + (error?.message || String(error)))
    }
  }
  if (input.branchSketch !== undefined && input.branchSketch !== null && input.branchSketch !== false) {
    if (typeof input.branchSketch !== 'object' || Array.isArray(input.branchSketch))
      throw TypeError('branchSketch must be an object with trunk/branches')
  }
  if (input.shader !== undefined && input.shader !== null && input.shader !== false) {
    if (typeof input.shader !== 'string' && (typeof input.shader !== 'object' || Array.isArray(input.shader)))
      throw TypeError('shader must be a preset name or graph object')
  }
  if (input.phenology !== undefined && input.phenology !== null && input.phenology !== false) {
    if (!phenologyId(resolved))
      throw Error(
        `Phenology calendar is not available for ${resolved}. ` +
          'Check aigametools.vegetation.schema(species).phenology.id before setting phenology.',
      )
    if (typeof input.phenology !== 'object' || Array.isArray(input.phenology))
      throw TypeError('phenology must be an object like {day: 180, cutback: 79}')
  }
  if (input.images !== undefined && input.images !== null && input.images !== false) {
    if (typeof input.images !== 'object' || Array.isArray(input.images))
      throw TypeError('images must be an object like {leaf: {albedo: {size, data}}}')
    const targets = ['bark', 'leaf', 'card']
    const channels = ['albedo', 'normal', 'orm', 'ao', 'roughness', 'metalness', 'height', 'opacity']
    for (const [target, maps] of Object.entries(input.images)) {
      if (!targets.includes(target))
        throw Error(`Unknown images target "${target}" (use bark, leaf or card)`)
      if (!maps || typeof maps !== 'object' || Array.isArray(maps))
        throw TypeError(`images.${target} must be an object of channels`)
      for (const channel of Object.keys(maps)) {
        if (!channels.includes(channel))
          throw Error(
            `Unknown images.${target} channel "${channel}" (use ${channels.join(', ')})`,
          )
      }
    }
  }
  return resolved
}

function cleanInput(input) {
  const source = { ...input }
  for (const key of IGNORED_PROJECT_KEYS) delete source[key]
  return source
}

export function catalog(query = {}) {
  const q = query && typeof query === 'object' ? { ...query } : {}
  if (typeof query === 'string') q.search = query
  if (q.query !== undefined) {
    q.search = q.query
    delete q.query
  }
  const scope = String(q.scope || 'all').trim().toLowerCase()
  delete q.scope
  if (!CATALOG_SCOPES.includes(scope)) {
    throw Error(
      `Unknown catalog scope "${scope}". Use one of: ${CATALOG_SCOPES.join(', ')}`,
    )
  }
  const records =
    scope === 'all'
      ? findAssets(q)
      : scope === 'plants'
        ? findSpecies(q)
        : scope === 'rocks'
          ? findAssets(q).filter((item) => item.kind === 'rock')
          : findAssets(q).filter((item) => SCENERY_KINDS.has(item.kind))
  return records.map((item) => ({
    id: item.id,
    name: item.name,
    botanicalName: item.botanicalName,
    kind: item.kind,
    isTree: item.isTree ?? item.kind === 'tree',
    type: item.type,
    variants: item.variants,
    height: item.height,
    shape: item.shape,
    barkType: item.barkType,
    regions: item.regions,
    habitats: item.habitats,
    traits: item.traits,
    tags: item.tags,
    alias: item.alias,
  }))
}

export function preset(species) {
  const resolved = validateSpecies({ species })
  const recipe = rules({ species: resolved })
  return { species: resolved, recipe }
}

export function allPresets() {
  const out = {}
  for (const item of assetCatalog) out[item.name] = rules({ species: item.name })
  return out
}

export function resolve(input) {
  validateRecipe(input)
  return rules(cleanInput(input))
}

export function schema(species) {
  let resolved = null
  let base = null
  let bySpecies = null
  if (species !== undefined && species !== null && species !== '') {
    resolved = validateSpecies({ species })
    base = rules({ species: resolved })
    bySpecies = {}
    for (const key of Object.keys(limits)) {
      const range = plantLimits(resolved, key)
      if (range) bySpecies[key] = range
    }
    for (const key of Object.keys(rockLimits)) {
      if (bySpecies[key] === undefined && rockLimits[key]) bySpecies[key] = rockLimits[key]
    }
    for (const key of Object.keys(natureLimits)) {
      if (bySpecies[key] === undefined && natureLimits[key]) bySpecies[key] = natureLimits[key]
    }
  }
  const kinds = [...new Set(Object.values(assetKind))].sort()
  const capabilities = Object.fromEntries(
    kinds.map((kind) => {
      const exports = ['glb', 'gltf', 'obj', 'obj_mesh', 'ptt', 'ply', 'stl', 'fbx', 'usdz',
        'shader_wind', 'lods', 'engine', 'maps', 'atlas', 'sprites', 'snapshot', 'collision',
        'shader_graph', 'leaves']
      if (!RIGID_KINDS.has(kind)) exports.push('rig')
      if (kind === 'tree' || kind === 'shrub') exports.push('growth')
      return [kind, exports]
    }),
  )
  return {
    version: VERSION,
    species: resolved,
    preset: base,
    limits,
    limitsBySpecies: bySpecies,
    options,
    cardLimits,
    integers: [...integers],
    variants: plantVariants,
    assetVariants,
    kinds,
    catalogScopes: CATALOG_SCOPES,
    limitsByKind: { plant: limits, nature: natureLimits, rock: rockLimits },
    capabilities,
    growth: {
      defaults: growthDefaults,
      limits: growthLimits,
      soils: growthSoils,
      terrain: growthTerrain,
    },
    phenology: {
      id: resolved ? (phenologyId(resolved) ?? null) : null,
      dayRange: [1, 365],
      cutbackDay: 79,
    },
    epiphytes: { defaults: epiphyteDefaults, limits: epiphyteLimits, options: epiphyteOptions },
    deadStubs: { defaults: deadStubDefaults, limits: deadStubLimits },
    branchSketch: { branches: branchLimit, points: pointLimit },
    rootSite: { limits: siteLimits, propKinds, rootTypes },
    impostor: { defaults: impostorDefaults, limits: impostorLimits, choices: impostorChoices, systems: impostorSystems },
    foliageProfiles: Object.keys(foliageProfiles),
    lod: {
      profiles: ['full', 'game', 'mobile'],
      count: [1, 6],
      hysteresis: [0, 30],
      formats: ['glb', 'gltf', 'obj', 'glb-scenes'],
      collision: ['none', 'trunk', 'branches'],
      defaults: { profile: 'game', count: 3, system: 'none', hysteresis: 8, collision: 'none' },
    },
    wind: { defaults: { strength: 0.78, direction: 0, flutter: 1, flutterHz: 0, speed: 1 }, keys: WIND_KEYS },
    shader: { stages: shaderStages, nodes: shaderNodes, presets: shaderPresets, mapSizes: [128, 256, 512, 1024, 2048, 4096] },
    renderer: {
      env: 'TREEGEN_RENDERER',
      modes: ['auto', 'gpu', 'cpu'],
      backends: ['opengles', 'opengl', 'swiftshader'],
      note: 'auto tries Mesa GLES (GPU) when /dev/dri exists, then SwiftShader (CPU).',
    },
    snapshot: {
      width: [16, 4096],
      height: [16, 4096],
      style: ['lit', 'pixel', 'ink', 'cel'],
      background: 'transparent or #rrggbb',
      defaults: { width: 1024, azimuth: 0, elevation: 0, padding: 5, style: 'lit', particles: false },
    },
    sprites: {
      targets: ['generic', 'rpg', 'godot', 'gamemaker', 'phaser', 'unity', 'sequence'],
      modes: ['sprite', 'loop', 'views'],
      styles: ['lit', 'pixel', 'ink', 'cel'],
      filters: ['area', 'nearest', 'bilinear', 'bicubic', 'lanczos'],
      defaults: {
        target: 'generic', mode: 'sprite', frame_width: 512, frame_height: 512,
        count: 1, columns: 0, fps: 1, azimuth: 0, elevation: 0, padding: 5,
        style: 'lit', filter: 'area', pixel_step: 1, particles: false, maps: false, pack: true,
      },
    },
    exports: SUPPORTED_EXPORTS,
    ground: {
      presets: grassPresets,
      soils: groundSoils,
      controls: groundControls,
      ranges: groundRanges,
      resolutions: [64, 128, 256, 512, 1024],
      exports: GROUND_EXPORTS,
    },
    note: 'Single-object operations and standalone ground/grass tiles. Scene Designer, forest scatter and terrain grass cover are not part of this runtime.',
  }
}

function normalizeWind(value, fallback) {
  const out = { ...fallback }
  if (value === undefined || value === null) return out
  if (typeof value !== 'object' || Array.isArray(value)) throw TypeError('wind must be an object')
  for (const [key, raw] of Object.entries(value)) {
    if (!WIND_KEYS.includes(key)) throw Error('Unknown wind option: ' + key)
    if (!Number.isFinite(raw)) throw Error('Invalid wind ' + key)
    out[key] = raw
  }
  return out
}

function lodConfig(options, defaults) {
  const raw = options.lod && typeof options.lod === 'object' ? options.lod : {}
  const cfg = { ...defaults, ...raw }
  if (options.profile !== undefined) cfg.profile = options.profile
  if (options.count !== undefined) cfg.count = options.count
  if (options.system !== undefined) cfg.system = options.system
  if (options.thresholds !== undefined) cfg.thresholds = options.thresholds
  if (options.hysteresis !== undefined) cfg.hysteresis = options.hysteresis
  if (options.collision !== undefined) cfg.collision = options.collision
  if (options.format !== undefined && options.format !== null) cfg.format = options.format
  return cfg
}

function planOptions(cfg, { strictSystem = false } = {}) {
  const out = {
    profile: cfg.profile ?? 'full',
    count: cfg.count ?? 1,
    hysteresis: cfg.hysteresis ?? 8,
  }
  if (cfg.system !== undefined) out.system = cfg.system
  else out.system = 'none'
  if (cfg.thresholds !== undefined) out.thresholds = cfg.thresholds
  if (cfg.collision !== undefined) out.collision = cfg.collision
  if (strictSystem && out.system !== 'none')
    throw Error(
      `LOD system "${out.system}" needs an impostor atlas baked with a WebGL renderer. ` +
        'Use system "none" for headless mesh LODs.',
    )
  return out
}

function modelBase(tree, cfg) {
  const plan = planTreeLODs(tree, planOptions(cfg))
  const level = plan.levels[0]
  const model = level.factor === 1 ? tree : createMeshLOD(tree, level.factor)
  return { plan, level, model }
}

function disposeModel(model, tree) {
  if (model !== tree) model.dispose()
}

function trianglesOf(geometry) {
  return geometry?.index ? geometry.index.count / 3 : 0
}

function treeStats(tree) {
  return {
    triangles: tree.stats?.triangles ?? 0,
    leaves: tree.stats?.leaves ?? 0,
    bounds: {
      min: tree.bounds?.min?.toArray?.() ?? [],
      max: tree.bounds?.max?.toArray?.() ?? [],
    },
    parts: tree.children
      .filter((mesh) => mesh.geometry?.index?.count)
      .map((mesh) => ({ name: mesh.name, triangles: trianglesOf(mesh.geometry) })),
  }
}

async function exportModel(tree, exportName, opts, summary) {
  const cfg = lodConfig(opts, { profile: 'full', count: 1, system: 'none', hysteresis: 8, collision: 'none' })
  const collisionMode = cfg.collision ?? 'none'
  const collision = createTreeColliders(tree, collisionMode)
  const { model } = modelBase(tree, cfg)
  const format = exportName === 'obj_mesh' ? 'obj' : exportName === 'shader_wind' ? 'glb' : exportName
  try {
    if (exportName === 'glb' || exportName === 'gltf') {
      const binary = exportName === 'glb'
      const data = await EX.glb(model, binary, collision)
      const name = binary ? 'model.glb' : 'model.gltf'
      emitFile(name, data)
      summary.exports.push({
        op: exportName,
        file: name,
        triangles: trianglesOf(model.children[0]?.geometry) + trianglesOf(model.children[1]?.geometry),
        collision: collisionMode,
      })
    } else if (exportName === 'obj') {
      const bytes = await EX.obj(model, collision)
      emitFile('model-obj.zip', bytes)
      summary.exports.push({ op: 'obj', file: 'model-obj.zip', collision: collisionMode })
    } else if (exportName === 'obj_mesh') {
      const bytes = EX.objMesh(model)
      emitFile('model.obj', bytes)
      summary.exports.push({ op: 'obj_mesh', file: 'model.obj' })
    } else if (exportName === 'ptt') {
      const profile = cfg.profile === 'full' ? (tree.recipe.detail ?? 'balanced') : cfg.profile
      const bytes = ptt(model, profile)
      emitFile('model.ptt', bytes)
      summary.exports.push({ op: 'ptt', file: 'model.ptt', profile })
    } else if (exportName === 'ply' || exportName === 'stl' || exportName === 'fbx' || exportName === 'usdz') {
      const bytes = await EX.meshFile(model, exportName)
      const name = 'model.' + exportName
      emitFile(name, bytes)
      summary.exports.push({ op: exportName, file: name })
    } else if (exportName === 'shader_wind') {
      const bytes = await shaderWindBundle(tree, model, opts)
      emitFile('model-shader-wind.zip', bytes)
      summary.exports.push({ op: 'shader_wind', file: 'model-shader-wind.zip' })
    } else {
      throw Error('Unsupported model export: ' + exportName)
    }
  } finally {
    disposeModel(model, tree)
  }
}

function shaderWindSettings(opts) {
  return normalizeWind(opts.shader_wind?.wind ?? opts.wind, {
    strength: 0.78,
    direction: 0,
    flutter: 1,
    flutterHz: 0,
    speed: 1,
  })
}

async function shaderWindBundle(tree, model, opts) {
  const settings = shaderWindSettings(opts)
  const modelBytes = await EX.glb(model, true, null)
  const readme = `# TreeGen shader wind

Load model.glb with Three.js GLTFLoader and a WebGLRenderer. Import wind.js
from the same folder. It uses the same installed three package as your app.

\`\`\`js
import { attachTreeWind } from './wind.js'
const { scene: tree } = await loader.loadAsync('./model.glb')
scene.add(tree)
const wind = attachTreeWind(tree, { height: ${model.parameters?.height ?? 10} })
renderer.setAnimationLoop(ms => {
  wind.update(ms / 1000, ${settings.strength}, ${JSON.stringify({ speed: settings.speed, direction: settings.direction, flutter: settings.flutter, flutterHz: settings.flutterHz })})
  renderer.render(scene, camera)
})
\`\`\`

On generated leaf meshes _WIND is a normalized four-component vertex attribute.
Keep it in mesh optimizers and importers. Direction is in degrees from +X
towards +Z. Strength and flutter range 0 to 2. Set strength to zero to restore
the rest pose.
`
  const files = {
    'model.glb': new Uint8Array(modelBytes),
    'wind.js': strToU8(windSource),
    ...shaderFiles(tree.recipe.shader),
    'README.md': strToU8(readme),
  }
  return zipSync(files, { level: 1 })
}

async function exportLods(tree, opts, summary, renderState) {
  const cfg = lodConfig(opts, {
    profile: 'game',
    count: 3,
    system: 'none',
    hysteresis: 8,
    collision: 'none',
    format: 'glb',
  })
  const system = cfg.system ?? 'none'
  if (!impostorSystems.includes(system) && system !== 'none')
    throw Error(`Unknown LOD impostor system: ${system}`)
  const optionsForBundle = planOptions(cfg, { strictSystem: system === 'none' })
  optionsForBundle.format = cfg.format ?? 'glb'
  optionsForBundle.collision = cfg.collision ?? 'none'
  const gl = system === 'none' ? null : getRenderer(renderState)
  let atlas = null
  try {
    if (gl) {
      const atlasOptions = {
        ...(opts.atlas && typeof opts.atlas === 'object' ? opts.atlas : {}),
        ...cfg,
        ...(opts.impostor && typeof opts.impostor === 'object' ? opts.impostor : {}),
        system,
      }
      atlas = RENDER.bakeLodAtlas({ tree, gl, cfg: atlasOptions })
      optionsForBundle.system = system
    }
    const zip = await EX.lodBundle(gl ? gl.renderer : null, tree, atlas, optionsForBundle)
    const files = unzipSync(zip)
    const names = []
    for (const name of Object.keys(files).sort()) {
      if (!/^[A-Za-z0-9._-]+$/.test(name)) throw Error('Unsafe bundle file name: ' + name)
      if (name === 'recipe.json') continue
      emitFile(name, files[name])
      names.push(name)
    }
    if (cfg.zip === true) {
      emitFile('model-lod.zip', zip)
      names.push('model-lod.zip')
    }
    const lodJson = JSON.parse(bytesToStr(files['lod.json']))
    summary.exports.push({
      op: 'lods',
      files: names,
      profile: lodJson.profile,
      count: lodJson.count,
      system: lodJson.system,
      thresholds: lodJson.thresholds,
      hysteresis: lodJson.hysteresis,
      levels: (lodJson.levels || []).map((level) => ({
        level: level.level,
        factor: level.factor,
        impostor: level.impostor ?? null,
        triangles: level.triangles,
        below: level.below,
      })),
      ...(gl ? { atlas: { size: atlas?.size, grid: atlas?.grid, tile: atlas?.tile, renderer: gl.rendererString } } : {}),
    })
  } finally {
    atlas?.dispose?.()
  }
}

function exportEngine(tree, opts, summary) {
  const raw = opts.engine && typeof opts.engine === 'object' ? opts.engine : {}
  const cfg = lodConfig(opts, {
    profile: raw.profile ?? 'game',
    count: raw.count ?? 3,
    hysteresis: raw.hysteresis ?? 8,
    collision: raw.collision ?? 'branches',
  })
  if (raw.profile !== undefined) cfg.profile = raw.profile
  if (raw.count !== undefined) cfg.count = raw.count
  if (raw.collision !== undefined) cfg.collision = raw.collision
  const engineOptions = {
    profile: cfg.profile,
    count: cfg.count,
    collision: cfg.collision,
    nanite: raw.nanite === true,
    cutout: raw.cutout === true,
  }
  if (raw.system !== undefined) engineOptions.system = raw.system
  else if (cfg.system !== undefined && opts.lod?.system !== undefined) engineOptions.system = cfg.system
  if (raw.thresholds !== undefined) engineOptions.thresholds = raw.thresholds
  else if (cfg.thresholds !== undefined) engineOptions.thresholds = cfg.thresholds
  if (cfg.hysteresis !== undefined) engineOptions.hysteresis = cfg.hysteresis
  const wind = normalizeWind(raw.wind ?? opts.wind, {
    strength: 0.78,
    direction: 0,
    flutter: 1,
    flutterHz: 0,
    speed: 1,
  })
  const bytes = enginePack(tree, engineOptions, wind)
  emitFile('model.treegen', bytes)
  const headerLen = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength).getUint32(4, true)
  const header = JSON.parse(bytesToStr(bytes.subarray(8, 8 + headerLen)))
  summary.exports.push({
    op: 'engine',
    file: 'model.treegen',
    bytes: bytes.length,
    profile: header.profile,
    nanite: header.nanite,
    height: header.height,
    wind: header.wind,
    capsules: header.capsules?.length ?? 0,
    materials: (header.materials || []).map((m) => ({
      name: m.name,
      maps: m.maps,
      opacity: m.opacity,
    })),
    levels: (header.levels || []).map((level, index) => ({
      index,
      below: level.below,
      parts: (level.parts || []).map((part) => ({ name: part.name, n: part.n, i: part.i })),
    })),
  })
}

async function exportMaps(tree, summary) {
  const bytes = await EX.textures(tree)
  emitFile('model-maps.zip', bytes)
  summary.exports.push({ op: 'maps', file: 'model-maps.zip', bytes: bytes.length })
}

async function exportRig(tree, opts, summary) {
  const raw = opts.rig && typeof opts.rig === 'object' ? opts.rig : {}
  const format = raw.format === 'gltf' ? 'gltf' : 'glb'
  const maxBones = raw.max_bones ?? raw.maxBones ?? 64
  const profile = raw.profile ?? 'full'
  const collisionMode = raw.collision ?? opts.lod?.collision ?? 'none'
  const rig = createTreeRig(tree, { maxBones, profile })
  try {
    const clip = raw.wind_clip === true || raw.windClip === true
    const clips = clip
      ? [createWindClip(rig, normalizeWind(raw.wind ?? opts.wind, { strength: 0.1, speed: 0.1, direction: 0 }))]
      : []
    const collision = createTreeColliders(tree, collisionMode)
    const data = await EX.glb(rig, format === 'glb', collision, clips)
    const name = format === 'glb' ? 'model-rig.glb' : 'model-rig.gltf'
    emitFile(name, data)
    summary.exports.push({
      op: 'rig',
      file: name,
      bones: rig.skeleton?.bones?.length ?? 0,
      triangles: rig.stats?.triangles ?? 0,
      animated: clips.length > 0,
      max_bones: maxBones,
      profile,
    })
  } finally {
    rig.dispose?.()
  }
}

function exportShaderGraph(recipe, summary) {
  if (!recipe.shader) throw Error('Recipe has no shader graph (set recipe.shader first)')
  const bytes = graphArchive(recipe.shader)
  emitFile('model-shader.zip', bytes)
  summary.exports.push({ op: 'shader_graph', file: 'model-shader.zip', bytes: bytes.length })
}

function exportLeaves(tree, opts, summary) {
  const cfg = lodConfig(opts, { profile: 'full', count: 1, system: 'none', hysteresis: 8 })
  cfg.system = 'none'
  const planOptionsForLeaves = planOptions(cfg, { strictSystem: true })
  const doc = leafDocument(tree, planOptionsForLeaves)
  emitFile('model-leaves.json', jsonBytes(doc))
  summary.exports.push({
    op: 'leaves',
    file: 'model-leaves.json',
    profile: doc.profile,
    levels: doc.levels.map((level) => ({
      level: level.level,
      factor: level.factor,
      leaves: level.leaves?.length ?? 0,
    })),
  })
}

function exportGrowth(tree, opts, summary) {
  const raw = opts.growth && typeof opts.growth === 'object' ? opts.growth : {}
  if (!tree.recipe.growth)
    throw Error('Recipe has no growth settings (provide growth={age, soil, water, ...})')
  const report = simulateGrowth(tree.recipe, { history: raw.history === true })
  if (!report) throw Error('Growth simulation returned no report')
  emitFile('model-growth.json', jsonBytes(report))
  summary.exports.push({
    op: 'growth',
    file: 'model-growth.json',
    age: tree.recipe.growth.age,
    height: report.height,
    mature: report.mature,
    history: Array.isArray(report.years) ? report.years.length : 0,
  })
}

function exportCollision(tree, opts, summary) {
  const mode = opts.collision ?? opts.engine?.collision ?? opts.lod?.collision ?? 'trunk'
  const collision = createTreeColliders(tree, mode)
  emitFile('model-collision.json', jsonBytes(collision))
  summary.exports.push({
    op: 'collision',
    file: 'model-collision.json',
    mode,
    capsules: collision?.capsules?.length ?? 0,
  })
}

function getRenderer(state) {
  if (!state.gl) {
    state.gl = RENDER.createRenderer()
  }
  return state.gl
}

async function exportAtlas(tree, opts, summary, renderState) {
  const gl = getRenderer(renderState)
  const raw = opts.atlas && typeof opts.atlas === 'object' ? opts.atlas : opts.impostor
  const result = await RENDER.renderAtlas({ tree, gl, raw: raw || {} })
  for (const file of result.files) emitFile(file.name, file.bytes)
  summary.exports.push({ ...result.info })
}

async function exportSprites(tree, opts, summary, renderState, name) {
  const gl = getRenderer(renderState)
  const raw = opts.sprites && typeof opts.sprites === 'object' ? opts.sprites : {}
  const result = await RENDER.renderSpritesExport({ tree, gl, raw, name })
  for (const file of result.files) emitFile(file.name, file.bytes)
  summary.exports.push(result.info)
}

async function exportSnapshot(tree, opts, summary, renderState) {
  const gl = getRenderer(renderState)
  const raw = opts.snapshot && typeof opts.snapshot === 'object' ? opts.snapshot : {}
  const result = await RENDER.renderSnapshotExport({ tree, gl, raw })
  for (const file of result.files) emitFile(file.name, file.bytes)
  summary.exports.push(result.info)
}


function groundCanvas(maps, key) {
  const source = key === 'height' ? maps.orm : maps[key]
  return EX.canvasFrom(source.image, true, key)
}

async function pngBytes(canvas) {
  const blob = await EX.png(canvas)
  return new Uint8Array(await blob.arrayBuffer())
}

async function exportGroundGlb(tile, maps) {
  const group = new T.Group()
  group.name = 'Grass tile'
  group.userData = { ...(tile.userData || {}) }
  for (const mesh of tile.children) {
    const copy = new T.Mesh(mesh.geometry, mesh.material.clone())
    copy.name = mesh.name
    const mat = copy.material
    if (mat.map && maps) {
      const albedo = new T.CanvasTexture(groundCanvas(maps, 'albedo'))
      albedo.colorSpace = maps.albedo.colorSpace
      albedo.wrapS = albedo.wrapT = T.RepeatWrapping
      const normal = new T.CanvasTexture(groundCanvas(maps, 'normal'))
      normal.wrapS = normal.wrapT = T.RepeatWrapping
      const orm = new T.CanvasTexture(groundCanvas(maps, 'orm'))
      orm.wrapS = orm.wrapT = T.RepeatWrapping
      Object.assign(mat, {
        map: albedo,
        normalMap: normal,
        roughnessMap: orm,
        metalnessMap: orm,
        aoMap: orm,
      })
    }
    group.add(copy)
  }
  const data = await new GLTFExporter().parseAsync(group, { binary: true })
  return new Uint8Array(data)
}

async function runGround(spec) {
  const raw = spec.ground && typeof spec.ground === 'object' ? spec.ground : {}
  const p = groundSettings(raw)
  const opts = spec.options && typeof spec.options === 'object' ? spec.options : {}
  const resolution = Number(opts.resolution ?? spec.resolution ?? 256)
  if (![64, 128, 256, 512, 1024].includes(resolution))
    throw RangeError('Unsupported ground resolution: ' + resolution)
  const exportsList = Array.isArray(spec.exports) && spec.exports.length ? spec.exports : GROUND_EXPORTS
  const forExport = exportsList.map((name) => String(name))
  const unknown = forExport.filter((name) => !GROUND_EXPORTS.includes(name))
  if (unknown.length)
    throw Error(`Unknown ground export(s): ${unknown.join(', ')}. Supported: ${GROUND_EXPORTS.join(', ')}`)
  const tile = createGrassTile(p, resolution)
  const maps = tile.maps || generateGroundMaps(p, resolution)
  const summary = {
    version: VERSION,
    mode: 'ground',
    preset: p.preset,
    seed: p.seed,
    resolution,
    stats: tile.stats ?? null,
    exports: [],
    files: [],
  }
  try {
    emitFile('ground.json', jsonBytes(p))
    for (const name of forExport) {
      if (name === 'glb') {
        const bytes = await exportGroundGlb(tile, maps)
        emitFile('tile.glb', bytes)
        summary.exports.push({ op: 'glb', file: 'tile.glb', bytes: bytes.length })
      } else if (name === 'maps') {
        for (const key of ['albedo', 'normal', 'orm', 'height', 'mask']) {
          const bytes = await pngBytes(groundCanvas(maps, key))
          emitFile(key + '.png', bytes)
          summary.exports.push({ op: 'maps', file: key + '.png', bytes: bytes.length })
        }
      } else if (name === 'ground_json') {
        summary.exports.push({ op: 'ground_json', file: 'ground.json' })
      }
    }
  } finally {
    tile.dispose?.()
  }
  summary.files = emitted.slice()
  emitFile('summary.json', jsonBytes(summary))
  return summary
}

export async function run(spec) {
  installEmitter()
  emitted.length = 0
  if (!spec || typeof spec !== 'object' || Array.isArray(spec)) throw TypeError('Invalid treegen spec')
  if (spec.mode === 'ground' || spec.ground) return runGround(spec)
  const input = spec.recipe ?? spec
  const exportsList = Array.isArray(spec.exports) && spec.exports.length ? spec.exports : ['glb']
  const forExport = exportsList.map((name) => String(name))
  const unknown = forExport.filter((name) => name !== 'recipe' && !SUPPORTED_EXPORTS.includes(name))
  if (unknown.length)
    throw Error(`Unknown export${unknown.length > 1 ? 's' : ''}: ${unknown.join(', ')}. Supported: ${SUPPORTED_EXPORTS.join(', ')}`)
  validateRecipe(input)
  const opts = spec.options && typeof spec.options === 'object' ? spec.options : {}
  EX.setExportCutout(opts.cutout === true || opts.engine?.cutout === true)

  const tree = new ThreeJSTreeGen(cleanInput(input))
  const paintTextures = tree.recipe.paint ? textureStack(tree) : null
  if (paintTextures) paintTextures.sync(loadPaint(tree.recipe.paint, true))
  const recipe = tree.recipe
  const recipeProject = { kind: 'treegen-plant', version: 1, ...recipe }
  emitFile('recipe.json', jsonBytes(recipeProject))
  const summary = {
    version: VERSION,
    species: recipe.species,
    seed: recipe.seed,
    height: recipe.height,
    stats: treeStats(tree),
    lod: null,
    exports: [],
    files: [],
    renderer: null,
  }
  const renderState = { gl: null }
  try {
    for (const name of forExport) {
      if (name === 'recipe') continue
      if (MODEL_EXPORTS.includes(name)) {
        await exportModel(tree, name, opts, summary)
      } else if (name === 'lods') {
        await exportLods(tree, opts, summary, renderState)
      } else if (name === 'engine') {
        exportEngine(tree, opts, summary)
      } else if (name === 'maps') {
        await exportMaps(tree, summary)
      } else if (name === 'rig') {
        await exportRig(tree, opts, summary)
      } else if (name === 'shader_graph') {
        exportShaderGraph(recipe, summary)
      } else if (name === 'leaves') {
        exportLeaves(tree, opts, summary)
      } else if (name === 'growth') {
        exportGrowth(tree, opts, summary)
      } else if (name === 'collision') {
        exportCollision(tree, opts, summary)
      } else if (name === 'atlas') {
        await exportAtlas(tree, opts, summary, renderState)
      } else if (name === 'sprites') {
        await exportSprites(tree, opts, summary, renderState)
      } else if (name === 'snapshot') {
        await exportSnapshot(tree, opts, summary, renderState)
      }
    }
  } finally {
    tree.dispose?.()
    if (renderState.gl) {
      summary.renderer = {
        backend: renderState.gl.backend,
        renderer: renderState.gl.rendererString || null,
      }
      renderState.gl.dispose()
    }
  }
  summary.files = emitted.slice()
  emitFile('summary.json', jsonBytes(summary))
  return summary
}

export const exportsList = SUPPORTED_EXPORTS
