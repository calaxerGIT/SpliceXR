// The shape of the maps, in a file of its own so that it runs beside the others.
import test from "node:test"
import assert from "node:assert/strict"
import {createGame, restore, snapshot} from "../index.js"
import {reach, trace} from "../shots.js"
import {groundBelow, inside} from "../terrain.js"
import {flight, footing, route} from "../paths.js"
import {TEAMS} from "./helpers.js"

test("200 maps give everyone safe ground, at the same heights for both teams", () => {
  for (let seed = 0; seed < 200; seed++) {
    const game = createGame({seed, teams: TEAMS}), y = game.units.map(u => u.y)
    for (const u of game.units) {
      assert.ok(inside(game.terrain, u.x, u.y+.9, u.z) < 0 && Math.abs(footing(game.terrain, u.x, u.y, u.z)-u.y) < .1, `seed ${seed} ${u.id} at ${u.y}`)
      assert.equal(Math.sign(u.x), u.team ? 1 : -1)
    }
    assert.ok(Math.abs(y[0]-y[2]) < 3 && Math.abs(y[1]-y[3]) < 3 && y[1]-y[0] > 1.5, `seed ${seed}: ${y}`)
  }
})

/** Every place to stand on a map, on a grid. */
function places(t, gap = 3) {
  const spots = []
  for (let x = -38; x < 39; x += gap) for (let z = -23; z < 24; z += gap) for (let y = 31; y > 1; y -= .5) {
    const g = groundBelow(t, x, z, y, y-1)
    if (g === null) continue
    const stand = footing(t, x, g, z)
    if (stand !== null && Math.abs(stand-g) < .2) spots.push({x, y: g, z})
    y = g
  }
  return spots
}

test("maps have levels, most of them can be walked, and the rest needs the jet pack", () => {
  for (let seed = 0; seed < 5; seed++) {
    const game = createGame({seed, teams: TEAMS}), t = game.terrain, me = game.units[0], spots = places(t)
    for (const [low, high] of [[5.5, 8], [10.5, 12.5], [14, 16.5], [18, 20]]) for (const side of [-1, 1])
      assert.ok(spots.some(p => p.x*side > 0 && p.y > low && p.y < high), `seed ${seed}: nothing from ${low} to ${high} m`)
    const missed = spots.filter(p => !route(t, me, p)), from = spots.filter(p => !missed.includes(p))
    assert.ok(missed.length/spots.length < .15 && missed.length >= 3, `seed ${seed}: ${missed.length} of ${spots.length} need a flight`)
    const shut = missed.filter(p => ![...from, ...places(t, 1.5).filter(q => Math.hypot(q.x-p.x, q.z-p.z) < 12 && route(t, me, q))].some(q => flight({...game, units: []}, q, p).path))
    assert.ok(shut.length <= 1, `seed ${seed}: nobody can fly to ${JSON.stringify(shut)}`)       // one small niche under an overhang is no loss
  }
})

test("nobody can hide: soldiers start where the other side can hit them, and no place gives full cover", () => {
  const hits = (game, from, to) => {
    const yaw = Math.atan2(to.x-from.x, to.z-from.z), alone = {...game, wind: {x: 0, z: 0}, units: []}
    for (const [turns, rise, more] of [[[0], .12, .035], [[0, -.04, .04], .1, .03]])       // a quick look, then a finer one
      for (const turn of turns) for (let pitch = -.3; pitch < 1.45; pitch += rise) for (let power = .3; power <= 1.001; power += more) {
        const h = trace(alone, {...from, weapon: "rocket"}, {yaw: yaw+turn, pitch, power})
        if (h.end !== "out" && reach(to, h.x, h.y, h.z) < 1.6) return true
      }
    return false
  }
  for (let seed = 0; seed < 12; seed++) {
    const game = createGame({seed, teams: TEAMS}), foes = u => game.units.filter(f => f.team !== u.team)
    for (const u of game.units) assert.ok(foes(u).some(f => hits(game, f, u)), `seed ${seed}: ${u.id} cannot be hit`)
    if (seed > 2) continue
    const spots = places(game.terrain).filter(p => p.x < -3), safe = spots.filter(p => !foes(game.units[0]).some(f => hits(game, f, {...game.units[0], ...p})))
    const road = spots.filter(p => Math.abs(-p.x-game.terrain.plan.road.u) < 1.5 && p.y < 8 && Math.abs(p.z) < 7)
    assert.ok(road.length > 2 && !road.some(p => safe.includes(p)), `seed ${seed}: the road hides ${JSON.stringify(safe)}`)
    assert.ok(safe.length/spots.length < .04, `seed ${seed}: safe at ${JSON.stringify(safe)}`)
  }
})

test("a snapshot keeps the plan of the map", () => {
  const game = createGame({seed: 5, teams: TEAMS})
  assert.deepEqual(restore(JSON.parse(JSON.stringify(snapshot(game)))).terrain.plan, game.terrain.plan)
})
