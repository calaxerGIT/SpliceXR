// How units walk, climb, fall and land.
import {groundBelow, inside, outward} from "./terrain.js"
import {atan2} from "./math.js"
import {BODY, DT, FALL, GRAVITY, JET, WALK} from "./settings.js"

const R = BODY.radius, LIFT = .6, STEP_UP = .1, HOP = .3
const headroom = (t, x, y, z) => inside(t, x, y+.9, z) <= 0 && inside(t, x, y+1.4, z) <= 0

/** Is the ground still under this unit? Asked after the ground changes. */
export function supported(t, u) {
  const y = u.y+R
  return inside(t, u.x, y, u.z) >= -(R+.15) && outward(t, u.x, y, u.z).y > .3
}

export function drop(u, vx = 0, vy = 0, vz = 0) {
  if (!u.falling) Object.assign(u, {falling: true, vx: 0, vy: 0, vz: 0, peak: u.y, still: 0})
  u.vx += vx; u.vy += vy; u.vz += vz
}

function rest(t, u) {
  const g = groundBelow(t, u.x, u.z, u.y+.1, .5)
  if (g !== null) u.y = g
  Object.assign(u, {falling: false, vx: 0, vy: 0, vz: 0, hop: 0})
}

/** One step of falling. Returns the damage from landing, if any. */
export function fall(t, u) {
  const x = u.x, y = u.y, z = u.z
  let hurt = 0, landed = false
  u.vy = Math.max(-40, u.vy-GRAVITY*DT)
  const speed = Math.sqrt(u.vx*u.vx + u.vy*u.vy + u.vz*u.vz), parts = Math.max(1, Math.ceil(speed*DT/.2)), h = DT/parts
  for (let n = 0; n < parts; n++) {
    u.x += u.vx*h; u.y += u.vy*h; u.z += u.vz*h
    u.peak = Math.max(u.peak, u.y)
    for (const up of [R, BODY.height-R]) {
      const deep = inside(t, u.x, u.y+up, u.z)+R
      if (deep <= 0) continue
      const o = outward(t, u.x, u.y+up, u.z), into = u.vx*o.x + u.vy*o.y + u.vz*o.z, push = Math.min(deep, .3)
      u.x += o.x*push; u.y += o.y*push; u.z += o.z*push
      if (into < 0) { u.vx -= into*o.x; u.vy -= into*o.y; u.vz -= into*o.z }
      if (up !== R || o.y < .5) continue
      const metres = u.peak-u.y
      if (metres > FALL.free) hurt += Math.round((metres-FALL.free)*FALL.perMetre)
      u.peak = u.y
      u.vx *= .85; u.vy *= .85; u.vz *= .85
      landed = true
    }
  }
  const dx = u.x-x, dy = u.y-y, dz = u.z-z
  u.still = dx*dx + dy*dy + dz*dz < .0001 ? u.still+1 : 0
  if (landed && u.vx*u.vx + u.vy*u.vy + u.vz*u.vz < .5 || u.still > 30) rest(t, u)
  return hurt
}

/** Leaves the ground for real when a turn ends during a hop or a climb. */
export function letGo(t, u) {
  const g = groundBelow(t, u.x, u.z, u.y+.1, .4)
  u.falling = false                             // so that a fall counts from here
  if (g === null || u.y-g > .05) drop(u, 0, -(u.hop || 0), 0)
  u.hop = 0
}

/** One step of the active unit's own movement. Returns whether it moved. */
export function walk(game, u) {
  const t = game.terrain, x = u.x, y = u.y, z = u.z
  if (game.jet) { jet(game, u); return true }
  if (game.climb) climb(game, u)
  else if (game.target) stride(game, u)
  if (!game.climb && (u.hop || u.x !== x || u.z !== z)) {   // follow the ground, or hop down to it
    const g = groundBelow(t, u.x, u.z, u.y+LIFT, LIFT+WALK.ledge+1)
    if (g === null) { u.hop = 0; u.falling = false }        // standing on a rim with nothing right below
    else if (g >= u.y || u.y-g < .12) { u.y = g; u.hop = 0; u.falling = false }
    else { u.hop += GRAVITY*DT; u.y = Math.max(g, u.y-u.hop*DT); u.falling = u.y-g > HOP }
  }
  return u.x !== x || u.y !== y || u.z !== z
}

function jet(game, u) {
  let go = JET.speed*DT
  u.falling = true
  while (go > 0 && game.jet.length) {
    const p = game.jet[0], dx = p.x-u.x, dy = p.y-u.y, dz = p.z-u.z, far = Math.sqrt(dx*dx + dy*dy + dz*dz)
    if (dx*dx + dz*dz > .01) u.yaw = atan2(dx, dz)
    if (far <= go) { u.x = p.x; u.y = p.y; u.z = p.z; game.jet.shift(); go -= far; continue }
    u.x += dx/far*go; u.y += dy/far*go; u.z += dz/far*go
    go = 0
  }
  if (!game.jet.length) { game.jet = null; rest(game.terrain, u) }
}

function stride(game, u) {
  while (game.route?.length && (game.target.x-u.x)**2 + (game.target.z-u.z)**2 < .0001) game.target = game.route.shift()
  const t = game.terrain, dx = game.target.x-u.x, dz = game.target.z-u.z, far = Math.sqrt(dx*dx + dz*dz)
  const go = Math.min(far, WALK.speed*DT, game.walkLeft)
  if (go < .001) { game.target = null; return }
  const ax = dx/far, az = dz/far, x = u.x+ax*go, z = u.z+az*go
  u.yaw = atan2(ax, az)
  for (const o of game.units) {                     // do not walk into others, but do let go of them
    if (o === u || !o.alive || Math.abs(o.y-u.y) > BODY.height) continue
    const ox = o.x-u.x, oz = o.z-u.z
    if (ox*ox + oz*oz < 4*R*R && ox*ax + oz*az > 0) { game.target = null; return }
  }
  const g = groundBelow(t, x, z, u.y+LIFT, LIFT+WALK.ledge)
  const wall = !headroom(t, x+ax*.25, Math.max(u.y, g ?? u.y), z+az*.25)
  if (g !== null && g-u.y <= STEP_UP && !wall) {
    u.x = x; u.z = z
    game.walkLeft -= go
    if (game.walkLeft < .001) game.walkLeft = 0
    return
  }
  if (g === null && inside(t, x, u.y+LIFT, z) <= 0 && !wall) { game.target = null; return }   // a deep drop
  const cx = u.x+ax*.6, cz = u.z+az*.6, top = groundBelow(t, cx, cz, u.y+WALK.climb+.1, WALK.climb)
  if (top === null || u.falling || !headroom(t, cx, top, cz) || !headroom(t, u.x, top, u.z) || game.walkLeft < .6) { game.target = null; return }
  game.climb = {x: cx, y: top+.02, z: cz}
  game.walkLeft = Math.max(0, game.walkLeft-.6)
}

function climb(game, u) {
  const c = game.climb
  u.falling = true
  if (u.y < c.y) { u.y = Math.min(c.y, u.y+2*DT); return }
  const dx = c.x-u.x, dz = c.z-u.z, far = Math.sqrt(dx*dx + dz*dz), go = Math.min(far, WALK.speed*DT)
  if (far > 0) { u.x += dx/far*go; u.z += dz/far*go }
  if (far-go < .001) { game.climb = null; u.falling = false }
}
