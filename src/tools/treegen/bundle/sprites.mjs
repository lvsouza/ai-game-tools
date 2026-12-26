// Headless sprite sheet export adapted from ProcThreeTree editor/sprites
// (capture/layout/sheet/engines, MIT SamG-Coder). Runs in Node with a real
// WebGL2 renderer (headless-gl) and writes files through the caller's sink.
import * as T from 'three'
import { zipSync, strToU8 } from 'fflate'
import { encodePNG } from './shim.mjs'
import { spriteCapture } from './sprite-capture.mjs'
import { spriteLayout, fitSprite } from './.upstream/v2.22.0/editor/sprites/layout.js'
import { spriteName, engineFiles, frameName } from './.upstream/v2.22.0/editor/sprites/engines.js'

const effectRows = [
  ['Season', ['Spring', 'Summer', 'Autumn', 'Winter']],
  ['Environment', ['Rain', 'Snow', 'Mist', 'Moss']],
  ['Damage', ['Drought', 'Insects', 'Storm', 'Fire']],
]

const zeroEffects = () => effectRows.map(([, names]) => names.map(() => 0))

function number(value, fallback) {
  return value === undefined || value === null || value === '' ? fallback : Number(value)
}

function bool(value, fallback) {
  if (value === undefined || value === null || value === '') return fallback
  return value === true || value === 'true' || value === 1 || value === '1'
}

export function normalizeWind(value, fallback = 0) {
  const raw = value && typeof value === 'object' && !Array.isArray(value) ? value : {}
  const strength =
    value === undefined || value === null
      ? fallback
      : typeof value === 'number'
        ? value
        : number(raw.strength, fallback)
  const out = {
    strength,
    flutter: number(raw.flutter, 1),
    flutterHz: number(raw.flutterHz ?? raw.flutter_hz, 0),
    speed: number(raw.speed, 1),
    direction: number(raw.direction, 0),
  }
  if (![out.strength, out.flutter, out.flutterHz, out.speed, out.direction].every(Number.isFinite))
    throw TypeError('Invalid wind settings')
  return out
}

function normalizeEffects(value) {
  if (value === undefined || value === null) return zeroEffects()
  if (!Array.isArray(value) || value.length !== 3)
    throw TypeError('effects must be a 3x4 matrix (one row per effect group)')
  return value.map((row, i) => {
    if (!Array.isArray(row)) throw TypeError('Invalid effects row ' + i)
    const width = effectRows[i][1].length
    if (row.length !== width) throw TypeError(`effects row ${i} must have ${width} values`)
    const parsed = row.map((v) => Number(v))
    if (!parsed.every((v) => Number.isFinite(v) && v >= 0 && v <= 1))
      throw TypeError('effects values must be between 0 and 1')
    return parsed
  })
}

export function buildSpriteOptions(raw = {}, tree) {
  const target = String(raw.target || 'generic').toLowerCase()
  if (!['generic', 'rpg', 'godot', 'gamemaker', 'phaser', 'unity', 'sequence'].includes(target))
    throw Error('Unknown sprite target: ' + target)
  let mode = String(raw.mode || (target === 'rpg' ? 'loop' : 'sprite')).toLowerCase()
  if (!['sprite', 'loop', 'views'].includes(mode)) throw Error('Unknown sprite mode: ' + mode)
  if (target === 'rpg') mode = 'loop'
  const count =
    target === 'rpg' ? 3 : number(raw.count, mode === 'sprite' ? 1 : 16)
  const widthRaw = raw.frame_width ?? raw.frameWidth ?? raw.width ?? raw.size
  const heightRaw = raw.frame_height ?? raw.frameHeight ?? raw.height ?? raw.size
  const frameWidth = Math.round(number(widthRaw, target === 'rpg' ? 144 : 512))
  const frameHeight = Math.round(number(heightRaw, frameWidth))
  const style = String(raw.style || 'lit').toLowerCase()
  const filter = String(raw.filter || 'area').toLowerCase()
  const pixelStep = Math.max(1, Math.round(number(raw.pixel_step ?? raw.pixelStep, 1)))
  const options = {
    target,
    mode,
    count,
    frameWidth,
    frameHeight,
    fps: number(raw.fps, target === 'rpg' ? 4 : mode === 'loop' ? 12 : 1),
    columns: number(raw.columns, 0),
    azimuth: number(raw.azimuth ?? raw.yaw, 0),
    elevation: number(raw.elevation ?? raw.tilt, 0),
    padding: number(raw.padding, 5),
    style,
    filter,
    pixelStep,
    wind: normalizeWind(raw.wind, number(raw.wind_strength, 0)),
    particles: bool(raw.particles, false),
    effects: normalizeEffects(raw.effects),
  }
  if (style === 'pixel') {
    Object.assign(options, {
      palette: String(raw.palette || 'auto'),
      colours: Math.round(number(raw.colours, 16)),
      dither: number(raw.dither, 0.28),
      outline: bool(raw.outline, false),
    })
  }
  return options
}

function blit(dst, dstWidth, src, width, height, x0, y0) {
  for (let y = 0; y < height; y++) {
    const from = y * width * 4
    const to = ((y + y0) * dstWidth + x0) * 4
    dst.set(src.subarray(from, from + width * 4), to)
  }
}

export function captureSprite(renderer, tree, options) {
  const studio = new T.Group()
  // Same studio lights used by the editor's capture path (editor/studio.js).
  const hemi = new T.HemisphereLight(0xe5f5ff, 0xffddbf, 1.59)
  const sun = new T.DirectionalLight(0xfff3d7, 3.55)
  sun.position.set(-6, 10, 5)
  studio.add(hemi, sun)
  const baker = spriteCapture(renderer, studio, tree)
  return { baker }
}

export async function renderSprites({ tree, renderer, raw = {}, name }) {
  const options = buildSpriteOptions(raw, tree)
  const layout = spriteLayout(options)
  const fit = fitSprite(tree, options)
  const stem = spriteName(String(name || raw.name || tree.name || 'tree'), options, layout)
  const target = options.target
  const event = target === 'rpg'
  const maps = bool(raw.maps, false)
  const pack = raw.pack !== false
  const emitPng = bool(raw.png, false) || !pack
  const { baker } = captureSprite(renderer, tree, options)
  try {
    const channelData = new Map()
    const files = {}
    for (const frame of layout.frames) {
      const pixels = baker.capture(options, layout, fit, frame, maps)
      for (const [channel, data] of Object.entries(pixels)) {
        if (!channelData.has(channel)) {
          channelData.set(channel, new Uint8Array(layout.width * layout.height * 4))
        }
        const sheet = channelData.get(channel)
        for (let row = 0; row < (event ? 4 : 1); row++) {
          blit(sheet, layout.width, data, frame.width, frame.height, frame.x, frame.y + row * frame.height)
        }
      }
      if (pack && (target === 'sequence' || target === 'unity')) {
        files['frames/' + frameName(frame.index) + '.png'] = encodePNG(pixels.colour, frame.width, frame.height)
      }
    }
    const images = {}
    const colour = channelData.get('colour') || new Uint8Array(layout.width * layout.height * 4)
    const colourPath = (event ? 'img/characters/' : '') + stem + '.png'
    const outFiles = []
    if (pack) {
      for (const [channel, data] of channelData.entries()) {
        const path = channel === 'colour' ? colourPath : 'maps/' + channel + '.png'
        images[channel] = path
        files[path] = encodePNG(data, layout.width, layout.height)
      }
      const effects = Object.fromEntries(
        effectRows.map(([label, names], i) => [
          label,
          Object.fromEntries(names.map((nm, j) => [nm, options.effects[i][j]])),
        ]),
      )
      const manifest = {
        version: 1,
        species: tree.name,
        recipe: tree.recipe,
        images,
        ...options,
        effects,
        ...layout,
        ...fit,
        projection:
          'Orthographic, +Z at 0 degrees, +X at 90. Coordinates in pixels from top left. Pivot relative to each cell.',
        ...(event
          ? {
              repeatRows: 4,
              playbackNote: 'RPG Maker controls timing. Frame rectangles describe the first row.',
            }
          : {}),
        channels: {
          colour: 'sRGB studio lighting with straight alpha and optional particles',
          ...(maps
            ? {
                albedo: 'sRGB base colour with surface effects and coverage alpha',
                normal: 'Linear RGB view normal x 0.5 + 0.5, right / up / towards camera',
                depth:
                  'Linear R nearest surface, G farthest surface, B material ambient occlusion. Metres towards camera = (channel / 255 - 0.5) x 2 x depthRange',
                mask: 'Linear R geometric coverage, G leaf fraction, B material roughness',
              }
            : {}),
        },
      }
      files['sprite.json'] = strToU8(JSON.stringify(manifest, null, 2))
      for (const [file, data] of Object.entries(engineFiles(stem, options, layout, fit)))
        files[file] = strToU8(data)
      const zip = zipSync(files, { level: 0 })
      outFiles.push({ name: 'model-sprites.zip', bytes: zip })
    }
    if (emitPng) {
      outFiles.push({ name: 'model-sprites.png', bytes: encodePNG(colour, layout.width, layout.height) })
    }
    return {
      files: outFiles,
      info: {
        op: 'sprites',
        target,
        mode: options.mode,
        frames: layout.frames.length,
        columns: layout.columns,
        rows: layout.rows,
        width: layout.width,
        height: layout.height,
        filename: stem,
        pack,
        png: emitPng,
        maps,
        files: outFiles.map((item) => item.name),
      },
    }
  } finally {
    baker.dispose()
  }
}

export async function renderSnapshot({ tree, renderer, raw = {} }) {
  const width = Math.round(number(raw.width, 1024))
  const height = Math.round(number(raw.height, width))
  if (width < 16 || height < 16 || width > 4096 || height > 4096)
    throw RangeError('Snapshot width/height must be 16..4096')
  const effectValue = raw.effects
  const windValue = raw.wind
  const options = buildSpriteOptions(
    {
      target: 'generic',
      mode: 'sprite',
      count: 1,
      frame_width: width,
      frame_height: height,
      columns: 1,
      fps: 1,
      azimuth: raw.azimuth ?? raw.yaw ?? 0,
      elevation: raw.elevation ?? raw.tilt ?? 0,
      padding: raw.padding ?? 5,
      style: raw.style ?? 'lit',
      filter: raw.filter ?? 'area',
      pixel_step: raw.pixel_step ?? raw.pixelStep ?? 1,
      wind: windValue ?? number(raw.wind_strength, 0),
      particles: raw.particles ?? false,
      effects: effectValue,
    },
    tree,
  )
  const layout = spriteLayout(options)
  const fit = fitSprite(tree, options)
  const { baker } = captureSprite(renderer, tree, options)
  try {
    const pixels = baker.capture(options, layout, fit, layout.frames[0], false).colour
    const background = raw.background
    let data = pixels
    if (background !== undefined && background !== null && background !== '' && background !== 'transparent') {
      data = new Uint8Array(pixels)
      let rgba = [0, 0, 0, 255]
      if (typeof background === 'string' && /^#[0-9a-f]{6}$/i.test(background)) {
        rgba = [
          parseInt(background.slice(1, 3), 16),
          parseInt(background.slice(3, 5), 16),
          parseInt(background.slice(5, 7), 16),
          255,
        ]
      } else if (Array.isArray(background) && background.length >= 3) {
        rgba = [Number(background[0]) || 0, Number(background[1]) || 0, Number(background[2]) || 0, 255]
      }
      for (let i = 0; i < data.length; i += 4) {
        const a = data[i + 3] / 255
        data[i] = Math.round(data[i] * a + rgba[0] * (1 - a))
        data[i + 1] = Math.round(data[i + 1] * a + rgba[1] * (1 - a))
        data[i + 2] = Math.round(data[i + 2] * a + rgba[2] * (1 - a))
        data[i + 3] = 255
      }
    }
    return {
      files: [{ name: 'model-snapshot.png', bytes: encodePNG(data, width, height) }],
      info: { op: 'snapshot', file: 'model-snapshot.png', width, height, style: options.style },
    }
  } finally {
    baker.dispose()
  }
}
