// TGE1 (.treegen) and PTT1 writers adapted from ProcThreeTree
// editor/engine-pack.js (MIT, SamG-Coder) to run without the browser editor.
// The generator itself is imported unmodified from the upstream checkout.
import { strToU8, zlibSync } from 'fflate'
import { createMeshLOD, createTreeColliders, planTreeLODs } from './.upstream/v2.22.0/src/index.js'
import { isRigid } from './.upstream/v2.22.0/src/nature/catalog.js'
import { visibleGeometry } from './.upstream/v2.22.0/editor/model-export.js'

function join(chunks) {
  const out = new Uint8Array(chunks.reduce((size, chunk) => size + chunk.byteLength, 0))
  let offset = 0
  for (const a of chunks) {
    out.set(new Uint8Array(a.buffer, a.byteOffset, a.byteLength), offset)
    offset += a.byteLength
  }
  return out
}

function pack(magic, header, chunks) {
  const json = strToU8(JSON.stringify(header))
  const prefix = new Uint8Array(8)
  prefix.set(strToU8(magic))
  new DataView(prefix.buffer).setUint32(4, json.byteLength, true)
  return join([prefix, json, ...chunks])
}

function maps(material, chunks) {
  return [material.map, material.normalMap, material.roughnessMap].map((texture) => {
    const { data, width, height } = texture.image
    if (texture.flipY || data.byteLength !== width * height * 4) throw Error('Expected RGBA8 texture')
    chunks.push(data)
    return { width, height }
  })
}

function part(mesh, chunks, includeWind) {
  const geometry = visibleGeometry(mesh.geometry)
  const n = geometry.attributes.position.count
  for (const key of ['position', 'normal', 'color', 'uv']) {
    const { array, normalized } = geometry.attributes[key]
    if (!(array instanceof Float32Array) || normalized) throw Error('Expected float ' + key)
    chunks.push(array)
  }
  if (includeWind) {
    const wind = geometry.attributes.wind
    if (wind && (!wind.normalized || wind.array.byteLength !== n * 4))
      throw Error('Expected packed leaf wind')
    chunks.push(wind?.array ?? new Uint8Array(n * 4))
  }
  chunks.push(new Uint32Array(geometry.index.array))
  return { name: mesh.name, n, i: geometry.index.count }
}

export function ptt(model, profile = 'balanced') {
  const chunks = []
  const parts = []
  for (const mesh of model.children) {
    if (!mesh.geometry.index.count) continue
    const p = part(mesh, chunks, false)
    if (p.n >= 2000000 || p.i >= 10000000) throw Error('Choose a smaller mesh for PTT1')
    p.maps = maps(mesh.material, chunks).map(({ width, height }) => [width, height])
    parts.push(p)
  }
  return pack('PTT1', { recipe: model.recipe, profile, parts, stats: model.stats }, [
    zlibSync(join(chunks), { level: 3 }),
  ])
}

export function enginePack(tree, options = {}, wind = {}) {
  const nanite = options.nanite === true
  const cutout = options.cutout === true
  const plan = planTreeLODs(tree, nanite ? { profile: 'full', count: 1, system: 'none' } : options)
  const chunks = [],
    materials = [],
    levels = []
  for (const mesh of tree.children) {
    if (!mesh.geometry.index.count) continue
    materials.push({
      name: mesh.name,
      maps: maps(mesh.material, chunks),
      opacity: cutout && mesh.name === 'leaf' ? 1 : mesh.material.opacity,
    })
  }
  for (const level of plan.levels) {
    if (level.impostor) break
    const model = level.factor === 1 ? tree : createMeshLOD(tree, level.factor)
    try {
      const parts = model.children
        .filter((m) => m.geometry.index.count)
        .map((m) => part(m, chunks, true))
      levels.push({ below: (level.below ?? 100) / 100, parts })
    } finally {
      if (model !== tree) model.dispose()
    }
  }
  const rigid = isRigid(tree.recipe)
  const header = {
    recipe: cutout ? { ...tree.recipe, leafOpacity: 1 } : tree.recipe,
    nanite,
    profile: plan.profile,
    height: Math.max(0.001, tree.bounds.max.y - tree.bounds.min.y),
    wind: { strength: 0.78, direction: 0, flutter: 1, flutterHz: 0, speed: 1, ...wind, rigid },
    capsules: createTreeColliders(tree, options.collision ?? 'none')?.capsules ?? [],
    materials,
    levels,
  }
  return pack('TGE1', header, chunks)
}
