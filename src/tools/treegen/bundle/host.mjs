// Entry point of the headless TreeGen host bundle (evaluated by QuickJS).
// Python talks to this module through globalThis.__TreeGen* functions.
import * as ops from './ops.mjs'
import { installShim } from './shim.mjs'

installShim()

function reply(fn, payload) {
  try {
    const value = fn(payload)
    return JSON.stringify({ ok: true, result: value })
  } catch (error) {
    return JSON.stringify({ ok: false, error: error?.message || String(error) })
  }
}

globalThis.__TreeGenRPC = {
  version: 1,
  catalog(json) {
    return reply((text) => ops.catalog(text ? JSON.parse(text) : {}), json || '{}')
  },
  schema(json) {
    return reply((text) => {
      const value = text ? JSON.parse(text) : {}
      return ops.schema(value?.species)
    }, json || '{}')
  },
  preset(json) {
    return reply((text) => ops.preset(JSON.parse(text).species), json || '{}')
  },
  resolve(json) {
    return reply((text) => ops.resolve(JSON.parse(text)), json || '{}')
  },
  presets() {
    return reply(() => ops.allPresets(), {})
  },
  exports() {
    return JSON.stringify({ ok: true, result: ops.exportsList })
  },
  run(specJson) {
    globalThis.__tg_done = null
    let spec
    try {
      spec = JSON.parse(specJson)
    } catch (error) {
      globalThis.__tg_done = { ok: false, error: 'Invalid spec JSON: ' + error.message }
      return
    }
    Promise.resolve()
      .then(() => ops.run(spec))
      .then(
        (result) => {
          globalThis.__tg_done = { ok: true, result }
        },
        (error) => {
          globalThis.__tg_done = {
            ok: false,
            error: error?.message ? String(error.message) : String(error),
            stack: error?.stack ? String(error.stack).split('\n').slice(0, 6).join('\n') : undefined,
          }
        },
      )
  },
}
globalThis.__TreeGenReady = true
