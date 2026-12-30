// The big weapons, the newer hand weapons, collapse and fire.
import test from "node:test"
import assert from "node:assert/strict"
import {createGame, preview, restore, snapshot, step} from "../index.js"
import {inside} from "../terrain.js"
import {WEAPONS} from "../settings.js"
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
    assert.deepEqual(game.stations.map(s => s.weapon).sort(), ["rail", "salvo", "salvo", "siege", "siege"])
    assert.ok(game.wood.length > 12 && game.wood.filter(w => w.kind === "tree").length >= 4, `seed ${seed}: ${game.wood.length}`)
    for (const s of game.stations) assert.ok(game.units.every(u => Math.hypot(u.x-s.x, u.z-s.z) > 3), `seed ${seed}`)
    const again = restore(JSON.parse(JSON.stringify(snapshot(game))))
    assert.deepEqual([again.stations, again.wood], [game.stations, game.wood])
  }
})
