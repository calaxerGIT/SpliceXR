// The voxel density grid: building islands, cutting holes, asking what is solid, and packing for snapshots.
// Density is round(127.5 + 127.5 * metres inside), limited to one metre each way.
import {clamp} from "./math.js"
import {ISLANDS, ISLAND} from "./settings.js"

const NX = 128, NY = 64, NZ = 64, V = .5, OX = -32, OY = 0, OZ = -16, CHUNK = 16, CX = NX/CHUNK, CY = NY/CHUNK, CZ = NZ/CHUNK, RIM = 2.5
const level = metres => Math.round(127.5 + 127.5*clamp(metres, -1, 1))

export const emptyTerrain = () => ({nx: NX, ny: NY, nz: NZ, voxel: V, origin: {x: OX, y: OY, z: OZ}, chunk: CHUNK, cx: CX, cy: CY, cz: CZ,
  data: new Uint8Array(NX*NY*NZ)})

function noise(seed) {                   // smooth value noise, -1 to 1
  const at = (x, y, z) => {
    let h = Math.imul(x, 374761393) + Math.imul(y, 668265263) + Math.imul(z, 1274126177) + seed | 0
    h = Math.imul(h ^ h >>> 13, 1103515245)
    return ((h ^ h >>> 16) >>> 0)/2147483648 - 1
  }
  const ease = t => t*t*(3-2*t), mix = (a, b, t) => a + (b-a)*t
  return (x, y, z) => {
    const i = Math.floor(x), j = Math.floor(y), k = Math.floor(z), u = ease(x-i), v = ease(y-j), w = ease(z-k)
    const row = (b, c) => mix(at(i, b, c), at(i+1, b, c), u)
    return mix(mix(row(j, k), row(j+1, k), v), mix(row(j, k+1), row(j+1, k+1), v), w)
  }
}

export function buildIslands(seed) {
  const t = emptyTerrain(), n = noise(seed | 0), {radius, depth} = ISLAND
  for (const c of ISLANDS) for (let k = 0; k < NZ; k++) for (let i = 0; i < NX; i++) {
    const x = OX+i*V, z = OZ+k*V, dx = x-c.x, dz = z-c.z
    const r = Math.sqrt(dx*dx + dz*dz)/(radius*(1 + .1*n(x/6, 50, z/6)))
    if (r > 1.25) continue
    const top = c.y + 1.3*n(x/7, 0, z/7) + .4*n(x/3, 9, z/3)
    const bottom = c.y-RIM - (depth-RIM)*(1-r*r), edge = (1-r)*radius     // a cliff all round, not a thin brim
    for (let j = 0; j < NY; j++) {
      const y = OY+j*V
      if (y > top+1.5 || y < bottom-4) continue
      const inside = Math.min((top-y)*.9, (y-bottom + n(x/3, y/3, z/3))*.5, edge*.9 + .5*n(x/3, y/3, z/3))
      const at = i + NX*(j + NY*k), d = level(inside)
      if (d > t.data[at]) t.data[at] = d
    }
  }
  return t
}

/** Metres inside the ground at a point, from -1 (or more) in the open to 1 (or more) deep down. */
export function inside(t, x, y, z) {
  const a = (x-OX)/V, b = (y-OY)/V, c = (z-OZ)/V, i = Math.floor(a), j = Math.floor(b), k = Math.floor(c)
  if (i < -1 || j < -1 || k < -1 || i >= NX || j >= NY || k >= NZ) return -1
  const d = t.data, u = a-i, v = b-j, w = c-k
  if (i >= 0 && j >= 0 && k >= 0 && i < NX-1 && j < NY-1 && k < NZ-1) {
    const n = i + NX*(j + NY*k), m = n + NX*NY
    const p = d[n] + (d[n+1]-d[n])*u, q = d[n+NX] + (d[n+NX+1]-d[n+NX])*u
    const r = d[m] + (d[m+1]-d[m])*u, s = d[m+NX] + (d[m+NX+1]-d[m+NX])*u
    const e = p + (q-p)*v, f = r + (s-r)*v
    return (e + (f-e)*w)/127.5 - 1
  }
  let sum = 0                            // the outermost cells, where samples beyond the grid count as empty
  for (let n = 0; n < 8; n++) {
    const p = i+(n&1), q = j+(n>>1&1), r = k+(n>>2)
    if (p < 0 || q < 0 || r < 0 || p >= NX || q >= NY || r >= NZ) continue
    sum += d[p + NX*(q + NY*r)]*(n&1 ? u : 1-u)*(n&2 ? v : 1-v)*(n&4 ? w : 1-w)
  }
  return sum/127.5 - 1
}

/** Which way is out of the ground, as a unit vector. */
export function outward(t, x, y, z) {
  const h = .3
  const nx = inside(t, x-h, y, z)-inside(t, x+h, y, z), ny = inside(t, x, y-h, z)-inside(t, x, y+h, z), nz = inside(t, x, y, z-h)-inside(t, x, y, z+h)
  const l = Math.sqrt(nx*nx + ny*ny + nz*nz)
  return l > 1e-6 ? {x: nx/l, y: ny/l, z: nz/l} : {x: 0, y: 1, z: 0}
}

/** Height of the first ground at or below `from`, or null if there is none within `reach` or `from` is itself in the ground. */
export function groundBelow(t, x, z, from, reach) {
  let high = from
  if (inside(t, x, high, z) > 0) return null
  while (high > from-reach) {
    const low = Math.max(from-reach, high-.2)
    if (inside(t, x, low, z) > 0) {
      let a = low, b = high
      for (let n = 0; n < 12; n++) { const m = (a+b)/2; if (inside(t, x, m, z) > 0) a = m; else b = m }
      return b
    }
    high = low
  }
  return null
}

/** Cuts a ball out of the ground. Returns the changed chunks, lowest first: none if there was nothing to cut. */
export function carve(t, x, y, z, radius) {
  const out = radius+1, touched = new Uint8Array(CX*CY*CZ), d = t.data
  const i0 = Math.max(0, Math.ceil((x-out-OX)/V)), i1 = Math.min(NX-1, Math.floor((x+out-OX)/V))
  const j0 = Math.max(0, Math.ceil((y-out-OY)/V)), j1 = Math.min(NY-1, Math.floor((y+out-OY)/V))
  const k0 = Math.max(0, Math.ceil((z-out-OZ)/V)), k1 = Math.min(NZ-1, Math.floor((z+out-OZ)/V))
  for (let k = k0; k <= k1; k++) for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) {
    const n = i + NX*(j + NY*k)
    if (!d[n]) continue
    const dx = OX+i*V-x, dy = OY+j*V-y, dz = OZ+k*V-z
    const now = level(Math.sqrt(dx*dx + dy*dy + dz*dz)-radius)
    if (now >= d[n]) continue
    d[n] = now
    // A chunk draws samples 16a to 16a+16 and reads one more on each side for normals.
    const a0 = Math.max(0, i-2 >> 4), a1 = Math.min(CX-1, i+1 >> 4), b0 = Math.max(0, j-2 >> 4), b1 = Math.min(CY-1, j+1 >> 4)
    const c0 = Math.max(0, k-2 >> 4), c1 = Math.min(CZ-1, k+1 >> 4)
    for (let c = c0; c <= c1; c++) for (let b = b0; b <= b1; b++) for (let a = a0; a <= a1; a++) touched[a + CX*(b + CY*c)] = 1
  }
  const chunks = []
  for (let n = 0; n < touched.length; n++) if (touched[n]) chunks.push(n)
  return chunks
}

// Snapshots: runs of 0 and 255 become the value and a length (7 bits a byte), and the bytes become base64.
const DIGITS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"

export function pack(data) {
  const bytes = []
  for (let n = 0; n < data.length;) {
    const v = data[n]
    bytes.push(v)
    if (v !== 0 && v !== 255) { n++; continue }
    let run = 0
    while (n < data.length && data[n] === v) { run++; n++ }
    for (; run > 127; run = Math.floor(run/128)) bytes.push(run%128 + 128)
    bytes.push(run)
  }
  const parts = []
  for (let n = 0; n < bytes.length; n += 3) {
    const w = bytes[n]<<16 | (bytes[n+1] || 0)<<8 | (bytes[n+2] || 0)
    parts.push(DIGITS[w>>18], DIGITS[w>>12 & 63], n+1 < bytes.length ? DIGITS[w>>6 & 63] : "=", n+2 < bytes.length ? DIGITS[w & 63] : "=")
  }
  return parts.join("")
}

export function unpack(text, data) {
  const bad = () => new Error("Damaged terrain in the snapshot")
  if (typeof text !== "string" || text.length%4) throw bad()
  const bytes = [], value = new Map([...DIGITS].map((c, i) => [c, i])), body = text.replace(/={1,2}$/, "")
  let w = 0, bits = 0
  for (const c of body) {
    if (!value.has(c)) throw bad()
    w = (w<<6 | value.get(c)) & 0xffffff
    bits += 6
    if (bits >= 8) { bits -= 8; bytes.push(w>>bits & 255) }
  }
  let at = 0
  for (let n = 0; n < bytes.length;) {
    const v = bytes[n++]
    let run = 1
    if (v === 0 || v === 255) {
      run = 0
      for (let scale = 1;; scale *= 128) {
        if (n >= bytes.length || scale > 2**28) throw bad()
        run += bytes[n]%128*scale
        if (bytes[n++] < 128) break
      }
    }
    if (run < 1 || at+run > data.length) throw bad()
    data.fill(v, at, at += run)
  }
  if (at !== data.length) throw bad()
}
