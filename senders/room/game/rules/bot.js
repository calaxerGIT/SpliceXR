// A simple computer opponent. It tries a few shots each step so no single step is slow, keeps the best, adds a
// small error and fires. Its thinking lives on the game, so a snapshot can be taken in the middle of it.
import {gap, reach, strength, trace} from "./shots.js"
import {flight, route} from "./paths.js"
import {atan2, clamp, random} from "./math.js"
import {gun, near, ready, stationOf} from "./stations.js"
import {atHome, barred, homeOf, kept, PACKED} from "./research.js"
import {LEVELS} from "./settings.js"

const EACH = 4, ARMS = ["rocket", "grenade", "mortar", "flak", "seeker", "thermite", "breaker"], PITCHES = [.15, .4, .65, .85, 1.05, 1.25], POWERS = [.35, .45, .53, .6, .67, .74, .81, .88, .95, 1], TURNS = [0, -.12, .12]
const EVERY = PITCHES.length*POWERS.length*TURNS.length, REFINE = 60

/** The next command for a computer team, or null while it thinks or walks. */
export function think(game, me) {
  const b = game.bot ??= {tried: 0, best: null, walked: false, looked: 0}
  if (game.target || game.climb || game.jet || me.falling) return null
  if (!b.tried) for (const to of [me, ...game.units]) for (const name of PACKED) if (!kept(game, me, to, name)) return {type: "package", id: me.id, to: to.id, name}
  const beside = near(game, me)
  if (beside && beside.id !== me.station && beside.rounds && !stationOf(game, me)?.rounds) return {type: "take", id: me.id}
  const own = stationOf(game, me), mine = ARMS.filter(n => game.teams[me.team].loadout[n] && !ready(game, me, n)).slice(0, 4), arms = own && !ready(game, me, own.weapon) ? [own.weapon, ...mine] : mine, GRID = arms.length*EVERY
  const foes = game.units.filter(u => u.alive && u.team !== me.team)
  const far = u => (u.x-me.x)**2 + (u.z-me.z)**2
  const hold = game.bases.find(b => b.alive && b.team !== me.team && b.health < 150)      // a weak base is worth more than a soldier
  const foe = hold ?? foes.reduce((a, u) => far(u) < far(a) ? u : a)
  if (b.tried < GRID+REFINE) {
    for (let n = 0; n < EACH && b.tried < GRID+REFINE; n++, b.tried++) {
      const fire = candidate(game, b, me, foe, arms, GRID)
      const score = judge(game, me, foe, fire)
      if (!b.best || score > b.best.score) b.best = {score, fire}
    }
    return null
  }
  const {score, fire} = b.best, home = homeOf(game, me)
  const crew = game.units.filter(u => u.alive && u.team === me.team).length
  if (!game.teams[me.team].lab && atHome(game, me) && (score < 18 || crew > 2)) {      // one stays at the base and works
    const name = home.health < 150 ? ["walls", "arms", "nuke"] : random(game) < .3 ? ["jet", "arms", "nuke", "walls"] : ["arms", "nuke", "walls", "jet"], next = name.find(n => !barred(game, me, n))
    if (next) return {type: "research", id: me.id, name: next}
  }
  if (score < 5 && !b.walked && game.walkLeft > 2) {   // nothing hits from here, so look from somewhere else, or fetch a big weapon
    Object.assign(b, {tried: 0, best: null, walked: true})
    const s = game.stations.filter(s => s.rounds && !s.carried && !s.owner && Math.sqrt(far(s)) < 14).sort((p, q) => far(p)-far(q))[0]
    if (s && route(game.terrain, me, s, game.units)) return {type: "walk", id: me.id, x: s.x, y: s.y, z: s.z}
    if (home?.alive && !game.teams[me.team].lab && Math.sqrt(far(home)) < 24 && !b.home) {
      const door = {x: home.x+(me.team ? -2.6 : 2.6), y: home.y, z: home.z}
      b.home = true
      if (route(game.terrain, me, door, game.units)) return {type: "walk", id: me.id, ...door}
    }
    return {type: "walk", id: me.id, x: me.x + (random(game)-.5)*16, z: me.z + (random(game)-.5)*16}
  }
  if (score < 5 && me.jets > 0 && game.flown !== game.turn && b.looked < 60) {     // still nothing: a flight to somewhere higher or nearer
    for (let n = 0; n < 3; n++) {
      b.looked++
      const x = me.x+(random(game)-.5)*24, y = me.y-3+random(game)*12, z = me.z+(random(game)-.5)*24
      if (!flight(game, me, {x, y, z}).path) continue
      Object.assign(b, {tried: 0, best: null, looked: 99})
      return {type: "jet", id: me.id, x, y, z}
    }
    return null
  }
  if (score < -40) return {type: "endTurn", id: me.id}
  if (me.weapon !== fire.weapon) return {type: "weapon", id: me.id, name: fire.weapon}
  const off = size => (random(game)+random(game)-1)*size*LEVELS[game.teams[me.team].level]
  return {type: "fire", id: me.id, yaw: fire.yaw+off(.1), pitch: fire.pitch+off(.05), power: clamp(fire.power+off(.07), 0, 1)}
}

function candidate(game, b, me, foe, arms, GRID) {
  let n = b.tried
  if (n >= GRID) {
    const f = b.best.fire, off = size => (random(game)*2-1)*size
    return {weapon: f.weapon, yaw: f.yaw+off(.08), pitch: clamp(f.pitch+off(.1), -1.5, 1.5), power: clamp(f.power+off(.05), .1, 1)}
  }
  const pick = list => { const v = list[n%list.length]; n = Math.floor(n/list.length); return v }
  const turn = pick(TURNS), power = pick(POWERS), pitch = pick(PITCHES)
  const weapon = pick(arms), from = gun(game, me, weapon)
  return {weapon, yaw: atan2(foe.x-from.x, foe.z-from.z)+turn, pitch, power}
}

function judge(game, me, foe, fire) {
  const hit = trace(game, gun(game, me, fire.weapon), fire), w = strength(game, me, fire.weapon)
  if (hit.end === "out") return -30
  let score = -Math.min(25, reach(foe, hit.x, hit.y, hit.z))*.5
  for (const u of game.units) {
    if (!u.alive) continue
    const amount = Math.min(u.health, w.damage*(w.fan ? 2 : 1)*Math.max(0, 1-reach(u, hit.x, hit.y, hit.z)/w.blast))
    score += u.team === me.team ? -2*amount : amount*(amount >= u.health ? 1.5 : 1)
  }
  for (const b of game.bases) if (b.alive) {
    const amount = Math.min(b.health, w.damage*(w.breach ?? 1)*(w.fan ? 2 : 1)*Math.max(0, 1-gap(b, hit.x, hit.y, hit.z)/w.blast))
    score += b.team === me.team ? -1.5*amount : amount*(amount >= b.health ? 4 : .8)
  }
  return score
}
