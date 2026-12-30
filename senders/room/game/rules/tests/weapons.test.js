// The big weapons, the newer hand weapons, collapse and fire.
import test from "node:test"
import assert from "node:assert/strict"
import {command, createGame, preview, restore, snapshot, step, stray} from "../index.js"
import {inside} from "../terrain.js"
import {BASE, CALM, JET, TECH, WEAPONS, spec} from "../settings.js"
import {strength} from "../shots.js"
import {TEAMS, act, flat, lab, nextTurn, only, unit, until} from "./helpers.js"

const guns = (list, game) => { game.stations = list.map((s, n) => ({id: "g" + (n+1), y: 10, yaw: 0, pitch: 0, rounds: 2, owner: null, carried: false, since: 0, vy: 0, ...s})) }
const back = game => { act(game, "endTurn"); for (nextTurn(game); game.active !== "a1"; nextTurn(game)) act(game, "endTurn") }

test("a big weapon is taken from close by, then fired from anywhere", () => {
  const game = lab(flat(10)), u = unit(game, "a1")
  guns([{weapon: "siege", x: -10, z: 0}], game)
  assert.equal(act(game, "take").reason, "no-station")
  assert.equal(act(game, "weapon", {name: "siege"}).reason, "no-station")
  act(game, "walk", {x: -11.5, z: 0}); until(game, g => !g.target)
  assert.ok(act(game, "take").ok)
  assert.equal(u.weapon, "siege")
  back(game)
  act(game, "walk", {x: -22, z: 0}); until(game, g => !g.target)
  assert.ok(u.x < -20)
  assert.ok(act(game, "fire", {yaw: Math.PI/2, pitch: .6, power: .8}).ok)
  const [shot] = only(step(game), "fired")
  assert.ok(Math.abs(shot.x+10) < .1 && shot.id === "a1", "starts at the gun")
  assert.equal(game.stations[0].rounds, 1)
})

test("a big weapon is lifted, carried, and put down from the next turn on", () => {
  const game = lab(flat(10)), u = unit(game, "a1"), [s] = (guns([{weapon: "rail", x: -19, z: 0}], game), game.stations)
  assert.equal(act(game, "lift").reason, "no-station")
  act(game, "take")
  assert.ok(act(game, "lift").ok)
  assert.equal(act(game, "weapon", {name: "rail"}).reason, "carried")
  assert.equal(act(game, "place").reason, "too-soon")
  act(game, "walk", {x: -13, z: 0}); until(game, g => !g.target)
  assert.ok(Math.abs(s.x-u.x) < .1)
  back(game)
  assert.ok(act(game, "place").ok)
  assert.ok(s.x > -13 && !s.carried && u.weapon === "rail")
  assert.deepEqual(only(step(game), "station").map(e => e.what), ["placed"])
})

test("a big weapon can be taken over, runs empty, drops when its carrier dies and falls with the ground", () => {
  const game = lab((x, y) => x > 15 ? -1 : 10-y, {b1: [-16, 0], b2: [-16, 10]}), [s] = (guns([{weapon: "salvo", x: -18, z: 0, rounds: 1}], game), game.stations)
  act(game, "take"); act(game, "endTurn"); nextTurn(game)
  assert.equal(game.active, "b1")
  assert.ok(act(game, "take").ok)
  assert.deepEqual([s.owner, unit(game, "a1").station, unit(game, "a1").weapon], ["b1", null, "rocket"])
  act(game, "fire", {yaw: Math.PI/2, pitch: .4, power: 1})
  assert.equal(only(step(game), "fired").length, WEAPONS.salvo.fan.length)
  until(game, g => g.phase === "aim")
  assert.equal(act(game, "weapon", {name: "salvo"}).reason, "no-station")
  while (game.active !== "b1") { act(game, "endTurn"); nextTurn(game) }
  const b1 = unit(game, "b1")
  Object.assign(b1, {x: s.x+1, y: s.y, z: s.z})
  assert.ok(act(game, "lift").ok)
  b1.y = -1; b1.falling = true
  act(game, "endTurn"); until(game, g => !b1.alive)
  assert.ok(!s.carried && s.owner === null)
  s.x = 20
  const events = until(game, g => !g.stations.length)
  assert.equal(only(events, "station").at(-1).what, "lost")
})

test("every soldier has a mortar, and it lobs over a wall that stops a rocket", () => {
  const game = lab((x, y) => Math.max(10-y, Math.min(1-Math.abs(x), 18-y)), {b1: [10, 0]}), low = {id: "a1", yaw: Math.PI/2, pitch: .3, power: .68}
  assert.ok(preview(game, low).at(-1).x < 0)
  assert.ok(act(game, "weapon", {name: "mortar"}).ok)
  const end = preview(game, low).at(-1)
  assert.ok(end.x > 5, `${end.x}`)
  act(game, "fire", low)
  const boom = only(until(game, (g, e) => only(e, "exploded").length), "exploded")[0]
  assert.ok(Math.hypot(boom.x-end.x, boom.y-end.y) < .1, "the aim line is true")
})

test("loadouts: what is packed, how strong it is, and what a team earns", () => {
  const teams = [{name: "One", loadout: {pulse: 2, rocket: 3}}, {name: "Two"}], game = createGame({seed: 1, teams})
  assert.deepEqual(game.teams[0].loadout, {rocket: 3, mortar: 1, pulse: 2})
  assert.equal(act(game, "weapon", {name: "digger"}).reason, "not-packed")
  assert.ok(act(game, "weapon", {name: "pulse"}).ok && act(game, "weapon", {name: "mortar"}).ok)
  for (const loadout of [{flak: 4}, {flak: 0}, {flak: 1.5}, {toString: 1}, {flak: 1, pulse: 1, digger: 1}, null, 3]) assert.throws(() => createGame({seed: 1, teams: [{name: "One", loadout}, {name: "Two"}]}))
  const harm = loadout => {
    const g = lab(flat(10), {b1: [-14, 0], b2: [20, -10]}, {teams: [{name: "One", loadout}, {name: "Two"}]})
    g.wood = []
    act(g, "fire", {yaw: Math.PI/2, pitch: .05, power: 1})
    const events = nextTurn(g)
    assert.equal(g.teams[0].points, only(events, "damaged").filter(e => e.id[0] === "b").reduce((n, e) => n+e.amount, 0))
    assert.equal(g.teams[1].points, 0)
    return only(events, "damaged").filter(e => e.id === "b1" && e.cause === "blast")[0].amount
  }
  assert.ok(harm({rocket: 3}) > harm({rocket: 1}))
  const end = lab(flat(10), {b1: [-14, 0], b2: [-14, 1.5]})
  end.wood = []
  for (const id of ["b1", "b2"]) unit(end, id).health = 5
  act(end, "fire", {yaw: Math.PI/2, pitch: .05, power: 1})
  until(end, g => g.phase === "over")
  assert.equal(end.teams[0].points, 5+5+25+25+50)
})

test("a base stands until its health is gone, and its team can no longer research", () => {
  let game = createGame({seed: 2, teams: TEAMS, size: 4})
  assert.equal(game.units.length, 8)
  const b = game.bases[1], me = unit(game, "a1"), high = b.y+BASE.height
  const bomb = () => {
    Object.assign(me, {x: b.x-9, y: high+3, z: 0, health: 100})
    act(game, "fire", {yaw: Math.PI/2, pitch: -.35, power: 1})
    return nextTurn(game)
  }
  step(game)
  const events = bomb()
  assert.ok(only(events, "baseHit")[0].amount > 30 && b.health < BASE.health, `${b.health}`)
  assert.equal(game.teams[0].points >= BASE.health-b.health, true)
  assert.ok(inside(game.terrain, b.x, b.y+1, b.z) > 0, "nothing digs into it")
  b.health = 10
  game = restore(JSON.parse(JSON.stringify(snapshot(game))))
  const last = game.bases[1]
  while (game.active[0] !== "a") { act(game, "endTurn"); nextTurn(game) }
  Object.assign(unit(game, game.active), {x: b.x-9, y: high+3, z: 0, falling: false})
  act(game, "fire", {yaw: Math.PI/2, pitch: -.35, power: 1})
  nextTurn(game)
  assert.ok(!last.alive && game.phase === "aim" && inside(game.terrain, b.x, b.y+1.3, b.z) < 0)
  Object.assign(unit(game, game.active), {x: b.x-2.6, y: b.y, z: 0, falling: false})
  assert.equal(act(game, "research", {name: "walls"}).reason, "base-lost")
})

test("one operator stays at the base to research while the others play, and the first nuke wins", () => {
  const game = createGame({seed: 4, teams: TEAMS, size: 3}), [b] = game.bases, me = unit(game, "a1"), {lab} = game.teams[0]
  const work = name => act(game, "research", {name}), round = () => { for (const _ of [0, 1]) if (game.phase === "aim") { act(game, "endTurn"); nextTurn(game) } }
  game.wood = []
  step(game)
  Object.assign(me, {x: 6, y: 14, z: 0})
  assert.deepEqual([lab, work("walls").reason, act(game, "recall").reason], [null, "not-at-base", "no-researcher"])
  Object.assign(me, {x: b.x+2.6, y: b.y, z: b.z})
  assert.deepEqual([work("magic").reason, work("nuke").reason], ["bad-command", "needs-arms"])
  assert.ok(work("walls").ok && game.phase === "settle")
  nextTurn(game); act(game, "endTurn"); nextTurn(game)
  const seen = new Set()
  for (let n = 1; n < TECH.walls.turns; n++) { seen.add(game.active); round() }
  assert.equal(b.health, BASE.health+TECH.walls.health)
  assert.ok(work("arms").ok && game.phase === "aim", "a new subject costs nothing")
  const before = strength(game, unit(game, "a2"), "siege").damage
  // Finished work reaches one operator at a time, in a care package sent from the base.
  const send = (to, name) => act(game, "package", {to, name}).reason
  assert.deepEqual([send("a2", "arms"), send("a2", "walls"), send("b1", "arms")], ["not-researched", "bad-command", "unknown-unit"])
  while (game.teams[0].tech.arms < 2) { seen.add(game.active); round() }
  assert.equal(strength(game, unit(game, "a2"), "siege").damage, before)
  assert.deepEqual([send("a2", "arms"), send("a2", "arms"), send("a3", "arms"), game.phase], ["", "one-a-round", "", "aim"])
  assert.deepEqual([unit(game, "a2").kit.arms, unit(game, "a3").kit.arms, unit(game, "a1").kit.arms], [1, 1, 0])
  round()
  assert.deepEqual([send("a2", "arms"), send("a2", "arms")], ["", "has-it"])
  assert.ok(work("jet").ok)
  while (!game.teams[0].tech.jet) { seen.add(game.active); round() }
  assert.equal(unit(game, "a3").jets, 0)
  assert.deepEqual([send("a3", "jet"), unit(game, "a3").jets], ["", JET.flights])
  const away = {x: me.x, z: me.z}
  Object.assign(me, {x: 6, y: 14, z: 0})
  assert.equal(send("a2", "jet"), "not-at-base")
  Object.assign(me, {...away, y: b.y})
  while (game.phase !== "over") { seen.add(game.active); round(); assert.ok(game.turn < 80) }
  assert.ok(!seen.has("a1") && seen.has("a2") && seen.has("a3"), "the researcher takes no turns")
  assert.ok(strength(game, unit(game, "a2"), "siege").damage > before)
  assert.deepEqual([game.winner, game.teams[0].tech.nuke], [0, TECH.nuke.steps])

  const other = createGame({seed: 4, teams: TEAMS, size: 2}), home = other.bases[0]
  step(other)
  Object.assign(unit(other, "a1"), {x: home.x+2.6, y: home.y, z: home.z})
  act(other, "research", {name: "arms"}); nextTurn(other); act(other, "endTurn"); nextTurn(other)
  assert.equal(other.active, "a2")
  assert.ok(act(other, "recall").ok && !other.teams[0].lab)
  act(other, "endTurn"); nextTurn(other); act(other, "endTurn"); nextTurn(other)
  assert.equal(other.active, "a1")
})

test("flak goes off above the ground and pulse throws without much harm", () => {
  let game = lab(flat(10), {b1: [0, 0]})
  act(game, "weapon", {name: "flak"}); act(game, "fire", {yaw: Math.PI/2, pitch: .7, power: .6})
  const boom = only(until(game, (g, e) => only(e, "exploded").length), "exploded")[0]
  assert.ok(boom.y > 12 && boom.y < 13, `${boom.y}`)
  game = lab(flat(10), {b1: [-10, 0]})
  act(game, "weapon", {name: "pulse"}); act(game, "fire", {yaw: Math.PI/2, pitch: 0, power: .9})
  nextTurn(game)
  assert.ok(unit(game, "b1").health > 50 && unit(game, "b1").x > -7, `${unit(game, "b1").health} ${unit(game, "b1").x}`)
})

test("ground that is cut off falls apart, and floating rocks stay", () => {
  // a shelf held up by one thin pillar
  const game = lab((x, y, z) => Math.max(8-y, Math.min(.9-Math.max(Math.abs(x), Math.abs(z)), 14-y), Math.min(3-Math.max(Math.abs(x), Math.abs(z)), 14-y, y-12)))
  game.wood = []
  act(game, "fire", {yaw: Math.PI/2, pitch: .12, power: .95})
  const events = nextTurn(game), fell = only(events, "terrainChanged").filter(e => e.fell)
  assert.equal(fell.length, 1)
  assert.ok(fell[0].chunks.length && fell[0].fell.length)
  assert.ok(inside(game.terrain, 0, 13, 0) < 0 && inside(game.terrain, 10, 7, 0) > 0)
  for (let seed = 0; seed < 3; seed++) {
    const real = createGame({seed, teams: TEAMS})
    for (const r of real.terrain.plan.rocks) assert.ok(inside(real.terrain, r.x, r.y-1, r.z) > 0)
  }
})

test("wood burns, spreads, hurts and goes out", () => {
  const game = lab(flat(10), {b1: [2, 0]}), tree = {kind: "tree", y: 10, z: 0, size: 1, turn: 0, state: "whole", left: 0}
  const shot = {yaw: Math.PI/2, pitch: .7, power: .6}, {x} = preview(game, {id: "a1", ...shot}).at(-1)
  game.wood = [{...tree, id: "w1", x, z: 3.1}, {...tree, id: "w2", x: x+3.5, z: 3.1}, {...tree, id: "w3", x: x+14}]
  unit(game, "b1").z = 8
  act(game, "fire", shot)
  until(game, g => g.turn === 2)
  assert.equal(game.wood[0].state, "burning")
  assert.equal(game.wood[1].state, "burning")
  assert.equal(game.wood[2].state, "whole")
  Object.assign(unit(game, "b1"), {x: x+3.5, z: 4.2, y: 10, health: 5})
  act(game, "endTurn")
  assert.ok(only(until(game, g => !unit(g, "b1").alive), "died").some(e => e.cause === "fire"))
  for (let n = 0; n < 4; n++) { act(game, "endTurn"); nextTurn(game) }
  assert.deepEqual(game.wood.map(w => w.state), ["burnt", "burnt", "whole"])
})

test("maps come with big weapons and wood, the same after a snapshot", () => {
  for (let seed = 0; seed < 10; seed++) {
    const game = createGame({seed, teams: TEAMS})
    assert.deepEqual(game.stations.map(s => s.weapon).sort(), ["rail", "salvo", "salvo", "salvo", "siege", "siege", "siege"])
    assert.ok(game.wood.length > 12 && game.wood.filter(w => w.kind === "tree").length >= 4, `seed ${seed}: ${game.wood.length}`)
    for (const s of game.stations) assert.ok(game.units.every(u => Math.hypot(u.x-s.x, u.z-s.z) > 3), `seed ${seed}`)
    const again = restore(JSON.parse(JSON.stringify(snapshot(game))))
    assert.deepEqual([again.stations, again.wood], [game.stations, game.wood])
  }
})

test("twelve weapons, each with three tiers that change what it does", () => {
  assert.equal(Object.keys(WEAPONS).length, 12)
  const kinds = new Set()
  for (const name of Object.keys(WEAPONS)) for (const tier of [1, 2, 3]) kinds.add(JSON.stringify(spec(name, tier)))
  assert.equal(kinds.size, 36)
  const {siege, ...rest} = createGame({seed: 1, teams: [{name: "One", loadout: {seeker: 3, siege: 2}}, {name: "Two"}]}).teams[0].loadout
  assert.deepEqual([siege, rest], [2, {rocket: 1, mortar: 1, seeker: 3}])
  const shoot = (weapon, tier, places, fire, set = () => {}) => {
    const g = lab(flat(10), places, {teams: [{name: "One", loadout: {[weapon]: tier}}, {name: "Two"}]})
    set(g)
    assert.ok(act(g, "weapon", {name: weapon}).ok)
    assert.ok(act(g, "fire", {yaw: Math.PI/2, pitch: .8, power: .7, ...fire}).ok)
    const events = [...step(g), ...until(g, h => h.phase === "aim" || h.phase === "over")]
    return {g, events, boom: only(events, "exploded")}
  }
  const away = {b1: [15, 15], b2: [20, -15]}
  assert.equal(shoot("flak", 1, away).boom.length, 1)
  assert.equal(shoot("flak", 3, away).boom.length, 3)
  assert.equal(shoot("mortar", 3, away).boom.length, 2)
  const plain = shoot("rocket", 1, away).boom[0], land = shoot("seeker", 1, away).boom[0], foe = {b1: [land.x+1, 5], b2: [20, -15]}
  assert.ok(Math.abs(plain.z) < 1)
  const past = shoot("seeker", 1, foe).boom[0], sharp = shoot("seeker", 3, foe).boom[0]
  assert.ok(past.z > land.z+.5 && sharp.z >= past.z, `a seeker turns to an enemy: ${land.z} ${past.z} ${sharp.z}`)
  const hot = shoot("thermite", 1, {b1: [shoot("thermite", 1, away).boom[0].x, 1], b2: [20, -15]})
  assert.ok(only(hot.events, "damaged").some(e => e.id === "b1" && e.cause === "fire") && unit(hot.g, "b1").ablaze === 1)
})

test("taking time pays: a steady shot follows the aim line, a rushed one strays, and a dug-in operator suffers less", () => {
  const fire = {yaw: Math.PI/2, pitch: .8, power: .7}
  const off = set => {
    const g = lab(flat(10)), u = unit(g, "a1")
    set(g, u)
    const line = preview(g, {id: "a1", ...fire}).at(-1)
    act(g, "fire", fire)
    const [boom] = only(until(g, h => h.phase === "aim"), "exploded")
    return [stray(g, u), Math.hypot(boom.x-line.x, boom.z-line.z)]
  }
  const steady = off(() => {}), rushed = off(g => { g.walkLeft = 5 })
  assert.ok(steady[1] < .01 && rushed[1] > .05 && rushed[1] < 1.5, `${steady} ${rushed}`)
  const g = lab(flat(10), {b1: [-14, 0], b2: [20, -10]}), u = unit(g, "a1")
  assert.equal(stray(g, u), 0)
  g.walkLeft = 5
  assert.equal(stray(g, u), CALM.stray)
  u.waited = true
  assert.equal(stray(g, u), CALM.stray/2)
  const harm = dug => {
    const g = lab(flat(10), {b1: [-14, 0], b2: [20, -10]}), at = unit(g, "b1")
    at.dug = dug
    act(g, "fire", {yaw: Math.PI/2, pitch: 0, power: .6})
    until(g, h => h.phase === "settle")
    return 100-at.health
  }
  assert.ok(harm(true) < harm(false)*.75, "dug in")
  const quiet = lab(flat(10))
  act(quiet, "endTurn"); nextTurn(quiet)
  assert.ok(unit(quiet, "a1").dug)
  while (quiet.active !== "a1") { act(quiet, "endTurn"); nextTurn(quiet) }
  assert.ok(!unit(quiet, "a1").dug && unit(quiet, "a1").waited)
})

test("a test game has everything unlocked for both teams", () => {
  const game = createGame({seed: 2, size: 1, test: true})
  assert.ok(game.teams.every(t => Object.keys(WEAPONS).every(n => t.loadout[n] === 3) && !t.computer))
  assert.ok(game.units.every(u => u.jets === JET.flights && u.kit.arms === 2 && u.kit.jet))
})

test("a test game has no time limit and walking never runs out", () => {
  const game = createGame({seed: 2, size: 1, test: true}), u = game.units[0]
  let far = 0
  for (let n = 0; n < 60*60; n++) {
    if (n%240 === 0) command(game, {type: "walk", id: u.id, x: u.x+(n%480 ? -3 : 3), z: u.z})
    const x = u.x, z = u.z
    step(game)
    far += Math.hypot(u.x-x, u.z-z)
  }
  assert.ok(game.turn === 1 && game.phase === "aim" && far > 15, `turn ${game.turn}, ${far} m`)
  assert.ok(restore(JSON.parse(JSON.stringify(snapshot(game)))).test)
})

test("another operator can take the turn until someone moved, in a test game always", () => {
  const game = createGame({seed: 2, size: 3, teams: TEAMS})
  const pick = to => command(game, {type: "select", id: game.active, to})
  assert.equal(pick("b1").reason, "unknown-unit")
  unit(game, "a2").dug = true
  assert.ok(pick("a3").ok && game.active === "a3" && pick("a2").ok && game.active === "a2")
  assert.ok(unit(game, "a2").waited && !unit(game, "a2").dug)
  assert.ok(pick("a1").ok && unit(game, "a1").alive && unit(game, "a2").dug)
  unit(game, "a3").alive = false
  assert.equal(pick("a3").reason, "dead")
  game.teams[0].lab = {id: "a2", name: "walls", left: 1}
  assert.equal(pick("a2").reason, "researching")
  game.teams[0].lab = null
  game.walkLeft -= 1
  assert.equal(pick("a2").reason, "already-moved")
  game.test = true
  assert.ok(pick("a2").ok && game.walkLeft === 10)
  assert.ok(step(game).some(e => e.type === "selected" && e.id === "a2"))
})
