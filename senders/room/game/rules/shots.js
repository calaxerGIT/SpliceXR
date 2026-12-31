// How shots move. The game, the preview and the computer opponent all use this, so an aim line never lies.
import {inside, outward} from "./terrain.js"
import {sin, cos} from "./math.js"
import {BASE, BODY, DT, GRAVITY, TECH, spec} from "./settings.js"

/** How far up a weapon really points when it is aimed at `pitch`: mortars only fire steeply. */
export const rise = (weapon, pitch) => Math.max(pitch, spec(weapon).steep ?? pitch)

export function launch(unit, {yaw, pitch: aimed, power}) {
  const pitch = rise(unit.weapon, aimed), c = cos(pitch), dir = {x: sin(yaw)*c, y: sin(pitch), z: cos(yaw)*c}, v = spec(unit.weapon, unit.tier).speed*power
  return {owner: unit.id, team: unit.team, weapon: unit.weapon, tier: unit.tier ?? 1, x: unit.x, y: unit.y+BODY.chest, z: unit.z, vx: dir.x*v, vy: dir.y*v, vz: dir.z*v,
    age: 0, clear: false, resting: false, bore: null}
}

/** A weapon as strong as it is in the hands of this operator: the team's level and the operator's own packages. */
export function strength(game, u, weapon) {
  const w = spec(weapon, weapon === u.signature ? u.kit.arms+1 : game.teams[u.team].loadout[weapon])
  return {...w, damage: w.damage*(1+u.kit.arms*TECH.arms.damage)}
}

/** Distance from a point to a unit's skin, 0 inside. */
export function reach(unit, x, y, z) {
  const low = unit.y+BODY.radius, high = unit.y+BODY.height-BODY.radius, dy = y < low ? y-low : y > high ? y-high : 0
  const dx = x-unit.x, dz = z-unit.z
  return Math.max(0, Math.sqrt(dx*dx + dy*dy + dz*dz)-BODY.radius)
}

/** Distance from a point to a base, 0 inside. */
export function gap(b, x, y, z) {
  const dx = Math.max(0, Math.abs(x-b.x)-BASE.x), dz = Math.max(0, Math.abs(z-b.z)-BASE.z), dy = Math.max(0, b.y-y, y-b.y-BASE.height)
  return Math.sqrt(dx*dx + dy*dy + dz*dz)
}

function seek(units, s, {range, turn}) {        // bends the way to the nearest enemy in range, at the same speed
  let to = null, least = range
  for (const u of units) if (u.alive && u.team !== s.team) { const d = reach(u, s.x, s.y, s.z); if (d < least) { to = u; least = d } }
  if (!to) return
  const v = Math.sqrt(s.vx*s.vx + s.vy*s.vy + s.vz*s.vz) || 1, dx = to.x-s.x, dy = to.y+BODY.height/2-s.y, dz = to.z-s.z, d = Math.sqrt(dx*dx + dy*dy + dz*dz) || 1, k = turn*DT*v
  const x = s.vx+dx/d*k, y = s.vy+dy/d*k, z = s.vz+dz/d*k, l = Math.sqrt(x*x + y*y + z*z) || 1
  s.vx = x/l*v; s.vy = y/l*v; s.vz = z/l*v
}

/** One step of flight. Returns "" while flying, "hit" on contact, "fuse" when a fuse runs out, "out" when lost. */
export function fly(terrain, units, wind, s) {
  const w = spec(s.weapon, s.tier)
  s.age++
  if (w.fuse && s.age >= w.fuse/DT) return "fuse"
  if (s.resting) return ""
  s.vx += wind.x*w.wind*DT
  s.vz += wind.z*w.wind*DT
  s.vy -= GRAVITY*(w.drop ?? 1)*DT
  if (w.seek && s.vy < 0) seek(units, s, w.seek)
  const speed = Math.sqrt(s.vx*s.vx + s.vy*s.vy + s.vz*s.vz), parts = Math.max(1, Math.ceil(speed*DT/.15)), h = DT/parts
  for (let n = 0; n < parts; n++) {
    const x = s.x, y = s.y, z = s.z
    s.x += s.vx*h; s.y += s.vy*h; s.z += s.vz*h
    if (inside(terrain, s.x, s.y, s.z) > 0) {
      if (!w.bounce) return "hit"
      const o = outward(terrain, s.x, s.y, s.z), into = s.vx*o.x + s.vy*o.y + s.vz*o.z
      s.x = x; s.y = y; s.z = z
      if (into < 0) {
        const back = into*(w.grip+w.bounce)
        s.vx = s.vx*w.grip - back*o.x
        s.vy = s.vy*w.grip - back*o.y
        s.vz = s.vz*w.grip - back*o.z
      }
      if (s.vx*s.vx + s.vy*s.vy + s.vz*s.vz < .25) { s.vx = s.vy = s.vz = 0; s.resting = true }
      return ""
    }
    for (const u of units) {
      if (!u.alive || w.bounce) continue
      const d = reach(u, s.x, s.y, s.z)
      if (u.id === s.owner && !s.clear) { if (d > .3) s.clear = true; continue }   // it starts inside whoever fired it
      if (d < .1) return "hit"
    }
  }
  if (w.burst && s.age > 12 && s.vy < 0 && inside(terrain, s.x, s.y-w.burst, s.z) > 0) return "hit"
  return s.y < -5 || Math.abs(s.x) > 150 || Math.abs(s.z) > 150 || s.age > 1800 ? "out" : ""
}

/** Flies a copy to its first explosion, or to where a digger enters the ground. */
export function trace(game, unit, fire, points) {
  const s = launch(unit, fire)
  if (points) points.push({x: s.x, y: s.y, z: s.z})
  for (;;) {
    const end = fly(game.terrain, game.units, game.wind, s)
    if (points && (end || s.age%3 === 0)) points.push({x: s.x, y: s.y, z: s.z})
    if (end) return {end, x: s.x, y: s.y, z: s.z}
  }
}
