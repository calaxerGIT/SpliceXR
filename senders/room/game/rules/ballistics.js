// What a fire-control computer would say about an aim. It flies the same shot as the game does, so it never lies about the path,
// and it changes nothing. The page shows these numbers; the rules do not need them.
import {inside} from "./terrain.js"
import {fly, launch} from "./shots.js"
import {gun} from "./stations.js"
import {DT, WIND, spec} from "./settings.js"

export const STRONG = WIND*.7                   // wind that counts as high, after what the weapon shrugs off
export const MILS = 6400/(2*Math.PI)
const flat = (a, b) => Math.sqrt((a.x-b.x)**2 + (a.z-b.z)**2)

/** Compass bearing from `a` to `b` in degrees. North is -z, east is +x. */
export const bearing = (a, b) => (Math.atan2(b.x-a.x, a.z-b.z)*180/Math.PI + 360)%360

/** Whether a straight line between two points stays out of the ground. The last half metre at each end does not count. */
export function sees(terrain, a, b) {
  const dx = b.x-a.x, dy = b.y-a.y, dz = b.z-a.z, d = Math.sqrt(dx*dx + dy*dy + dz*dz)
  for (let s = .5; s < d-.5; s += .3) if (inside(terrain, a.x+dx*s/d, a.y+dy*s/d, a.z+dz*s/d) > 0) return false
  return true
}

function flight(game, from, aim, wind, points) {
  const s = launch(from, aim)
  let top = s.y
  points?.push({x: s.x, y: s.y, z: s.z})
  for (;;) {
    const end = fly(game.terrain, game.units, wind, s)
    top = Math.max(top, s.y)
    if (points && (end || s.age%3 === 0)) points.push({x: s.x, y: s.y, z: s.z})
    if (end) return {end, x: s.x, y: s.y, z: s.z, rising: s.vy > 0, seconds: s.age*DT, top}
  }
}

/** {arc, from, to, end, lands, range, bearing, seconds, apex, drift, windy, sees, blocked} for this unit's gun and this aim.
    drift: metres between where it lands with and without wind. blocked: ground stops it close by or while it still climbs. */
export function solve(game, u, aim) {
  const from = gun(game, u), w = spec(from.weapon, from.tier), arc = [], hit = flight(game, from, aim, game.wind, arc), start = arc[0]
  const calm = flight(game, from, aim, {x: 0, z: 0}), push = Math.sqrt(game.wind.x**2 + game.wind.z**2)*w.wind, range = flat(start, hit)
  return {arc, from: start, to: {x: hit.x, y: hit.y, z: hit.z}, end: hit.end, lands: hit.end !== "out", range, bearing: bearing(start, hit), seconds: hit.seconds, apex: hit.top-start.y,
    drift: flat(hit, calm), windy: push >= STRONG, sees: hit.end !== "out" && sees(game.terrain, start, {x: hit.x, y: hit.y+.6, z: hit.z}),
    blocked: hit.end === "hit" && (range < 3 || hit.rising && !w.burst)}
}

/** Places along an arc where the shot has covered another `every` metres over the ground. */
export function marks(arc, every = 5) {
  const list = [], a = arc[0]
  for (let n = 1, next = every; n < arc.length; n++) {
    const was = flat(a, arc[n-1]), now = flat(a, arc[n])
    for (; now >= next && now > was; next += every) {
      const k = (next-was)/(now-was), p = arc[n-1], q = arc[n]
      list.push({metres: next, x: p.x+(q.x-p.x)*k, y: p.y+(q.y-p.y)*k, z: p.z+(q.z-p.z)*k})
    }
  }
  return list
}
