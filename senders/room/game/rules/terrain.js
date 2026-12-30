// The voxel density grid: building the map, cutting holes, asking what is solid, and packing for snapshots.
// Density is round(127.5 + 127.5 * metres inside), limited to one metre each way.
import {atan2, clamp, cos, sin} from "./math.js"
import {BASE, LAYERS, MAP} from "./settings.js"

const NX = 160, NY = 64, NZ = 96, V = .5, OX = -40, OY = 0, OZ = -24, CHUNK = 16, CX = NX/CHUNK, CY = NY/CHUNK, CZ = NZ/CHUNK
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

const blend = p => { p = clamp(p, 0, 1); return p*p*(3-2*p) }
const luck = (seed, k) => clamp(noise(seed | 0)(k*7+.5, 400, .5)*1.4, -1, 1)

// Cover: half length, half thickness and height. Barriers and sandbags hide the legs and the waist, crates and walls almost everyone.
// All of it is ordinary ground, so a blast takes it away, and a high shot still comes down behind it.
const COVER = {barrier: [.8, .5, .85], bags: [.95, .45, 1.05], crate: [.75, .75, 1.2], wall: [1.4, .45, 1.5]}

/** Where everything on a map stands, from its seed alone. One side is described with u away from the middle, and the other
    is its mirror image. Lists are in world metres, for the page: {paths: [[x, y, z], …], road, outcrops, blocks, rocks}. */
export function layout(seed) {
  const at = k => luck(seed, k), flip = at(1) < 0 ? -1 : 1, g = MAP.ground+.3*at(2), m = MAP.middle+.4*at(3), top = MAP.upper+.4*at(4), far = MAP.outer+.3*at(14), low = MAP.valley+.2*at(5)
  const pipe = 17+1.4*at(6), arch = {u: 12+at(7), v: 1.5, y: g, radius: 3.1, turn: .12*at(8)}
  const decks = [                          // a flat top on a line from (u, v) to (u2, v2)
    {u: 12, v: 0, u2: 21, v2: 0, r: 7.1, h: g}, {u: 13, v: 11.3, u2: 24, v2: 11.3+.5*at(9), r: 3.1, h: low}, {u: 13, v: -12, u2: 19, v2: -12, r: 2.6, h: low+.3},
    {u: 25.6, v: -.5+at(10), u2: 26, v2: -.5+at(10), r: 4.4, h: m}, {u: 26.6, v: -9.2, u2: 26.6, v2: -9.2, r: 3.7, h: top},
    // further out: a terrace behind, a low shelf in the corner, and an island on each side of the bridge that both teams share
    {u: 34.2, v: 4, u2: 34.2, v2: -3.4, r: 4, h: far}, {u: 33.2, v: 13.4, u2: 33.2, v2: 13.4, r: 3.4, h: low+.2},
    {u: 0, v: 18.7, u2: 7, v2: 18.7, r: 3.9, h: g}, {u: 0, v: -18.8, u2: 6, v2: -18.8, r: 3.8, h: g}]
  const ways = [                           // sloping paths, open to the sky
    [[13, low, 11.2], [8.2, low+.9, 10], [5.6, g-1.7, 6], [7.5, g, 2.2]], [[13, low+.3, -11.8], [8, low+1.3, -10], [5.8, g-1.5, -6], [8, g, -2.4]],
    [[20.2, g, 5.8], [23.6, g+1.2, 5.6], [28, m-.5, 3.6], [27, m, 1]], [[25, m, -2], [21, m+1.4, -5.6], [22.2, top-.7, -9.6], [25.6, top, -9.8]],
    [[28, m, 1.4], [31.2, (m+far)/2, 2.8], [34, far, 3.6]], [[24, low, 11.4], [33, low+.2, 13.2]],
    [[14.5, low, 12.4], [10.8, low+1.9, 16.4], [5.5, g, 18.6]], [[14.5, low+.3, -12.8], [10.6, low+2.1, -16.6], [4.8, g, -18.8]]]
  const flat = [[[7.5, g, 2.2], [12, g, 1.5], [14, g, 5.4], [20.2, g, 5.8]], [[8, g, -2.4], [12, g, 1.5]], [[13, low, 11.2], [pipe, low, 11], [24, low, 11.4]], [[13, low+.3, -11.8], [pipe, low+.3, -11.6]], [[27, m, 1], [25, m, -2]], [[34, far, 3.6], [32, far, 2.2], [32, far, -2.2], [34, far, -3.8]], [[5.5, g, 18.6], [0, g, 18.8]], [[4.8, g, -18.8], [0, g, -18.9]]]
  const blocks = [[10.6+.8*at(11), g, -3.9, .5], [20.4, g, -2.6+at(12), 1.2], [21.6, low, 12.9, .1], [27.9, m, -1.8, 1.4], [27.6, top, -8, .9], [33.6, far, -5.3, 1.3], [3.4, g, 17.2, .4], [3, g, -17.2, 1.1],
    [6.5, g, -.1, 1.5, "bags"], [10.9, g, 5, 1.2, "wall"], [11.5, low, 12.3, .3, "crate"], [25.4, m, 1.5, 1.4, "bags"], [27.4, top, -11.1, 1.3, "wall"], [24.7, top, -8, 1.6, "bags"],
    [34, far, 5.6, 1.5, "wall"], [35.9, far, 4.8, .4, "crate"], [36.4, far, -4, .3, "crate"], [33.3, low+.2, 14.9, .9, "bags"], [7.6, g, 20.2, .5, "crate"], [3, g, 21.1, .2, "bags"], [7.4, g, -20.1, .8, "crate"], [3, g, -21.1, -.2, "bags"]]
  const rocks = [[4+.6*at(13), low+1.5, 11, 1.9], [15+3*at(14), top+1.6, -12.4, 2.3]]
  const world = side => ([u, y, v]) => [side*u, y, v*flip], both = list => [-1, 1].flatMap(side => list.map(p => world(side)(p)))
  const posts = [["siege", 23.6, low, 10.2], ["salvo", 23.3, m, -.8+at(10)]]     // where the big weapons stand
  return {seed, flip, low, decks, ways, pipe, arch, bridge: [7.5, g, 2.2],
    paths: [...[-1, 1].flatMap(side => [...ways, ...flat].map(p => p.map(world(side)))), [[-7.5, g, 2.2*flip], [0, g+.2, 0], [7.5, g, 2.2*flip]]],
    road: {u: pipe, y: low, half: 1.9, z: 7.6, open: flip > 0 ? [-5.9, 4.5] : [-4.5, 5.9]},
    outcrops: [-1, 1].map(side => ({x: side*arch.u, y: g, z: arch.v*flip, radius: arch.radius})),
    blocks: [-1, 1].flatMap(side => blocks.map(([u, y, v, turn, kind = "barrier"]) => ({kind, x: side*u, y, z: v*flip, turn: side*flip*turn}))),
    bases: [-1, 1].map((side, team) => ({team, x: side*36.3, y: far, z: 0})),
    posts: [...[-1, 1].flatMap(side => posts.map(([weapon, u, y, v]) => ({weapon, x: side*u, y, z: v*flip}))), {weapon: "rail", x: 0, y: g+.2, z: -1.1*flip}, {weapon: "salvo", x: 0, y: g, z: 20*flip}, {weapon: "siege", x: 0, y: g, z: -20*flip}],
    rocks: both(rocks.map(([u, y, v]) => [u, y, v]))
      .map(([x, y, z], n) => ({x, y, z, radius: rocks[n%2][3]})), centre: {x: 0, y: g+.2, z: 0, radius: 2.3}}
}

/** One map: two mirrored islands of open terraces joined by winding paths, a sunken road through the main terrace, open to the sky but for a short cave at each end, a rock outcrop,
    a thin bridge over the middle, cover of four kinds, and floating rocks that only a jet pack reaches. */
export function buildMap(seed) {
  const t = emptyTerrain(), n = noise(seed | 0), plan = t.plan = layout(seed), {flip, decks, ways, pipe, low} = plan
  const near = (u, v, a, b) => {           // distance to a line in plan, and how far along it
    const du = b[0]-a[0], dv = b[2]-a[2], s = clamp(((u-a[0])*du + (v-a[2])*dv)/(du*du + dv*dv || 1), 0, 1)
    return [Math.sqrt((u-a[0]-du*s)**2 + (v-a[2]-dv*s)**2), s]
  }
  const arch = plan.outcrops[1], slab = (y, top, thick, side) => Math.min(top-y, y-top+thick, side)
  const [bu, by, bv] = plan.bridge
  for (let k = 0; k < NZ; k++) for (let i = 0; i < NX; i++) {
    const x = OX+i*V, z = OZ+k*V, u = Math.abs(x), v = z*flip, hill = .16*n(x/4, 90, z/4)
    const edge = .8*n(x/3.4, 70, z/3.4) + .35*n(x/1.3, 40, z/1.3)
    const solids = [], slopes = []
    let shore = -9, path = 9
    for (const d of decks) {
      const [far] = near(u, v, [d.u, 0, d.v], [d.u2, 0, d.v2]), side = d.r-far+edge
      shore = Math.max(shore, side)
      if (side > -1.6) solids.push([d.h+hill, side])
    }
    for (const w of ways) {                // the nearest part of each path decides its height
      let best = 9, h = 0
      for (let p = 0; p+1 < w.length; p++) {
        const [far, s] = near(u, v, w[p], w[p+1])
        if (far < best) { best = far; h = w[p][1]+(w[p+1][1]-w[p][1])*s }
      }
      path = Math.min(path, best)
      shore = Math.max(shore, 1.9-best+edge*.5)
      if (best < 3.4) slopes.push([h, best])
    }
    const under = low-2.5-3.3*blend(shore/7)+.9*Math.abs(n(x/2.2, 20, z/2.2))
    const [across, along] = near(u, v, [0, 0, 0], [bu, 0, bv]), deck = by+.2*(1-along)
    const hu = u-arch.x, hv = v-1.5, tunnel = Math.abs(u-pipe)
    const skin = solids.some(s => Math.abs(s[1]) < 1.7) || slopes.some(s => Math.abs(1.9-s[1]) < 1.7)
    const rocks = [plan.centre, ...plan.rocks].map(o => [o, Math.sqrt((x-o.x)**2 + (z-o.z)**2)]).filter(([o, far]) => far < o.radius+2)
    if (shore < -2 && across > 3 && !rocks.length) continue
    for (let j = 0; j < NY; j++) {
      const y = OY+j*V, crag = skin && y < 20 ? .45*n(x/1.7, y/2.3, z/1.7) : 0
      let d = -1
      for (const [h, side] of solids) d = Math.max(d, Math.min(h-y, side+crag+.1*(h-y)))
      for (const [h, far] of slopes) d = Math.max(d, Math.min(h-y, 1.9-far+edge*.5+crag))
      for (const [h, far] of slopes) if (y > h-.6) d = Math.min(d, Math.max(h-y, far-1.6, y-h-9))      // nothing overhangs a path
      d = Math.min(d, y-under)
      if (tunnel < 3.4 && Math.abs(v) < 10.5) {                   // an uneven cave roof over a flat road
        const rise = Math.max(0, y-low-1.7)
        d = Math.min(d, Math.max(Math.sqrt(tunnel*tunnel + rise*rise)-2.05-.4*n(x*.7, y*.7, z*.7), low+.15-y))
        d = Math.min(d, Math.max(tunnel-2-.2*(y-low), v-4.5, -5.9-v, low+.15-y))      // open to the sky between two short caves
      }
      if (Math.abs(hu) < 2.5) {
        // Where a stone arch once stood: a low outcrop of weathered rock, never higher than a chest.
        const top = by+1.35-.5*Math.abs(n(x*.9+40, 3, z*.9))-(hv/3.4)**2, side = 2.1+.5*n(x*.6, 9, z*.6)-Math.sqrt((hu/1.15)**2 + (hv/1.9)**2)
        d = Math.max(d, Math.min(top-y, y-by+2, side))
      }
      d = Math.max(d, slab(y, deck+hill*.5, 1.05, 1-across+edge*.25))
      for (const [o, far] of rocks) {
        d = Math.max(d, Math.min(o.y+hill-y, o.radius-far+edge*.6, (y-o.y+o.radius*1.5-1.1*far*far/o.radius)*.7))
      }
      t.data[i + NX*(j + NY*k)] = level(d)
    }
    for (const b of plan.bases) {
      const side = Math.min(BASE.x-Math.abs(x-b.x), BASE.z-Math.abs(z-b.z))
      if (side > -1) for (let j = 0; j < NY; j++) {
        const y = OY+j*V, at = i + NX*(j + NY*k)
        t.data[at] = Math.max(t.data[at], level(Math.min(b.y+BASE.height-y, y-b.y+1.5, side)))
      }
    }
    for (const b of plan.blocks) {
      if (Math.abs(b.x-x) > 2.6 || Math.abs(b.z-z) > 2.6) continue
      const [long, thick, high] = COVER[b.kind]
      const c = cos(b.turn), s = sin(b.turn), side = Math.min(long-Math.abs((x-b.x)*c-(z-b.z)*s), thick-Math.abs((x-b.x)*s+(z-b.z)*c))
      for (let j = 0; j < NY; j++) {
        const y = OY+j*V, at = i + NX*(j + NY*k), d = Math.min(b.y+high-y, y-b.y+1, side)
        t.data[at] = Math.max(t.data[at], level(d))
      }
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

/** For every solid sample of untouched ground the height where its own layer begins (`tops`), and the same spread to the cliffs
    beside it (`strata`), since cliffs lean and their columns start below the terrace they belong to. */
export function survey(t) {
  const {data, nx, ny, nz, origin, voxel} = t, tops = new Float32Array(nx*ny*nz), rise = nx, deep = nx*ny
  for (let z = 0; z < nz; z++) for (let x = 0; x < nx; x++) for (let y = ny-1, high = 0; y >= 0; y--) {
    const i = x+rise*y+deep*z, over = y < ny-1 ? data[i+rise] : 0
    if (data[i] <= 127) continue
    if (over <= 127) high = origin.y+voxel*(y+(data[i]-127.5)/Math.max(1, data[i]-over))
    tops[i] = high
  }
  let strata = tops
  for (const step of [1, deep]) {
    const wide = strata.slice()
    for (let i = 0; i < wide.length; i++) {
      if (!strata[i]) continue
      let high = strata[i]
      for (const way of [-step, step]) for (let k = 1, at = i+way; k < 6 && strata[at]; k++, at += way) if (strata[at] > high) high = strata[at]
      wide[i] = high
    }
    strata = wide
  }
  return {tops, strata}
}

/** The layers of a map as it was built, worked out once and only when they are needed. Ground without a plan is all topsoil. */
export function layers(t) {
  if (!t.plan) return null
  if (!t.layers) Object.defineProperty(t, "layers", {value: survey(t.worn ? buildMap(t.plan.seed) : t), enumerable: false})
  return t.layers
}

/** The layer at a depth, as an index into LAYERS. */
export const layerAt = depth => LAYERS.findIndex(l => depth < l.under)

function give(depth) {                         // changes over 0.4 m, so that a crater has no torn edges
  let share = LAYERS[0].give
  for (let n = 1; n < LAYERS.length; n++) share += (LAYERS[n].give-LAYERS[n-1].give)*blend((depth-LAYERS[n-1].under)/.4+.5)
  return share
}

/** Cuts a ball out of the ground. Returns the changed chunks, lowest first: none if there was nothing to cut. */
const guarded = (list, x, y, z) => list.some(b => Math.abs(x-b.x) < BASE.x+.6 && Math.abs(z-b.z) < BASE.z+.6 && y > b.y-1.1 && y < b.y+BASE.height+.6)

/** With `drill` the hole is the same in every layer: tunnels, and what stood on a lost base. */
export function carve(t, x, y, z, radius, drill = false) {
  const known = layers(t), strata = drill ? null : known?.strata      // the layers are always read before the first hole
  const out = radius+1, touched = new Uint8Array(CX*CY*CZ), d = t.data
  const i0 = Math.max(0, Math.ceil((x-out-OX)/V)), i1 = Math.min(NX-1, Math.floor((x+out-OX)/V))
  const j0 = Math.max(0, Math.ceil((y-out-OY)/V)), j1 = Math.min(NY-1, Math.floor((y+out-OY)/V))
  const k0 = Math.max(0, Math.ceil((z-out-OZ)/V)), k1 = Math.min(NZ-1, Math.floor((z+out-OZ)/V))
  for (let k = k0; k <= k1; k++) for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) {
    const n = i + NX*(j + NY*k)
    if (!d[n] || t.guard && guarded(t.guard, OX+i*V, OY+j*V, OZ+k*V)) continue
    const dx = OX+i*V-x, dy = OY+j*V-y, dz = OZ+k*V-z
    const now = level(Math.sqrt(dx*dx + dy*dy + dz*dz)-(strata?.[n] ? radius*give(strata[n]-OY-j*V) : radius))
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

/** Clears ground near a hole that is no longer joined to anything big. Floating rocks stay while their middle does.
    Returns the changed chunks and a few points in what fell, or null. */
export function crumble(t, x, y, z, radius, most) {
  const d = t.data, seen = new Map(), hold = new Set(), gone = [], NXY = NX*NY, out = radius+1.2
  for (const r of t.plan?.rocks ?? []) hold.add(Math.round((r.x-OX)/V) + NX*(Math.round((r.y-1-OY)/V) + NY*Math.round((r.z-OZ)/V)))
  for (const b of t.guard ?? []) hold.add(Math.round((b.x-OX)/V) + NX*(Math.round((b.y+1-OY)/V) + NY*Math.round((b.z-OZ)/V)))
  const from = (v, o) => Math.max(0, Math.ceil((v-out-o)/V)), to = (v, o, n) => Math.min(n-1, Math.floor((v+out-o)/V))
  for (let k = from(z, OZ); k <= to(z, OZ, NZ); k++) for (let j = from(y, OY); j <= to(y, OY, NY); j++) for (let i = from(x, OX); i <= to(x, OX, NX); i++) {
    const start = i + NX*(j + NY*k)
    if (d[start] <= 127 || seen.has(start)) continue
    const part = [start]                 // everything joined to this sample, until it is clearly big
    let fixed = false
    seen.set(start, start)
    for (let n = 0; n < part.length && !fixed; n++) {
      const at = part[n], a = at%NX, b = Math.floor(at/NX)%NY, c = Math.floor(at/NXY)
      if (hold.has(at) || part.length > most) fixed = true
      for (const [ok, next] of [[a > 0, at-1], [a < NX-1, at+1], [b > 0, at-NX], [b < NY-1, at+NX], [c > 0, at-NXY], [c < NZ-1, at+NXY]]) {
        if (!ok || d[next] <= 127) continue
        const mark = seen.get(next)
        if (mark === undefined) { seen.set(next, start); part.push(next) }
        else if (mark !== start) fixed = true                 // met a part that was already found to hold
      }
    }
    if (!fixed) gone.push(part)
  }
  if (!gone.length) return null
  const touched = new Set(), points = []
  for (const part of gone) {
    const own = new Set(part)
    for (let n = 0; n < part.length; n++) {
      const at = part[n], a = at%NX, b = Math.floor(at/NX)%NY, c = Math.floor(at/NXY)
      if (n%Math.ceil(part.length/6) === 0 && points.length < 12) points.push({x: OX+a*V, y: OY+b*V, z: OZ+c*V})
      for (let p = -1; p < 2; p++) for (let q = -1; q < 2; q++) for (let r = -1; r < 2; r++) {
        const e = a+p, f = b+q, g = c+r
        if (e < 0 || f < 0 || g < 0 || e >= NX || f >= NY || g >= NZ) continue
        const next = e + NX*(f + NY*g)
        if (d[next] > 127 && !own.has(next) || !d[next]) continue
        d[next] = 0
        for (let w = Math.max(0, g-2 >> 4); w <= Math.min(CZ-1, g+1 >> 4); w++) for (let v = Math.max(0, f-2 >> 4); v <= Math.min(CY-1, f+1 >> 4); v++)
          for (let u = Math.max(0, e-2 >> 4); u <= Math.min(CX-1, e+1 >> 4); u++) touched.add(u + CX*(v + CY*w))
      }
    }
  }
  return {chunks: [...touched].sort((a, b) => a-b), points}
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
