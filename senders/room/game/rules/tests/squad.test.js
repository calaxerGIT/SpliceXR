import test from "node:test"
import assert from "node:assert/strict"
import {command, createGame, idle, restore, snapshot, step, stray} from "../index.js"
import {SQUAD} from "../settings.js"
import {nextTurn, unit} from "./helpers.js"

const places = (g, team) => g.units.filter(u => u.team === team).map(({x, y, z}) => ({x, y, z}))
const start = (seed = 5) => {
  const g = createGame({seed, size: 4, squad: true, setup: true})
  for (const team of [0, 1]) assert.ok(command(g, {type: "deploy", team, places: places(g, team), ready: true}).ok)
  return g
}
const quiet = (g, limit = 3000) => { while (!idle(g) && limit--) step(g); assert.ok(idle(g)) }
const walk = (g, metres) => {                  // the first way that is free
  const u = unit(g, g.active), was = g.walkLeft
  for (let a = 0; a < 6.3 && was-g.walkLeft < metres*.6; a += .5) { command(g, {type: "walk", id: u.id, x: u.x+Math.sin(a)*metres, z: u.z+Math.cos(a)*metres}); quiet(g) }
  return was-g.walkLeft
}

test("teams are placed on their own half, and the game begins when both are ready", () => {
  const g = createGame({seed: 5, size: 4, squad: true, setup: true, first: 1}), a = places(g, 0)
  assert.equal(g.phase, "setup")
  assert.equal(command(g, {type: "fire", id: g.active, yaw: 0, pitch: 0, power: 1}).reason, "wrong-phase")
  const put = (p, more) => command(g, {type: "deploy", team: 0, places: [p, ...a.slice(1)], ...more}).reason
  assert.equal(put({...a[0], x: -a[0].x}), "other-half")
  assert.equal(put({...a[1]}), "no-room")
  assert.equal(put({x: NaN, y: 0, z: 0}), "bad-command")
  assert.equal(put({x: -200, y: 5, z: 0}), "no-room")
  assert.equal(put(a[0], {ready: true}), "")
  assert.equal(put(a[0]), "already-placed")
  assert.equal(g.phase, "setup")
  command(g, {type: "deploy", team: 1, places: places(g, 1), ready: true})
  assert.equal(g.phase, "aim")
  assert.equal(g.active[0], "b")
})

test("the team shares its stamina, there is no clock, and only the walker shoots worse", () => {
  const g = start()
  quiet(g)
  for (let n = 0; n < 4000; n++) step(g)
  assert.equal(g.phase, "aim")
  const used = walk(g, 6), first = g.active
  assert.ok(used > 2 && Math.abs(g.walkLeft-(SQUAD.metres-used)) < 1e-9)
  assert.ok(stray(g, unit(g, first)) > 0)
  const next = g.units.find(u => u.team === unit(g, first).team && u.id !== first)
  assert.ok(command(g, {type: "select", id: first, to: next.id}).ok)
  assert.ok(g.walkLeft < SQUAD.metres)
  assert.equal(stray(g, next), 0)
  assert.ok(command(g, {type: "select", id: next.id, to: first}).ok)
  command(g, {type: "endTurn", id: g.active})
  nextTurn(g)
  assert.equal(g.walkLeft, SQUAD.metres)
  assert.ok(g.units.every(u => !u.went))
})

test("the same commands at the same ticks give the same game, also from a snapshot", () => {
  const a = start(9), b = restore(JSON.parse(JSON.stringify(snapshot(start(9))))), log = []
  for (let turn = 0; turn < 6 && a.phase !== "over"; turn++) {
    quiet(a)
    const give = cmd => { if (command(a, {id: a.active, ...cmd}).ok) log.push([a.tick, {id: cmd.id ?? a.active, ...cmd}]); quietly() }
    const quietly = () => { let n = 0; while (a.phase === "aim" && !idle(a) && n++ < 2000) step(a) }
    const u = unit(a, a.active), id = a.active
    give({type: "walk", id, x: u.x+2, z: u.z+1})
    give({type: "fire", id, yaw: u.team ? -1.5 : 1.5, pitch: .7, power: .7})
    while (a.phase !== "aim" && a.phase !== "over") step(a)
  }
  for (const [tick, cmd] of log) { while (b.tick < tick) step(b); assert.ok(command(b, cmd).ok) }
  while (b.tick < a.tick) step(b)
  a.pending = b.pending = []
  assert.deepEqual(snapshot(b), snapshot(a))
})
