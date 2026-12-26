// WebGL2 renderer lifecycle and single-tree bake operations for the Node host.
// Uses headless-gl v10 (ANGLE/SwiftShader or Mesa GLES) so the upstream
// TreeGen engine code runs without a browser process.
import * as T from 'three'
import { createRequire } from 'node:module'
import { existsSync } from 'node:fs'
import { atlasFiles } from './exports.mjs'
import { bakeImpostor, atlasInfo } from './.upstream/v2.22.0/src/impostor.js'
import { paintSurface } from './.upstream/v2.22.0/editor/paint/projection.js'
import { renderSprites, renderSnapshot, normalizeWind } from './sprites.mjs'

const require = createRequire(import.meta.url)

function backendOrder() {
  const mode = String(process.env.TREEGEN_RENDERER || 'auto').toLowerCase()
  if (mode === 'cpu' || mode === 'swiftshader') return ['swiftshader']
  if (mode === 'gpu') return ['opengles', 'opengl']
  const hasGpu = existsSync('/dev/dri')
  if (!hasGpu) return ['swiftshader']
  return ['opengles', 'opengl', 'swiftshader']
}

export function createRenderer() {
  let glmod
  try {
    glmod = require('gl')
  } catch (error) {
    throw Error(
      'headless-gl is not available in the nodejs runtime (' +
        (error?.message || error) +
        '). Reinstall the nodejs/treegen runtime.',
    )
  }
  const errors = []
  for (const backend of backendOrder()) {
    try {
      const canvas = glmod.createCanvas(64, 64, { backend })
      const context = canvas.getContext('webgl2', {
        alpha: true,
        antialias: true,
        depth: true,
        stencil: false,
        premultipliedAlpha: true,
        preserveDrawingBuffer: true,
        powerPreference: 'high-performance',
      })
      if (!context) throw Error(canvas.statusMessage || 'WebGL2 context is unavailable')
      const renderer = new T.WebGLRenderer({
        canvas,
        context,
        alpha: true,
        antialias: true,
        preserveDrawingBuffer: true,
      })
      renderer.setPixelRatio(1)
      renderer.setSize(64, 64, false)
      renderer.shadowMap.enabled = true
      renderer.shadowMap.type = T.PCFShadowMap
      const debug = context.getExtension('WEBGL_debug_renderer_info')
      const rendererString = debug
        ? String(context.getParameter(debug.UNMASKED_RENDERER_WEBGL || debug.UNMASKED_VENDOR_WEBGL) || '')
        : ''
      return {
        backend,
        renderer,
        canvas,
        context,
        rendererString,
        glmod,
        dispose() {
          try {
            renderer.dispose()
          } catch {}
          try {
            context.getExtension('STACKGL_destroy_context')?.destroy?.()
          } catch {}
        },
      }
    } catch (error) {
      errors.push(`${backend}: ${error?.message || error}`)
    }
  }
  throw Error(
    'Could not create a WebGL2 renderer with headless-gl. ' +
      (errors.length ? errors.join('; ') : 'no backend available') +
      ' (TREEGEN_RENDERER=auto|gpu|cpu)',
  )
}

function ensurePaintSurface(tree) {
  if (!tree.recipe?.paint || tree.paintSurface) return
  tree.paintSurface = paintSurface(tree)
  tree.paintSurface.load(tree.recipe.paint)
}

function rendererSummary(gl) {
  return {
    backend: gl.backend,
    renderer: gl.rendererString || null,
  }
}

export async function renderAtlas({ tree, gl, raw = {} }) {
  ensurePaintSurface(tree)
  const opts = raw && typeof raw === 'object' && !Array.isArray(raw) ? { ...raw } : {}
  atlasInfo(opts) // validate dimensions/budget before allocating GPU targets
  const atlas = bakeImpostor(gl.renderer, tree, opts)
  try {
    const zip = await atlasFiles(gl.renderer, atlas, tree.recipe)
    const info = {
      op: 'atlas',
      file: 'model-atlas.zip',
      size: atlas.size,
      grid: atlas.grid,
      tile: atlas.tile,
      views: atlas.views,
      bytes: atlas.bytes,
      radius: atlas.radius,
      center: atlas.center?.toArray?.() ?? [],
      system: atlas.system,
      settings: { ...atlas.settings },
      colourFormat: atlas.colourFormat ?? 'rgba8',
      leafMask: !!atlas.leafMask,
      renderer: rendererSummary(gl),
    }
    return { files: [{ name: 'model-atlas.zip', bytes: zip }], info }
  } finally {
    atlas.dispose?.()
  }
}

export function bakeLodAtlas({ tree, gl, cfg, extra = {} }) {
  ensurePaintSurface(tree)
  const options = { ...(extra || {}), ...(cfg || {}) }
  atlasInfo(options)
  return bakeImpostor(gl.renderer, tree, options)
}

export async function renderSpritesExport({ tree, gl, raw = {}, name }) {
  const result = await renderSprites({ tree, renderer: gl.renderer, raw, name })
  result.info.renderer = rendererSummary(gl)
  return result
}

export async function renderSnapshotExport({ tree, gl, raw = {} }) {
  const result = await renderSnapshot({ tree, renderer: gl.renderer, raw })
  result.info.renderer = rendererSummary(gl)
  return result
}

export { normalizeWind }
