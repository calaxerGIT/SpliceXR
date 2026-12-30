// What CONTRACT.md promises, checked against the rules.
import test from "node:test"
import assert from "node:assert/strict"
import {createGame, command, step, preview, snapshot, restore} from "../index.js"

const FIELDS = {baseHit: ["team", "amount", "health", "x", "y", "z"], station: ["what", "station", "weapon", "id", "x", "y", "z", "rounds"], wood: ["id", "kind", "state", "x", "y", "z"],
  turnStarted: ["id", "team", "turn", "wind", "seconds", "walk"], fired: ["id", "shot", "weapon", "x", "y", "z", "vx", "vy", "vz"],
  exploded: ["shot", "weapon", "x", "y", "z", "radius"], terrainChanged: ["chunks", "carve"], damaged: ["id", "amount", "health", "cause"],
  died: ["id", "cause"], jet: ["id", "x", "y", "z", "left"], gameOver: ["winner", "nuke"], lab: ["team", "id", "name"], package: ["id", "name", "x", "y", "z"], researched: ["id", "team", "name", "step", "of"]}
test("the contract", () => {
  const game = createGame({seed: 7, teams: [{name: "One"}, {name: "Two"}]})
  assert.deepEqual(game.units.map(u => [u.id, u.team, u.health, u.alive]), [["a1", 0, 100, true], ["a2", 0, 100, true], ["b1", 1, 100, true], ["b2", 1, 100, true]])
  const t = game.terrain
  assert.equal(t.data.length, t.nx*t.ny*t.nz)
  assert.equal(t.nx/t.chunk*t.ny/t.chunk*t.nz/t.chunk, t.cx*t.cy*t.cz)
  const seen = new Map(), run = (n, also = () => {}) => { for (let i = 0; i < n; i++) for (const e of step(game)) {
    assert.equal(typeof e.tick, "number")
    assert.deepEqual(e, JSON.parse(JSON.stringify(e)))
    const want = e.type === "moved" ? e.kind === "unit" ? ["kind", "id", "x", "y", "z", "yaw", "falling"] : ["kind", "id", "weapon", "x", "y", "z"] : e.fell ? ["chunks", "fell"] : FIELDS[e.type]
    assert.deepEqual(Object.keys(e).sort(), ["type", "tick", ...want].sort(), e.type)
    also(e)
    seen.set(e.type, (seen.get(e.type) || 0) + 1)
  } }
  run(1)
  assert.equal(seen.get("turnStarted"), 1)
  assert.deepEqual(command(game, {type: "walk", id: "a1", x: game.units[0].x+1, z: game.units[0].z}), {ok: true, reason: ""})
  run(60)
  assert.ok(seen.get("moved"))
  const {x, y, z} = game.units[0], places = [2, -2, 3, -3].flatMap(a => [{x: x+a, y, z}, {x, y, z: z+a}])
  game.units[0].jets = 2
  assert.ok(places.some(p => command(game, {type: "jet", id: "a1", ...p}).ok))
  run(120)
  assert.equal(seen.get("jet"), 1)
  assert.equal(command(game, {type: "weapon", id: "a1", name: "rocket"}).ok, true)
  const fire = {type: "fire", id: "a1", yaw: 0, pitch: 1.5, power: .3}, before = JSON.stringify(snapshot(game))
  const path = preview(game, fire)
  assert.ok(path.length > 5 && path.every(p => Number.isFinite(p.x+p.y+p.z)))
  assert.equal(JSON.stringify(snapshot(game)), before)
  assert.equal(command(game, fire).ok, true)
  run(20)
  const twin = restore(JSON.parse(JSON.stringify(snapshot(game))))
  const same = []
  for (let i = 0; i < 600; i++) same.push(...step(twin))
  run(600, e => assert.deepEqual(e, same.shift()))
  assert.equal(same.length, 0)
  assert.ok(seen.get("fired") && seen.get("exploded") && seen.get("terrainChanged") && seen.get("turnStarted") === 2)
})
