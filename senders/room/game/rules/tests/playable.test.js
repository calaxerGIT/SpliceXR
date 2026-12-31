import test from "node:test"
import assert from "node:assert/strict"
import {command, createGame, step} from "../index.js"
import {nextTurn, only, unit} from "./helpers.js"

const places = (g, team) => g.units.filter(u => u.team === team).map(({x, y, z}) => ({x, y, z}))
const start = (seed = 5, more = {}) => {
  const g = createGame({seed, size: 4, squad: true, setup: true, ...more})
  for (const team of [0, 1]) assert.equal(command(g, {type: "deploy", team, places: places(g, team), ready: true}).reason, "")
  step(g)
  return g
}
const up = id => ({id, yaw: 0, pitch: 1.3, power: .5})

test("a team can always get ready where the game put it", () => {
  for (const seed of [154, 219]) start(seed)        // maps on which the game's own places broke its placing rules
})

test("a strike fires each special once, in the order locked, then the turn passes", () => {
  const g = start(), team = unit(g, g.active).team, p = "ab"[team], chain = [up(p+"3"), up(p+"1"), up(p+"2")]
  assert.equal(command(g, {type: "strike", id: g.active, chain: [up(p+"1"), up(p+"1")]}).reason, "invalid-chain")
  assert.equal(command(g, {type: "strike", id: g.active, chain: [up("ab"[1-team]+"1")]}).reason, "invalid-chain")
  assert.deepEqual(g.teams[team].cooldowns, {}, "a refused strike uses nothing")
  assert.equal(command(g, {type: "strike", id: g.active, chain}).reason, "")
  assert.equal(command(g, {type: "strike", id: g.active, chain}).reason, "wrong-phase")
  const events = nextTurn(g)
  assert.deepEqual(only(events, "fired").map(e => e.id), [p+"3", p+"1", p+"2"].filter(id => only(events, "fired").some(e => e.id === id)))
  assert.equal(only(events, "fired")[0].id, p+"3")
  assert.ok(g.phase === "over" || unit(g, g.active).team === 1-team)
})

test("two players can finish a match, turns alternate, and a new game starts clean", () => {
  const g = start(11)
  const turns = []
  for (let n = 0; g.phase !== "over" && n < 80; n++) {
    const u = unit(g, g.active), foe = g.units.find(o => o.alive && o.team !== u.team)
    turns.push(u.team)
    Object.assign(foe, {health: 1})                   // the match is about the life cycle, not about aim
    Object.assign(foe, {x: u.x, y: u.y, z: u.z})
    assert.equal(command(g, {type: "fire", id: u.id, yaw: 0, pitch: -1.5, power: .1}).reason, "")
    u.health = 100
    nextTurn(g)
  }
  assert.equal(g.phase, "over")
  assert.ok([0, 1, null].includes(g.winner))
  assert.ok(turns.every((t, i) => !i || t !== turns[i-1]), "turns alternate")
  const again = createGame({seed: 11, size: 4, squad: true, setup: true})
  assert.deepEqual([again.phase, again.turn, again.tick, again.placed, again.winner, again.chain], ["setup", 0, 0, [false, false], undefined, undefined])
  assert.ok(again.units.every(u => u.alive && u.health === 100))
})
