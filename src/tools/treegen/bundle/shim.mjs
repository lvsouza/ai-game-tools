// Minimal DOM/canvas shim for running the TreeGen exporters inside Node.
// Implements only the canvas/PNG/Blob/FileReader surface used by three.js
// exporters and the upstream editor export routines.
import { zlibSync, unzlibSync } from 'fflate'

const B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'

export function bytesToBase64(bytes) {
  let out = ''
  const n = bytes.length
  let i = 0
  for (; i + 2 < n; i += 3) {
    const v = (bytes[i] << 16) | (bytes[i + 1] << 8) | bytes[i + 2]
    out += B64[(v >> 18) & 63] + B64[(v >> 12) & 63] + B64[(v >> 6) & 63] + B64[v & 63]
  }
  if (i < n) {
    const b0 = bytes[i]
    const b1 = i + 1 < n ? bytes[i + 1] : 0
    const v = (b0 << 16) | (b1 << 8)
    out += B64[(v >> 18) & 63] + B64[(v >> 12) & 63]
    out += i + 1 < n ? B64[(v >> 6) & 63] + '=' : '=='
  }
  return out
}

export function base64ToBytes(text) {
  const clean = text.replace(/[^A-Za-z0-9+/=]/g, '')
  const len = clean.length
  const pad = clean.endsWith('==') ? 2 : clean.endsWith('=') ? 1 : 0
  const out = new Uint8Array(Math.floor((len * 3) / 4) - pad)
  let o = 0
  for (let i = 0; i < len; i += 4) {
    const a = B64.indexOf(clean[i])
    const b = B64.indexOf(clean[i + 1])
    const c = clean[i + 2] === '=' || clean[i + 2] === undefined ? 0 : B64.indexOf(clean[i + 2])
    const d = clean[i + 3] === '=' || clean[i + 3] === undefined ? 0 : B64.indexOf(clean[i + 3])
    const v = (a << 18) | (b << 12) | (c << 6) | d
    if (o < out.length) out[o++] = (v >> 16) & 255
    if (o < out.length) out[o++] = (v >> 8) & 255
    if (o < out.length) out[o++] = v & 255
  }
  return out
}

export function strToBytes(text) {
  const out = []
  for (let i = 0; i < text.length; i++) {
    let c = text.charCodeAt(i)
    if (c < 0x80) out.push(c)
    else if (c < 0x800) out.push(0xc0 | (c >> 6), 0x80 | (c & 63))
    else if (c >= 0xd800 && c <= 0xdbff && i + 1 < text.length) {
      const d = text.charCodeAt(++i)
      const cp = 0x10000 + ((c - 0xd800) << 10) + (d - 0xdc00)
      out.push(0xf0 | (cp >> 18), 0x80 | ((cp >> 12) & 63), 0x80 | ((cp >> 6) & 63), 0x80 | (cp & 63))
    } else out.push(0xe0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63))
  }
  return new Uint8Array(out)
}

export function bytesToStr(bytes) {
  let out = ''
  for (let i = 0; i < bytes.length; i++) out += String.fromCharCode(bytes[i])
  return out
}

let crcTable = null
function crc32(bytes) {
  if (!crcTable) {
    crcTable = new Uint32Array(256)
    for (let n = 0; n < 256; n++) {
      let c = n
      for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1
      crcTable[n] = c >>> 0
    }
  }
  let crc = 0xffffffff
  for (let i = 0; i < bytes.length; i++) crc = crcTable[(crc ^ bytes[i]) & 255] ^ (crc >>> 8)
  return (crc ^ 0xffffffff) >>> 0
}

function u32be(value) {
  return new Uint8Array([(value >>> 24) & 255, (value >>> 16) & 255, (value >>> 8) & 255, value & 255])
}

export function encodePNG(data, width, height) {
  const stride = width * 4
  const raw = new Uint8Array((stride + 1) * height)
  for (let y = 0; y < height; y++) {
    raw[y * (stride + 1)] = 0
    raw.set(data.subarray(y * stride, (y + 1) * stride), y * (stride + 1) + 1)
  }
  const idat = zlibSync(raw, { level: 6 })
  const ihdr = new Uint8Array(13)
  ihdr.set(u32be(width), 0)
  ihdr.set(u32be(height), 4)
  ihdr[8] = 8
  ihdr[9] = 6
  const chunk = (type, payload) => {
    const typeBytes = strToBytes(type)
    const body = new Uint8Array(typeBytes.length + payload.length)
    body.set(typeBytes, 0)
    body.set(payload, typeBytes.length)
    const out = new Uint8Array(4 + body.length + 4)
    out.set(u32be(payload.length), 0)
    out.set(body, 4)
    out.set(u32be(crc32(body)), 4 + body.length)
    return out
  }
  const ihdrChunk = chunk('IHDR', ihdr)
  const idatChunk = chunk('IDAT', idat)
  const iendChunk = chunk('IEND', new Uint8Array(0))
  const sig = new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10])
  const out = new Uint8Array(sig.length + ihdrChunk.length + idatChunk.length + iendChunk.length)
  let o = 0
  for (const part of [sig, ihdrChunk, idatChunk, iendChunk]) {
    out.set(part, o)
    o += part.length
  }
  return out
}

function parseColor(value) {
  if (typeof value !== 'string') return [0, 0, 0, 255]
  const text = value.trim().toLowerCase()
  if (text.startsWith('#')) {
    let hex = text.slice(1)
    if (hex.length === 3 || hex.length === 4) hex = hex.split('').map((c) => c + c).join('')
    if (hex.length === 6) hex += 'ff'
    if (hex.length === 8) {
      return [
        parseInt(hex.slice(0, 2), 16) & 255,
        parseInt(hex.slice(2, 4), 16) & 255,
        parseInt(hex.slice(4, 6), 16) & 255,
        parseInt(hex.slice(6, 8), 16) & 255,
      ]
    }
  }
  const m = text.match(/^rgba?\(([^)]+)\)$/)
  if (m) {
    const parts = m[1].split(',').map((part) => parseFloat(part))
    return [
      Math.max(0, Math.min(255, Math.round(parts[0] || 0))),
      Math.max(0, Math.min(255, Math.round(parts[1] || 0))),
      Math.max(0, Math.min(255, Math.round(parts[2] || 0))),
      Math.max(0, Math.min(255, Math.round((parts.length > 3 ? parts[3] : 1) * 255))),
    ]
  }
  return [0, 0, 0, 255]
}

export class ImageDataShim {
  constructor(dataOrWidth, widthOrHeight, height) {
    if (typeof dataOrWidth === 'number') {
      this.width = dataOrWidth
      this.height = widthOrHeight
      this.data = new Uint8ClampedArray(this.width * this.height * 4)
    } else {
      this.data = dataOrWidth instanceof Uint8ClampedArray ? dataOrWidth : new Uint8ClampedArray(dataOrWidth)
      this.width = widthOrHeight
      this.height = height ?? this.data.length / (4 * widthOrHeight)
    }
  }
}

class Context2D {
  constructor(canvas) {
    this.canvas = canvas
    this.fillStyle = '#000000'
    this.filter = 'none'
    this.globalAlpha = 1
    this.imageSmoothingEnabled = true
    this._m = [1, 0, 0, 1, 0, 0]
    this._stack = []
  }
  save() {
    this._stack.push(this._m.slice())
  }
  restore() {
    const m = this._stack.pop()
    if (m) this._m = m
  }
  translate(dx, dy) {
    const m = this._m
    m[4] += m[0] * dx + m[2] * dy
    m[5] += m[1] * dx + m[3] * dy
  }
  scale(sx, sy) {
    const m = this._m
    m[0] *= sx
    m[1] *= sx
    m[2] *= sy
    m[3] *= sy
  }
  rotate(angle) {
    const m = this._m
    const c = Math.cos(angle)
    const s = Math.sin(angle)
    const [a, b, c0, d] = m
    m[0] = a * c + c0 * s
    m[1] = b * c + d * s
    m[2] = -a * s + c0 * c
    m[3] = -b * s + d * c
  }
  transform(a, b, c, d, e, f) {
    const m = this._m
    const [a0, b0, c0, d0, e0, f0] = m
    m[0] = a0 * a + c0 * b
    m[1] = b0 * a + d0 * b
    m[2] = a0 * c + c0 * d
    m[3] = b0 * c + d0 * d
    m[4] = a0 * e + c0 * f + e0
    m[5] = b0 * e + d0 * f + f0
  }
  setTransform(a, b, c, d, e, f) {
    if (typeof a === 'object' && a) this._m = [a.a ?? 1, a.b ?? 0, a.c ?? 0, a.d ?? 1, a.e ?? 0, a.f ?? 0]
    else this._m = [a, b, c, d, e, f]
  }
  getTransform() {
    const [a, b, c, d, e, f] = this._m
    return { a, b, c, d, e, f }
  }
  createImageData(w, h) {
    if (typeof w === 'object' && w) return new ImageDataShim(w.width, w.height)
    return new ImageDataShim(w, h)
  }
  putImageData(image, dx, dy) {
    const cw = this.canvas.width
    const ch = this.canvas.height
    const dst = this.canvas._data
    for (let y = 0; y < image.height; y++) {
      const ty = Math.round(y + (dy || 0))
      if (ty < 0 || ty >= ch) continue
      for (let x = 0; x < image.width; x++) {
        const tx = Math.round(x + (dx || 0))
        if (tx < 0 || tx >= cw) continue
        const si = (y * image.width + x) * 4
        const di = (ty * cw + tx) * 4
        dst[di] = image.data[si]
        dst[di + 1] = image.data[si + 1]
        dst[di + 2] = image.data[si + 2]
        dst[di + 3] = image.data[si + 3]
      }
    }
  }
  getImageData(sx, sy, sw, sh) {
    const out = new Uint8ClampedArray(sw * sh * 4)
    const cw = this.canvas.width
    const ch = this.canvas.height
    const src = this.canvas._data
    for (let y = 0; y < sh; y++) {
      const ty = Math.round(y + (sy || 0))
      if (ty < 0 || ty >= ch) continue
      for (let x = 0; x < sw; x++) {
        const tx = Math.round(x + (sx || 0))
        if (tx < 0 || tx >= cw) continue
        const si = (ty * cw + tx) * 4
        const di = (y * sw + x) * 4
        out[di] = src[si]
        out[di + 1] = src[si + 1]
        out[di + 2] = src[si + 2]
        out[di + 3] = src[si + 3]
      }
    }
    return new ImageDataShim(out, sw, sh)
  }
  _sourceOf(image) {
    if (image instanceof CanvasShim) {
      return { data: image._data, width: image.width, height: image.height }
    }
    if (image instanceof ImageDataShim) return image
    if (image && image.data && image.width && image.height) return image
    throw new Error('Unsupported canvas image source')
  }
  drawImage(image, ...args) {
    const src = this._sourceOf(image)
    let sx = 0
    let sy = 0
    let sw = src.width
    let sh = src.height
    let dx = 0
    let dy = 0
    let dw = sw
    let dh = sh
    if (args.length >= 2 && args.length <= 3) {
      dx = args[0]
      dy = args[1]
    } else if (args.length >= 4 && args.length <= 5) {
      dx = args[0]
      dy = args[1]
      dw = args[2]
      dh = args[3]
    } else if (args.length >= 8) {
      ;[sx, sy, sw, sh, dx, dy, dw, dh] = args
    }
    const [a, b, c, d, e, f] = this._m
    const det = a * d - b * c || 1
    const inv = [d / det, -b / det, -c / det, a / det]
    const canvas = this.canvas
    const dst = canvas._data
    const cw = canvas.width
    const ch = canvas.height
    const x0 = Math.floor(Math.min(dx * a + dy * c + e, (dx + dw) * a + dy * c + e, dx * a + (dy + dh) * c + e, (dx + dw) * a + (dy + dh) * c + e))
    const x1 = Math.ceil(Math.max(dx * a + dy * c + e, (dx + dw) * a + dy * c + e, dx * a + (dy + dh) * c + e, (dx + dw) * a + (dy + dh) * c + e))
    const y0 = Math.floor(Math.min(dx * b + dy * d + f, (dx + dw) * b + dy * d + f, dx * b + (dy + dh) * d + f, (dx + dw) * b + (dy + dh) * d + f))
    const y1 = Math.ceil(Math.max(dx * b + dy * d + f, (dx + dw) * b + dy * d + f, dx * b + (dy + dh) * d + f, (dx + dw) * b + (dy + dh) * d + f))
    const cxs = Math.max(0, Math.floor(x0))
    const cxe = Math.min(cw, Math.ceil(x1))
    const cys = Math.max(0, Math.floor(y0))
    const cye = Math.min(ch, Math.ceil(y1))
    for (let py = cys; py < cye; py++) {
      for (let px = cxs; px < cxe; px++) {
        const tx = px + 0.5 - e
        const ty = py + 0.5 - f
        const ux = inv[0] * tx + inv[2] * ty
        const uy = inv[1] * tx + inv[3] * ty
        if (ux < dx || ux >= dx + dw || uy < dy || uy >= dy + dh) continue
        const u = (ux - dx) / dw
        const v = (uy - dy) / dh
        const sxp = Math.min(sw - 1, Math.max(0, Math.floor(sx + u * sw)))
        const syp = Math.min(sh - 1, Math.max(0, Math.floor(sy + v * sh)))
        const si = (syp * src.width + sxp) * 4
        const di = (py * cw + px) * 4
        const alpha = (src.data[si + 3] / 255) * (this.globalAlpha ?? 1)
        if (alpha >= 1) {
          dst[di] = src.data[si]
          dst[di + 1] = src.data[si + 1]
          dst[di + 2] = src.data[si + 2]
          dst[di + 3] = src.data[si + 3]
        } else if (alpha > 0) {
          dst[di] = src.data[si] * alpha + dst[di] * (1 - alpha)
          dst[di + 1] = src.data[si + 1] * alpha + dst[di + 1] * (1 - alpha)
          dst[di + 2] = src.data[si + 2] * alpha + dst[di + 2] * (1 - alpha)
          dst[di + 3] = Math.max(dst[di + 3], src.data[si + 3])
        }
      }
    }
  }
  fillRect(x, y, w, h) {
    const color = parseColor(this.fillStyle)
    const [a, b, c, d, e, f] = this._m
    const cw = this.canvas.width
    const ch = this.canvas.height
    const dst = this.canvas._data
    const corners = [
      [x, y],
      [x + w, y],
      [x, y + h],
      [x + w, y + h],
    ].map(([px, py]) => [px * a + py * c + e, px * b + py * d + f])
    const minX = Math.max(0, Math.floor(Math.min(...corners.map((p) => p[0]))))
    const maxX = Math.min(cw, Math.ceil(Math.max(...corners.map((p) => p[0]))))
    const minY = Math.max(0, Math.floor(Math.min(...corners.map((p) => p[1]))))
    const maxY = Math.min(ch, Math.ceil(Math.max(...corners.map((p) => p[1]))))
    for (let py = minY; py < maxY; py++) {
      for (let px = minX; px < maxX; px++) {
        const di = (py * cw + px) * 4
        dst[di] = color[0]
        dst[di + 1] = color[1]
        dst[di + 2] = color[2]
        dst[di + 3] = color[3]
      }
    }
  }
  clearRect(x, y, w, h) {
    const saved = this.fillStyle
    this.fillStyle = 'rgba(0,0,0,0)'
    this.fillRect(x, y, w, h)
    this.fillStyle = saved
  }
  drawFocusIfNeeded() {}
}

export class CanvasShim {
  constructor(width = 300, height = 150) {
    this._width = width
    this._height = height
    this._data = new Uint8ClampedArray(width * height * 4)
    this._ctx = null
    this.style = {}
  }
  get width() {
    return this._width
  }
  set width(value) {
    const w = Math.max(0, Math.round(Number(value) || 0))
    if (w !== this._width) {
      this._width = w
      this._data = new Uint8ClampedArray(this._width * this._height * 4)
    }
  }
  get height() {
    return this._height
  }
  set height(value) {
    const h = Math.max(0, Math.round(Number(value) || 0))
    if (h !== this._height) {
      this._height = h
      this._data = new Uint8ClampedArray(this._width * this._height * 4)
    }
  }
  getContext(kind) {
    if (kind !== '2d') throw new Error('Headless canvas only supports 2d context')
    if (!this._ctx) this._ctx = new Context2D(this)
    return this._ctx
  }
  toBlob(callback, type = 'image/png') {
    const bytes = encodePNG(this._data, this._width, this._height)
    const blob = new BlobShim([bytes], { type: 'image/png' })
    Promise.resolve().then(() => callback(blob))
  }
  toDataURL(type = 'image/png') {
    const bytes = encodePNG(this._data, this._width, this._height)
    return 'data:image/png;base64,' + bytesToBase64(bytes)
  }
  convertToBlob() {
    return Promise.resolve(new BlobShim([encodePNG(this._data, this._width, this._height)], { type: 'image/png' }))
  }
}

export class BlobShim {
  constructor(parts = [], options = {}) {
    const chunks = []
    let size = 0
    for (const part of parts) {
      let bytes
      if (part instanceof BlobShim) bytes = part._bytes()
      else if (part instanceof Uint8Array) bytes = part
      else if (part instanceof ArrayBuffer) bytes = new Uint8Array(part)
      else if (ArrayBuffer.isView(part)) bytes = new Uint8Array(part.buffer, part.byteOffset, part.byteLength)
      else if (typeof part === 'string') bytes = strToBytes(part)
      else bytes = strToBytes(String(part))
      chunks.push(bytes)
      size += bytes.length
    }
    this._parts = chunks
    this.size = size
    this.type = options.type || ''
  }
  _bytes() {
    if (this._parts.length === 1) return this._parts[0]
    const out = new Uint8Array(this.size)
    let offset = 0
    for (const part of this._parts) {
      out.set(part, offset)
      offset += part.length
    }
    this._parts = [out]
    return out
  }
  arrayBuffer() {
    const bytes = this._bytes()
    return Promise.resolve(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength))
  }
  bytes() {
    return this._bytes()
  }
  text() {
    return Promise.resolve(bytesToStr(this._bytes()))
  }
  slice(start = 0, end = this.size, type = '') {
    return new BlobShim([this._bytes().slice(start, end)], { type })
  }
}

export class FileReaderShim {
  constructor() {
    this.result = null
    this.error = null
    this.onload = null
    this.onloadend = null
    this.onerror = null
    this.readyState = 0
  }
  _finish(result) {
    Promise.resolve().then(() => {
      this.result = result
      this.readyState = 2
      try {
        if (typeof this.onload === 'function') this.onload({ target: this })
        if (typeof this.onloadend === 'function') this.onloadend({ target: this })
      } catch (error) {
        if (typeof this.onerror === 'function') this.onerror({ target: this, error })
        else throw error
      }
    })
  }
  _fail(error) {
    Promise.resolve().then(() => {
      this.error = error
      this.readyState = 2
      if (typeof this.onerror === 'function') this.onerror({ target: this, error })
      if (typeof this.onloadend === 'function') this.onloadend({ target: this })
    })
  }
  _blob(input) {
    if (input instanceof BlobShim) return input
    return new BlobShim([input])
  }
  readAsArrayBuffer(input) {
    try {
      const blob = this._blob(input)
      const bytes = blob._bytes()
      this._finish(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength))
    } catch (error) {
      this._fail(error)
    }
  }
  readAsDataURL(input) {
    try {
      const blob = this._blob(input)
      this._finish('data:' + (blob.type || 'application/octet-stream') + ';base64,' + bytesToBase64(blob._bytes()))
    } catch (error) {
      this._fail(error)
    }
  }
  readAsText(input) {
    try {
      const blob = this._blob(input)
      this._finish(bytesToStr(blob._bytes()))
    } catch (error) {
      this._fail(error)
    }
  }
}

export function installShim(global = globalThis) {
  const isNode =
    typeof process !== 'undefined' &&
    !!(process.versions && process.versions.node) &&
    typeof process.versions.bun === 'undefined'
  if (!global.console) {
    const noop = () => {}
    global.console = { log: noop, warn: noop, error: noop, info: noop, debug: noop }
  }
  if (!global.btoa) {
    global.btoa = (text) => {
      const bytes = new Uint8Array(text.length)
      for (let i = 0; i < text.length; i++) bytes[i] = text.charCodeAt(i) & 255
      return bytesToBase64(bytes)
    }
  }
  if (!global.atob) {
    global.atob = (text) => {
      const bytes = base64ToBytes(text)
      let out = ''
      for (let i = 0; i < bytes.length; i++) out += String.fromCharCode(bytes[i])
      return out
    }
  }
  if (!global.TextEncoder) {
    global.TextEncoder = class TextEncoder {
      constructor() {
        this.encoding = 'utf-8'
      }
      encode(text = '') {
        return strToBytes(String(text))
      }
    }
  }
  if (!global.TextDecoder) {
    global.TextDecoder = class TextDecoder {
      constructor() {
        this.encoding = 'utf-8'
      }
      decode(input) {
        const bytes =
          input instanceof Uint8Array
            ? input
            : input instanceof ArrayBuffer
              ? new Uint8Array(input)
              : ArrayBuffer.isView(input)
                ? new Uint8Array(input.buffer, input.byteOffset, input.byteLength)
                : new Uint8Array(input || [])
        return bytesToStr(bytes)
      }
    }
  }
  if (isNode || !global.ImageData) global.ImageData = ImageDataShim
  if (isNode || !global.HTMLCanvasElement) global.HTMLCanvasElement = CanvasShim
  if (isNode || !global.HTMLImageElement) global.HTMLImageElement = class HTMLImageElement {}
  if (isNode || !global.ImageBitmap) global.ImageBitmap = class ImageBitmap {}
  if (isNode || !global.Blob) global.Blob = BlobShim
  if (isNode || !global.FileReader) global.FileReader = FileReaderShim
  if (isNode || !global.document) {
    global.document = {
      createElement(tag) {
        if (String(tag).toLowerCase() === 'canvas') return new CanvasShim()
        return {}
      },
      createElementNS(_ns, tag) {
        if (String(tag).toLowerCase() === 'canvas') return new CanvasShim()
        return {}
      },
    }
  }
  if (!global.window) global.window = global
  if (!global.requestAnimationFrame) {
    global.requestAnimationFrame = (callback) => setTimeout(() => callback(Date.now()), 0)
    global.cancelAnimationFrame = (handle) => clearTimeout(handle)
  }
}

export { zlibSync, unzlibSync }

// Install the browser globals as soon as this module is evaluated.
installShim()
