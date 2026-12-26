import * as T from 'three'
import { ThreeJSTreeGen } from './.upstream/v2.22.0/src/tree.js'
import { effectLayer } from './effects.mjs'
import { aim } from './.upstream/v2.22.0/editor/sprites/layout.js'
import { resolveColour, resolveMaps } from './.upstream/v2.22.0/editor/sprites/pixels.js'
import { expandBlocks } from './.upstream/v2.22.0/editor/sprites/styles.js'

// Reuse the active material's bark, cutout, effect and wind shader hooks.
// Reverse clip depth for the far surface to keep exactly the same XY samples.
function mapMaterial(source, leaf, reverse) {
  const mat = source.clone()
  mat.transparent = false
  mat.depthWrite = true
  mat.blending = T.NoBlending
  mat.customProgramCacheKey = () => source.customProgramCacheKey() + '-sprite-' + leaf
  mat.onBeforeCompile = (shader, renderer) => {
    source.onBeforeCompile(shader, renderer)
    shader.uniforms.spriteReverse = reverse
    shader.vertexShader =
      'uniform bool spriteReverse;\n' +
      shader.vertexShader.replace(
        '#include <project_vertex>',
        '#include <project_vertex>\nif(spriteReverse)gl_Position.z=-gl_Position.z;',
      )
    const ao = shader.fragmentShader.includes('vec4 barkPacked')
      ? 'barkPacked.r'
      : 'texture2D(aoMap,vAoMapUv).r'
    shader.fragmentShader =
      `
      layout(location=1) out vec4 normalDepth;
      layout(location=2) out vec4 surfaceInfo;
      uniform bool spriteReverse;
    ` +
      shader.fragmentShader.replace(
        '#include <opaque_fragment>',
        `
      gl_FragColor=vec4(sRGBTransferOETF(vec4(max(diffuseColor.rgb,vec3(0.)),1.)).rgb,1.);
      normalDepth=vec4(normalize(normal)*.5+.5,spriteReverse?gl_FragCoord.z:1.-gl_FragCoord.z);
      surfaceInfo=vec4(${leaf ? '1.' : '0.'},roughnessFactor,${ao},1.);
      return;
    `,
      )
  }
  return mat
}

export function spriteCapture(renderer, studio, source) {
  // Separate meshes and uniforms keep preview time, visibility, material swaps
  // and the shadow map independent from the editor. The source owns the buffers.
  const tree = new ThreeJSTreeGen(source.recipe, {
    ...source.maps,
    geometry: {
      wood: source.children[0].geometry,
      foliage: source.children[1].geometry,
      leaves: source.stats.leaves,
      bounds: source.bounds,
    },
  })
  const scene = new T.Scene()
  const lights = studio.children.filter((o) => o.isLight).map((light) => light.clone())
  for (const l of lights) if (l.target) scene.add(l.target)
  scene.add(tree, ...lights)
  const camera = new T.OrthographicCamera()
  const fx = effectLayer()
  fx.bind(tree, tree)
  // Particles are part of the lit PNG. The studio floor, sky and grid are not.
  fx.particles.children[0].visible = false
  scene.add(fx.particles)
  const reverse = { value: false },
    variants = new Map()
  let colour, gbuffer, scratch
  function read(target, index = 0) {
    const { width, height } = target
    const bytes = new Uint8Array(width * height * 4)
    renderer.readRenderTargetPixels(target, 0, 0, width, height, bytes, 0, index)
    return bytes
  }
  function maps(w, h, ss) {
    gbuffer ??= new T.WebGLRenderTarget(w * ss, h * ss, { count: 3 })
    gbuffer.setSize(w * ss, h * ss)
    const originals = tree.children.map((m) => m.material)
    fx.particles.visible = false
    renderer.shadowMap.needsUpdate = false
    renderer.setRenderTarget(gbuffer)
    try {
      for (const mesh of tree.children) {
        const m = mesh.material
        if (!variants.has(m)) variants.set(m, mapMaterial(m, mesh.name === 'leaf', reverse))
        mesh.material = variants.get(m)
      }
      reverse.value = false
      renderer.render(scene, camera)
      const albedo = read(gbuffer),
        normal = read(gbuffer, 1),
        surface = read(gbuffer, 2)
      reverse.value = true
      renderer.render(scene, camera)
      return resolveMaps(albedo, normal, surface, read(gbuffer, 1), w, h, ss)
    } finally {
      tree.children.forEach((mesh, i) => {
        mesh.material = originals[i]
      })
    }
  }
  function capture(opts, layout, fit, frame, withMaps = false) {
    const { wind, effects } = opts
    const scale = opts.pixelStep
    const w = frame.width / scale,
      h = frame.height / scale
    const longest = Math.max(w, h)
    const limit = Math.min(4096, renderer.capabilities.maxTextureSize)
    const ss = Math.min(longest <= 192 ? 4 : 2, Math.floor(limit / longest))
    const width = w * ss,
      height = h * ss
    if (!ss) throw Error('The selected frame exceeds the GPU texture limit.')
    aim(camera, frame, fit)
    const duration = layout.duration
    const phase = duration ? frame.time / duration : 0
    tree.updateWind(frame.time, wind.strength, { ...wind, loopSeconds: duration })
    const enabled = effects.some((row) => row.some(Boolean))
    fx.groups.forEach((group, i) => group.value.fromArray(effects[i]))
    fx.uniforms.fxCycle.value.set(phase, duration)
    fx.uniforms.fxTime.value =
      2 + Math.sin(phase * 2 * Math.PI) * Math.min(0.65, duration / (2 * Math.PI))
    fx.particles.visible = enabled && opts.particles
    const target = renderer.getRenderTarget(),
      face = renderer.getActiveCubeFace(),
      level = renderer.getActiveMipmapLevel()
    const clear = renderer.getClearColor(new T.Color()),
      alpha = renderer.getClearAlpha()
    const auto = renderer.autoClear,
      shadow = renderer.shadowMap.needsUpdate,
      shadowAuto = renderer.shadowMap.autoUpdate
    const render = () => {
      colour ??= new T.WebGLRenderTarget(width, height, { colorSpace: T.SRGBColorSpace })
      colour.setSize(width, height)
      renderer.setRenderTarget(colour)
      renderer.render(scene, camera)
      if (scratch?.length !== width * height * 4) scratch = new Uint8Array(width * height * 4)
      renderer.readRenderTargetPixels(colour, 0, 0, width, height, scratch)
      const pixels = { colour: resolveColour(scratch, w, h, ss, opts) }
      if (withMaps) Object.assign(pixels, maps(w, h, Math.min(ss, Math.floor(2048 / longest))))
      for (const key of Object.keys(pixels)) pixels[key] = expandBlocks(pixels[key], w, h, scale)
      return pixels
    }
    try {
      renderer.autoClear = true
      renderer.setClearColor(0, 0)
      renderer.shadowMap.autoUpdate = false
      renderer.shadowMap.needsUpdate = true
      return enabled ? fx.materials.draw(tree, render) : render()
    } finally {
      renderer.setRenderTarget(target, face, level)
      renderer.setClearColor(clear, alpha)
      renderer.autoClear = auto
      renderer.shadowMap.autoUpdate = shadowAuto
      renderer.shadowMap.needsUpdate = shadow
    }
  }
  function dispose() {
    fx.dispose()
    for (const m of variants.values()) m.dispose()
    for (const light of lights) light.shadow?.dispose()
    for (const mesh of tree.children) {
      mesh.material.dispose()
      mesh.customDepthMaterial?.dispose()
      mesh.customDistanceMaterial?.dispose()
    }
    colour?.dispose()
    gbuffer?.dispose()
  }
  return { capture, dispose }
}
