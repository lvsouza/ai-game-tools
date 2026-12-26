// Node host for the TreeGen runtime. Reads a spec from stdin (or serves CLI
// RPC modes), runs the requested exports and writes files into --job-dir.
import fs from 'node:fs'
import path from 'node:path'
import * as ops from './ops.mjs'
import { installShim } from './shim.mjs'

installShim()

function arg(name) {
  const index = process.argv.indexOf(name)
  if (index < 0) return undefined
  const value = process.argv[index + 1]
  return value === undefined || value.startsWith('--') ? '' : value
}

function has(name) {
  return process.argv.includes(name)
}

function safeName(name) {
  return /^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(String(name || ''))
}

async function runJob(jobDir, spec) {
  fs.mkdirSync(jobDir, { recursive: true })
  const created = []
  ops.setFileSink((name, bytes) => {
    if (!safeName(name)) throw Error('Unsafe output name: ' + name)
    const target = path.join(jobDir, name)
    fs.writeFileSync(target, bytes)
    created.push(target)
  })
  try {
    return await ops.run(spec)
  } catch (error) {
    for (const target of created) {
      try {
        fs.rmSync(target, { force: true })
      } catch {}
    }
    throw error
  }
}

async function main() {
  if (has('--build-data')) {
    const out = arg('--build-data')
    if (!out) throw Error('--build-data requires an output directory')
    fs.mkdirSync(out, { recursive: true })
    const catalog = ops.catalog({ scope: 'all' })
    const schema = ops.schema()
    const presets = ops.allPresets()
    fs.writeFileSync(path.join(out, 'catalog.json'), JSON.stringify(catalog))
    fs.writeFileSync(path.join(out, 'schema.json'), JSON.stringify(schema))
    fs.writeFileSync(path.join(out, 'presets.json'), JSON.stringify(presets))
    console.log(
      JSON.stringify({
        ok: true,
        build_data: { catalog: catalog.length, presets: Object.keys(presets).length, files: ['catalog.json', 'schema.json', 'presets.json'] },
      }),
    )
    return
  }
  if (has('--schema')) {
    const species = arg('--schema')
    console.log(JSON.stringify(ops.schema(species || undefined), null, 1))
    return
  }
  if (has('--catalog')) {
    const raw = arg('--catalog')
    let query = {}
    if (raw) query = JSON.parse(raw)
    console.log(JSON.stringify(ops.catalog(query), null, 1))
    return
  }
  if (has('--preset')) {
    const species = arg('--preset')
    if (!species) throw Error('--preset requires a species')
    console.log(JSON.stringify(ops.preset(species), null, 1))
    return
  }
  if (has('--smoke')) {
    const out = arg('--smoke')
    if (!out) throw Error('--smoke requires a directory')
    const spec = {
      recipe: { species: 'Blue Fescue', seed: 1, height: 0.5, resolution: 128, barkResolution: 0 },
      exports: has('--cpu-only') ? ['engine'] : ['glb', 'engine', 'atlas', 'snapshot'],
      options: has('--cpu-only')
        ? { engine: { profile: 'mobile', count: 1, collision: 'none' } }
        : {
            engine: { profile: 'mobile', count: 1, collision: 'none' },
            atlas: { system: 'depth', grid: 3, tile: 32, supersample: 1 },
            snapshot: { width: 64, height: 64 },
          },
    }
    const summary = await runJob(out, spec)
    console.log(
      JSON.stringify({
        ok: true,
        smoke: summary.species,
        renderer: summary.renderer,
        exports: summary.exports.map((item) => item.op),
      }),
    )
    return
  }
  const jobDir = arg('--job-dir')
  if (!jobDir) throw Error('--job-dir is required')
  const spec = JSON.parse(fs.readFileSync(0, 'utf8') || '{}')
  const summary = await runJob(jobDir, spec)
  console.log(JSON.stringify(summary))
}

main().catch((error) => {
  console.error('treegen: ' + (error?.message || String(error)))
  process.exitCode = 1
})
