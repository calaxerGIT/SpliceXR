import test from "node:test"
import assert from "node:assert/strict"
import {createGame, command, step, preview, snapshot, restore} from "../index.js"
import {carve, groundBelow, inside} from "../terrain.js"
import {atan2, cos, sin} from "../math.js"
import {JET} from "../settings.js"
import {act, flat, lab, nextTurn, only, TEAMS, unit, until} from "./helpers.js"

const text = game => JSON.stringify(snapshot(game))

test("turn order alternates teams and units, and skips the dead", () => {
  const game = lab(flat(10)), order = []
  for (let n = 0; n < 5; n++) { order.push(game.active); assert.ok(act(game, "endTurn").ok); nextTurn(game) }
  assert.deepEqual(order, ["a1", "b1", "a2", "b2", "a1"])
  Object.assign(unit(game, "b2"), {alive: false, health: 0})
  const later = []
  for (let n = 0; n < 5; n++) { later.push(game.active); act(game, "endTurn"); nextTurn(game) }
  assert.deepEqual(later, ["b1", "a2", "b1", "a1", "b1"])
})

test("a turn lasts 45 seconds, and only while aiming", () => {
  const game = lab(flat(10))
  let n = 1                                  // lab took the first step
  while (game.phase === "aim") { step(game); n++ }
  assert.equal(n, 45*60)
  const [start] = only(nextTurn(game), "turnStarted")
  assert.deepEqual([start.id, start.team, start.seconds, start.walk], ["b1", 1, 45, 10])
})

test("bad commands are refused and change nothing", () => {
  const game = lab(flat(10), {}, {teams: [{name: "One"}, {name: "Two", computer: true}]}), before = text(game)
  const fire = {type: "fire", id: "a1", yaw: 0, pitch: .5, power: .5}
  const cases = [[null, "bad-command"], [undefined, "bad-command"], ["fire", "bad-command"], [{}, "bad-command"], [{type: "constructor", id: "a1"}, "bad-command"],
    [{type: "endTurn"}, "unknown-unit"], [{type: "endTurn", id: "zz"}, "unknown-unit"], [{type: "endTurn", id: "b1"}, "not-your-turn"],
    [{type: "endTurn", id: "a2"}, "not-your-turn"], [{type: "walk", id: "a1", x: NaN, z: 0}, "bad-command"], [{type: "walk", id: "a1", x: "1", z: 0}, "bad-command"],
    [{type: "weapon", id: "a1", name: "toString"}, "unknown-weapon"], [{type: "weapon", id: "a1", name: ["rocket"]}, "unknown-weapon"],
    [{...fire, power: 1.01}, "bad-command"], [{...fire, power: -.1}, "bad-command"], [{...fire, pitch: 2}, "bad-command"],
    [{...fire, yaw: Infinity}, "bad-command"], [{...fire, id: "b1"}, "not-your-turn"]]
  for (const [cmd, reason] of cases) assert.deepEqual(command(game, cmd), {ok: false, reason}, JSON.stringify(cmd))
  assert.deepEqual(preview(game, {...fire, id: "b1"}), [])
  assert.deepEqual(preview(game, null), [])
  assert.equal(text(game), before)

  assert.ok(command(game, fire).ok)
  for (const cmd of [fire, {type: "walk", id: "a1", x: 0, z: 0}, {type: "weapon", id: "a1", name: "digger"}, {type: "endTurn", id: "a1"}])
    assert.equal(command(game, cmd).reason, "wrong-phase")
  nextTurn(game)
  assert.equal(game.active, "b1")
  assert.equal(command(game, {type: "endTurn", id: "b1"}).reason, "computer-turn")
  game.phase = "over"
  assert.equal(command(game, {type: "endTurn", id: "b1"}).reason, "game-over")
})

test("walking is limited to 10 m a turn", () => {
  const game = lab(flat(10)), u = unit(game, "a1")
  act(game, "walk", {x: 0, z: 0})
  until(game, g => !g.target)
  assert.ok(Math.abs(u.x+10) < .01, `stopped at ${u.x}`)
  assert.equal(act(game, "walk", {x: 0, z: 0}).reason, "no-walk-left")
})

test("walking stops before a deep drop, at a wall and at other units, but climbs a small step", () => {
  const go = (solid, places = {}) => { const g = lab(solid, places); act(g, "walk", {x: 0, z: 0}); until(g, h => !h.target && !h.climb && !unit(h, "a1").hop); return unit(g, "a1") }
  const cliff = go((x, y) => Math.min(10-y, -17-x))
  assert.ok(cliff.x > -18 && cliff.x < -16.8 && cliff.y > 9.8, "cliff")
  const wall = go((x, y) => Math.max(10-y, Math.min(16-y, x+17)))
  assert.ok(wall.x < -16.9 && wall.y < 10.3, `wall ${wall.x} ${wall.y}`)
  assert.ok(go(flat(10), {a2: [-17, 0]}).x < -17.7, "unit")
  const ledge = go((x, y) => Math.max(10-y, Math.min(11-y, x+17)))
  assert.ok(ledge.x > -15 && Math.abs(ledge.y-11) < .1, `ledge ${ledge.x} ${ledge.y}`)
  const hop = go((x, y) => Math.max(10-y, Math.min(12-y, -17-x)))
  assert.ok(hop.x > -15 && Math.abs(hop.y-10) < .1 && hop.health === 100, `hop ${hop.x} ${hop.y}`)
})

test("operators climb walls of up to 4.8 m, which costs steps, and a route goes over them", () => {
  const cliff = (x, y) => Math.max(10-y, Math.min(14-y, x+17)), game = lab(cliff), u = unit(game, "a1")
  assert.ok(act(game, "walk", {x: -14, y: 14, z: 0}).ok)
  let slow = 0
  until(game, g => { slow += g.climb ? 1 : 0; return !g.target && !g.climb && !u.hop })
  assert.ok(Math.abs(u.y-14) < .1 && u.x > -16 && u.health === 100, `${u.x} ${u.y}`)
  assert.ok(slow > 120 && game.walkLeft < .1, `${slow} steps, ${game.walkLeft} m left`)
  const tired = lab(cliff), v = unit(tired, "a1")
  tired.walkLeft = 5
  act(tired, "walk", {x: -14, y: 14, z: 0})
  until(tired, g => !g.target && !g.climb)
  assert.ok(v.y < 10.3, "too tired to climb")
})

test("a rocket leaves a round crater and names exactly the chunks to redraw", () => {
  const game = lab(flat(10)), t = game.terrain, before = t.data.slice()
  act(game, "fire", {yaw: Math.PI/2, pitch: .8, power: .7})
  const events = nextTurn(game), [boom] = only(events, "exploded"), [cut] = only(events, "terrainChanged")
  assert.equal(only(events, "terrainChanged").length, 1)
  assert.deepEqual([cut.carve.x, cut.carve.y, cut.carve.z, cut.carve.radius], [boom.x, boom.y, boom.z, 2.5])
  assert.ok(Math.abs(groundBelow(t, boom.x, boom.z, 12, 12)-(boom.y-2.5)) < .1, "depth")
  assert.ok(Math.abs(groundBelow(t, boom.x+3.2, boom.z, 12, 12)-10) < .05, "the rim is untouched")
  const want = new Set()
  t.data.forEach((d, n) => {
    if (d === before[n]) return
    const i = n%t.nx, j = Math.floor(n/t.nx)%t.ny, k = Math.floor(n/t.nx/t.ny)
    for (let c = 0; c < t.cz; c++) for (let b = 0; b < t.cy; b++) for (let a = 0; a < t.cx; a++)
      if ([[i, a], [j, b], [k, c]].every(([s, q]) => s >= 16*q-1 && s <= 16*q+17)) want.add(a + t.cx*(b + t.cy*c))
  })
  assert.deepEqual(cut.chunks, [...want].sort((a, b) => a-b))
})

test("a digger makes a tunnel with ground left above it", () => {
  const game = lab((x, y) => Math.max(10-y, Math.min(20-y, x+12))), t = game.terrain
  act(game, "weapon", {name: "digger"})
  act(game, "fire", {yaw: Math.PI/2, pitch: .1, power: 1})
  const events = nextTurn(game), cuts = only(events, "terrainChanged"), [boom] = only(events, "exploded")
  assert.ok(cuts.length > 8 && boom.x > -5, `ends at ${boom.x}`)
  const from = cuts[0].carve, to = cuts.at(-1).carve
  for (let n = 0; n <= 10; n++) {
    const x = from.x+(to.x-from.x)*n/10, y = from.y+(to.y-from.y)*n/10
    assert.ok(inside(t, x, y, 0) < 0, "open inside")
    assert.ok(inside(t, Math.max(x, -10), y+4, 0) > 0, "solid above")
  }
})

test("carving empty space changes nothing", () => assert.deepEqual(carve(lab(flat(10)).terrain, 0, 25, 0, 3), []))

test("losing the ground hurts by height", () => {
  const drops = {}
  for (const height of [2, 6, 10]) {
    const game = lab((x, y) => Math.max(4-y, x < -10 ? Math.min(4+height-y, y-(4+height-1)) : -1)), u = unit(game, "a2")   // a thin shelf over a floor
    Object.assign(unit(game, "a1"), {x: 0, y: 4})
    carve(game.terrain, u.x, u.y-.5, u.z, 1.2)
    game.phase = "settle"
    Object.assign(u, {falling: true, vx: 0, vy: 0, vz: 0, peak: u.y, still: 0})
    const hits = only(nextTurn(game), "damaged")
    assert.ok(Math.abs(u.y-4) < .1, `landed at ${u.y}`)
    drops[height] = hits.reduce((sum, e) => sum+e.amount, 0)
    assert.ok(hits.every(e => e.cause === "fall" && e.id === "a2"))
  }
  assert.equal(drops[2], 0)
  assert.ok(Math.abs(drops[6]-24) <= 2 && Math.abs(drops[10]-56) <= 2, JSON.stringify(drops))
})

test("a blast under someone drops them into the crater", () => {
  const game = lab(flat(10), {b1: [0, 0]}), u = unit(game, "b1")
  act(game, "fire", {yaw: 0, pitch: -Math.PI/2, power: 1})       // at its own feet
  const events = nextTurn(game), self = only(events, "damaged").filter(e => e.id === "a1")
  assert.ok(self.length && unit(game, "a1").health < 60, "hurts the one who fired")
  assert.ok(events.some(e => e.type === "moved" && e.id === "a1" && e.falling))
  assert.ok(unit(game, "a1").y < 10)
  assert.equal(u.health, 100)
})

test("below the islands is death", () => {
  const game = lab((x, y) => Math.min(10-y, y-8.5)), u = unit(game, "a1")
  act(game, "fire", {yaw: 0, pitch: -Math.PI/2, power: 1})
  const events = nextTurn(game)
  assert.deepEqual(only(events, "died").map(e => [e.id, e.cause]), [["a1", "lost"]])
  assert.deepEqual([u.alive, u.health, game.active], [false, 0, "b1"])
})

test("wind pushes shots its own way, and grenades less", () => {
  const land = (wind, name) => {
    const game = lab(flat(10), {}, {wind})
    act(game, "weapon", {name})
    return preview(game, {id: "a1", yaw: Math.PI/2, pitch: .9, power: .7}).at(-1)
  }
  const calm = land({x: 0, z: 0}, "rocket"), side = land({x: 0, z: 2}, "rocket"), back = land({x: -2, z: 0}, "rocket")
  assert.ok(Math.abs(calm.z) < 1e-6 && side.z > 3 && back.x < calm.x-3)
  assert.ok(land({x: 0, z: 2}, "grenade").z < side.z/2)
  const game = createGame({seed: 5, teams: TEAMS}), winds = []
  for (let n = 0; n < 8; n++) { winds.push(game.wind.x, game.wind.z); act(game, "endTurn"); nextTurn(game) }
  assert.equal(new Set(winds).size, 16)
  assert.ok(winds.every(w => Math.abs(w) <= 3))
})

test("a grenade bounces and goes off after 3 seconds", () => {
  const game = lab(flat(10))
  act(game, "weapon", {name: "grenade"})
  act(game, "fire", {yaw: Math.PI/2, pitch: .6, power: .5})
  const events = nextTurn(game), shot = events.filter(e => e.kind === "shot"), ups = shot.filter((e, n) => n > 1 && e.y > shot[n-1].y && shot[n-1].y <= shot[n-2].y)
  assert.ok(ups.length >= 2, "bounces")
  assert.equal(shot.length, 180)
  assert.equal(only(events, "exploded").length, 1)
})

test("the preview is the path the shot takes", () => {
  for (const name of ["rocket", "grenade", "digger"]) {
    const game = createGame({seed: 12, teams: TEAMS})
    act(game, "weapon", {name})
    const fire = {yaw: 1.4, pitch: .8, power: .75}, before = text(game), path = preview(game, {id: "a1", ...fire})
    assert.equal(text(game), before)
    act(game, "fire", fire)
    const shot = until(game, g => g.phase !== "shot").filter(e => e.kind === "shot")
    path.slice(1, -1).forEach((p, n) => { const e = shot[n*3+2]; assert.deepEqual(p, {x: e.x, y: e.y, z: e.z}) })
    assert.ok(path.length > 5)
  }
})

test("the last team standing wins, and nobody left is a draw", () => {
  const game = lab(flat(10), {b1: [-20, 2.5]})
  Object.assign(unit(game, "b2"), {alive: false, health: 0})
  unit(game, "b1").health = 1
  const end = g => only(until(g, h => h.phase === "over"), "gameOver")
  act(game, "fire", {yaw: 0, pitch: -.3, power: 1})
  const won = end(game)
  assert.deepEqual([won.length, won[0].winner, game.winner], [1, 0, 0])
  assert.deepEqual(step(game), [])

  const draw = lab(flat(10), {b1: [-20, 2.5]})
  for (const id of ["a2", "b2"]) Object.assign(unit(draw, id), {alive: false, health: 0})
  unit(draw, "a1").health = unit(draw, "b1").health = 1
  act(draw, "fire", {yaw: 0, pitch: -.3, power: 1})
  assert.equal(end(draw)[0].winner, null)
})

test("snapshot and restore continue exactly, in the middle of anything", () => {
  for (const name of ["rocket", "grenade", "digger"]) for (const wait of [1, 25, 70, 110]) {
    const game = createGame({seed: 21, teams: TEAMS})
    act(game, "weapon", {name})
    act(game, "fire", {yaw: 1.5, pitch: .7, power: .8})
    for (let n = 0; n < wait; n++) step(game)
    const twin = restore(JSON.parse(text(game)))
    assert.equal(text(twin), text(game))
    for (let n = 0; n < 900; n++) assert.equal(JSON.stringify(step(twin)), JSON.stringify(step(game)))
    assert.equal(text(twin), text(game))
  }
  const game = createGame({seed: 3, teams: TEAMS})      // before the first step, with the first event waiting
  assert.equal(only(step(restore(snapshot(game))), "turnStarted").length, 1)
})

test("snapshots do not share memory, and bad ones are refused", () => {
  const game = createGame({seed: 3, teams: TEAMS}), data = snapshot(game), kept = JSON.stringify(data)
  act(game, "fire", {yaw: 0, pitch: -1, power: 1})
  nextTurn(game)
  assert.equal(JSON.stringify(data), kept)
  for (const bad of [null, {}, {...data, version: 99}, {...data, density: "AAAA"}, {...data, density: "%%%%"}, {...data, density: data.density.slice(0, -8)}])
    assert.throws(() => restore(bad))
})

test("the same seed gives the same game, another seed another", () => {
  assert.equal(text(createGame({seed: 9, teams: TEAMS})), text(createGame({seed: 9, teams: TEAMS})))
  assert.notEqual(text(createGame({seed: 9, teams: TEAMS})), text(createGame({seed: 10, teams: TEAMS})))
  assert.throws(() => createGame({seed: 1.5, teams: TEAMS}))
  assert.throws(() => createGame({seed: 1, teams: [{name: "Alone"}]}))
})

test("either team can start", () => {
  const game = createGame({seed: 4, teams: TEAMS, first: 1}), order = []
  for (let n = 0; n < 4; n++) { order.push(game.active); act(game, "endTurn"); nextTurn(game) }
  assert.deepEqual(order, ["b1", "a1", "b2", "a2"])
  for (const first of [2, -1, "1", null]) assert.throws(() => createGame({seed: 4, teams: TEAMS, first}))
})

test("a harder computer beats an easier one", () => {
  let wins = 0
  for (let seed = 1; seed <= 20; seed++) {
    const game = createGame({seed, first: seed%2, teams: [{name: "One", computer: true, level: "hard"}, {name: "Two", computer: true, level: "easy"}]})
    until(game, g => g.phase === "over", 60*60*20)
    wins += game.winner === 0
  }
  assert.ok(wins >= 15, `${wins} of 20`)
  for (const level of ["toString", "", 1, null]) assert.throws(() => createGame({seed: 1, teams: [{name: "One"}, {name: "Two", level}]}))
})

test("a tapped place on another level is reached along the ramps", () => {
  for (const seed of [1, 2, 3, 4]) {
    const game = createGame({seed, teams: TEAMS}), u = unit(game, "a1"), up = unit(game, "a2"), goal = {x: up.x+1, y: up.y, z: up.z}
    step(game)
    let turns = 0
    for (; Math.hypot(u.x-goal.x, u.z-goal.z) > .1; turns++) {
      assert.ok(turns < 60, `seed ${seed} stuck at ${u.x} ${u.y} ${u.z}`)
      assert.ok(act(game, "walk", goal).ok)
      until(game, g => !g.target && !g.climb && !u.hop)
      for (act(game, "endTurn"); game.phase !== "aim" || game.active !== "a1";) { step(game); if (game.phase === "aim" && game.active !== "a1") act(game, "endTurn") }
    }
    assert.ok(Math.abs(u.y-up.y) < 1 && u.health === 100, `seed ${seed}`)
  }
  const game = lab((x, y) => Math.max(10-y, Math.min(16-y, y-14, x-0)))
  assert.equal(act(game, "walk", {x: 5, y: 16, z: 0}).reason, "no-route")
  assert.equal(game.target, null)
})

test("the jet pack flies to a high ledge, once a turn and twice a game, and never through a roof", () => {
  const game = lab((x, y) => Math.max(10-y, Math.min(17-y, y-15, x+16))), u = unit(game, "a1")
  assert.equal(act(game, "jet", {x: -13, y: 17, z: 0}).reason, "no-jet")
  Object.assign(u, {jets: JET.flights, kit: {arms: 0, jet: 1}})
  assert.equal(act(game, "jet", {x: -12, y: NaN, z: 0}).reason, "bad-command")
  assert.equal(act(game, "jet", {x: 20, y: 10, z: 5}).reason, "too-far")
  assert.equal(act(game, "jet", {x: -12, y: 25, z: 0}).reason, "no-footing")
  assert.equal(act(game, "jet", {x: -20, y: 10, z: 10}).reason, "blocked")       // someone stands there
  assert.equal(u.jets, 2)
  assert.ok(act(game, "jet", {x: -13, y: 17, z: 0}).ok)
  assert.equal(act(game, "fire", {yaw: 0, pitch: 1, power: 1}).reason, "falling")
  const events = until(game, g => !g.jet)
  assert.deepEqual([only(events, "jet").length, only(events, "damaged").length, u.jets, u.falling, game.phase], [1, 0, 1, false, "aim"])
  assert.ok(Math.abs(u.x+13) < .01 && Math.abs(u.y-17) < .05, `${u.x} ${u.y}`)
  assert.equal(act(game, "jet", {x: -20, y: 10, z: 0}).reason, "flown")
  game.flown = 0
  assert.ok(act(game, "jet", {x: -20, y: 10, z: 0}).ok)
  until(game, g => !g.jet)
  assert.equal(act(game, "jet", {x: -20, y: 10, z: 0}).reason, "no-fuel")
  Object.assign(u, {x: 0, y: 10, jets: 3})
  game.flown = 0
  assert.equal(act(game, "jet", {x: 0, y: 17, z: 0}).reason, "blocked")
})

test("a turn that ends in the air drops the unit from there, and restore works in flight", () => {
  const game = lab(flat(10)), u = unit(game, "a1")
  u.jets = JET.flights
  u.peak = 30                                  // an old height must not count
  assert.ok(act(game, "jet", {x: -12, y: 10, z: 0}).ok)
  for (let n = 0; n < 40; n++) step(game)
  const twin = restore(JSON.parse(text(game)))
  for (let n = 0; n < 200; n++) assert.equal(JSON.stringify(step(twin)), JSON.stringify(step(game)))
  game.flown = 0
  assert.ok(act(game, "jet", {x: -20, y: 10, z: 0}).ok)
  until(game, () => u.x < -14)
  game.ticksLeft = 1
  assert.equal(only(nextTurn(game), "damaged").length, 0)
  assert.ok(!u.falling && Math.abs(u.y-10) < .1 && u.x < -12 && u.x > -20)
})

test("own trigonometry matches the built-in one", () => {
  for (let a = -20; a < 20; a += .0137) {
    assert.ok(Math.abs(sin(a)-Math.sin(a)) < 1e-12 && Math.abs(cos(a)-Math.cos(a)) < 1e-12)
    assert.ok(Math.abs(atan2(Math.sin(a), Math.cos(a))-Math.atan2(Math.sin(a), Math.cos(a))) < 1e-12)
  }
})

test("a computer with no shot walks first, then still ends its turn", () => {
  const game = lab((x, y) => Math.max(10-y, Math.min(y-13, 25-y), Math.min(2-Math.abs(x), 25-y)), {}, {teams: [{name: "One", computer: true}, {name: "Two"}]})   // a low roof, and a wall between the teams
  for (const u of game.units) u.y = groundBelow(game.terrain, u.x, u.z, 11.5, 5)
  const events = nextTurn(game)
  assert.ok(events.some(e => e.type === "moved" && e.id === "a1" && !e.falling), "walks")
  assert.equal(game.active, "b1")
  assert.ok(game.tick < 15*60, "does not wait for the clock")
})
