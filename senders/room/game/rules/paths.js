// Finding a way on foot, and a clear line for the jet pack. Both only read the ground.
import {groundBelow, inside, outward} from "./terrain.js"
import {BODY, CLIMB, JET, WALK} from "./settings.js"

const R = BODY.radius, STEP = .25, LIFT = .6, MOST = 6000
const clear = (t, x, y, z) => inside(t, x, y+.9, z) <= 0 && inside(t, x, y+1.4, z) <= 0

/** The edge a unit can pull itself up to from here in the direction (ax, az): {x, y, z, cost}, or null. */
export function edge(t, x, y, z, ax, az) {
  for (const far of [.6, .9, 1.2]) {
    const cx = x+ax*far, cz = z+az*far, top = groundBelow(t, cx, cz, y+CLIMB.reach+.1, CLIMB.reach)
    if (top === null || top <= y+.1 || !clear(t, cx, top, cz)) continue
    if (top-y > CLIMB.step && outward(t, cx, top, cz).y < .55) continue               // nothing to stand on up there
    let free = true
    for (let up = y; free && up < top+.4; up += .4) free = clear(t, x, Math.min(up, top), z)
    if (free) return {x: cx, y: top, z: cz, cost: Math.max(.6, (top-y > CLIMB.step ? CLIMB.cost : 0)*(top-y))}
  }
  return null
}

/** Like line, but climbs what is in the way. Returns {y, cost}, or null. */
function scramble(t, x, y, z, tx, tz, others) {
  const dx = tx-x, dz = tz-z, far = Math.sqrt(dx*dx + dz*dz), ax = dx/far, az = dz/far
  for (let gone = 0; gone < far-.6; gone += STEP) {                // walk up to the wall, then pull up
    const px = x+ax*gone, pz = z+az*gone, at = gone ? line(t, x, y, z, px, pz, others) : y
    if (at === null) return null
    if (gone+STEP < far && line(t, px, at, pz, px+ax*STEP, pz+az*STEP) !== null) continue
    const e = edge(t, px, at, pz, ax, az)
    if (!e || Math.sqrt((e.x-x)**2 + (e.z-z)**2) > far) return null
    const end = Math.sqrt((e.x-tx)**2 + (e.z-tz)**2) < .01 ? e.y : line(t, e.x, e.y, e.z, tx, tz, others)
    return end === null ? null : {y: end, cost: far+e.cost}
  }
  return null
}

/** Walks a straight line in the mind. Returns the height at its end, or null where legs cannot go. */
function line(t, x, y, z, tx, tz, others = []) {
  const dx = tx-x, dz = tz-z, far = Math.sqrt(dx*dx + dz*dz), parts = Math.max(1, Math.ceil(far/STEP))
  for (const o of others) {                     // someone in the way, unless this leads away from them
    if (Math.abs(o.y-y) > BODY.height) continue
    const ox = o.x-x, oz = o.z-z, ahead = (ox*dx + oz*dz)/(far*far || 1)
    if (ahead > 0 && (ox-dx*Math.min(1, ahead))**2 + (oz-dz*Math.min(1, ahead))**2 < (2*R+.05)**2) return null
  }
  for (let n = 1; n <= parts; n++) {
    const px = x+dx*n/parts, pz = z+dz*n/parts, g = groundBelow(t, px, pz, y+LIFT, LIFT+WALK.ledge)
    if (g === null || g-y > .42 || !clear(t, px, g, pz) || !clear(t, px+dx/far*.3, g, pz+dz/far*.3)) return null
    y = g
  }
  return y
}

/** The standing place at or just below a point, or null. */
export function footing(t, x, y, z) {
  for (const up of [.3, 1, 1.8]) {
    const g = groundBelow(t, x, z, y+up, up+1.5)
    if (g !== null && clear(t, x, g, z) && outward(t, x, g, z).y > .45) return g
  }
  return null
}

/** Points to walk through from a unit to a place, or null if legs alone do not reach it. It goes round others where it can. */
export function route(t, u, goal, others = []) {
  return others.length && search(t, u, goal, others.filter(o => o !== u && o.alive)) || search(t, u, goal, [])
}

function search(t, u, goal, others) {
  const gy = footing(t, goal.x, goal.y, goal.z)
  if (gy === null) return null
  const guess = (x, z) => Math.sqrt((x-goal.x)**2 + (z-goal.z)**2)
  const start = {i: 0, k: 0, x: u.x, y: u.y, z: u.z, cost: 0, sum: guess(u.x, u.z), back: null}
  const best = new Map(), heap = [start], key = p => (p.i+200) + 400*((p.k+200) + 400*Math.round(p.y*2))
  const push = p => {
    let n = heap.push(p)-1
    for (let up; n && heap[up = n-1 >> 1].sum > p.sum; n = up) heap[n] = heap[up]
    heap[n] = p
  }
  const pop = () => {
    const top = heap[0], p = heap.pop()
    if (!heap.length) return top
    let n = 0
    for (let c; (c = 2*n+1) < heap.length; n = c) {
      if (c+1 < heap.length && heap[c+1].sum < heap[c].sum) c++
      if (heap[c].sum >= p.sum) break
      heap[n] = heap[c]
    }
    heap[n] = p
    return top
  }
  best.set(key(start), 0)
  const offer = next => {
    const id = key(next)
    if (best.has(id) && best.get(id) <= next.cost) return
    best.set(id, next.cost)
    next.sum = next.cost+guess(next.x, next.z)
    push(next)
  }
  for (let seen = 0; heap.length && seen < MOST; seen++) {
    const p = pop()
    if (best.get(key(p)) < p.cost) continue
    if (guess(p.x, p.z) < 1.5) {
      const y = line(t, p.x, p.y, p.z, goal.x, goal.z, others)
      if (y !== null && Math.abs(y-gy) < .5) return tidy(t, u, p, {x: goal.x, y, z: goal.z}, others)
    }
    for (let a = -1; a < 2; a++) for (let c = -1; c < 2; c++) {
      if (!a && !c) continue
      const i = p.i+a, k = p.k+c, x = u.x+i, z = u.z+k
      const y = line(t, p.x, p.y, p.z, x, z, others)
      if (y !== null) { offer({i, k, x, y, z, cost: p.cost+Math.sqrt(a*a + c*c), back: p}); continue }
      for (const n of a && c ? [1] : [1, 2]) {                 // a wall in the way: over it, if it can be climbed
        const q = {i: p.i+a*n, k: p.k+c*n, x: u.x+p.i+a*n, z: u.z+p.k+c*n, back: p}, up = scramble(t, p.x, p.y, p.z, q.x, q.z, others)
        if (up) { offer({...q, y: up.y, cost: p.cost+up.cost}); break }
      }
    }
  }
  return null
}

function tidy(t, u, last, goal, others) {              // leave out corners that a straight line does as well
  const all = [goal]
  for (let p = last; p.back; p = p.back) all.unshift({x: p.x, y: p.y, z: p.z})
  const out = []
  for (let at = {x: u.x, y: u.y, z: u.z}, n = 0; n < all.length;) {
    let far = n
    for (let m = n+1; m < all.length && m < n+7; m++) {
      const y = line(t, at.x, at.y, at.z, all[m].x, all[m].z, others)
      if (y !== null && Math.abs(y-all[m].y) < .3) far = m
    }
    at = all[far]
    out.push(at)
    n = far+1
  }
  return out
}

function open(t, a, b) {                        // room for the whole body between two points
  const dx = b.x-a.x, dy = b.y-a.y, dz = b.z-a.z, parts = Math.max(1, Math.ceil(Math.sqrt(dx*dx + dy*dy + dz*dz)/.3))
  for (let n = 0; n <= parts; n++) {
    const x = a.x+dx*n/parts, y = a.y+dy*n/parts, z = a.z+dz*n/parts
    for (const up of [R+.15, BODY.height/2, BODY.height-R]) if (inside(t, x, y+up, z) > (up < .6 ? -.1 : -.2)) return false
  }
  return true
}
const length = path => path.reduce((sum, p, n) => { const q = path[n-1] ?? p; return sum+Math.sqrt((p.x-q.x)**2 + (p.y-q.y)**2 + (p.z-q.z)**2) }, 0)

/** The line of one jet pack flight: {path} with up to four points, or {reason}. */
export function flight(game, u, goal) {
  const t = game.terrain, y = footing(t, goal.x, goal.y, goal.z)
  if (y === null) return {reason: "no-footing"}
  const end = {x: goal.x, y: y+.02, z: goal.z}, start = {x: u.x, y: u.y, z: u.z}, lift = {...start, y: u.y+.35}
  for (const o of game.units) if (o !== u && o.alive && Math.abs(o.y-y) < BODY.height && (o.x-end.x)**2 + (o.z-end.z)**2 < 4*R*R) return {reason: "blocked"}
  let near = false
  for (const over of [.6, 1.5, 3, 5]) for (const straight of [true, false]) {
    const top = Math.max(u.y, y)+over, above = {...end, y: straight ? y+over : top}
    const path = straight ? [lift, above, {...end, y: y+.35}] : [lift, {...start, y: top}, above, {...end, y: y+.35}]
    if (length([start, ...path, end]) > JET.range) continue
    near = true
    if (path.every((p, n) => !n || open(t, path[n-1], p))) return {path: [...path, end]}
  }
  return {reason: near ? "blocked" : "too-far"}
}
