// What CONTRACT.md promises, checked against the stand-in and, once it exists, the real rules.
import test from "node:test"
import assert from "node:assert/strict"
import {existsSync, readFileSync} from "node:fs"

const FIELDS = {turnStarted: ["id", "team", "turn", "wind", "seconds", "walk"], fired: ["id", "shot", "weapon", "x", "y", "z", "vx", "vy", "vz"],
  exploded: ["shot", "weapon", "x", "y", "z", "radius"], terrainChanged: ["chunks", "carve"], damaged: ["id", "amount", "health", "cause"],
  died: ["id", "cause"], gameOver: ["winner"]}
const files = ["fake.js", "index.js"].filter(f => existsSync(new URL("../" + f, import.meta.url)))

test("the stand-in needs no other file and shows the same words", async () => {
  assert.ok(!/from "/.test(readFileSync(new URL("../fake.js", import.meta.url), "utf8")))
  assert.deepEqual((await import("../fake.js")).LABELS, (await import("../settings.js")).LABELS)
})

for (const file of files) test(`contract: ${file}`, async () => {
  const {createGame, command, step, preview, snapshot, restore, LABELS} = await import("../" + file)
  const game = createGame({seed: 7, teams: [{name: "One"}, {name: "Two"}]})
  assert.deepEqual(game.units.map(u => [u.id, u.team, u.health, u.alive]), [["a1", 0, 100, true], ["a2", 0, 100, true], ["b1", 1, 100, true], ["b2", 1, 100, true]])
  assert.deepEqual(Object.keys(LABELS.weapons), ["rocket", "grenade", "digger"])
  const t = game.terrain
  assert.equal(t.data.length, t.nx*t.ny*t.nz)
  assert.equal(t.nx/t.chunk*t.ny/t.chunk*t.nz/t.chunk, t.cx*t.cy*t.cz)
  const seen = new Map(), run = (n, also = () => {}) => { for (let i = 0; i < n; i++) for (const e of step(game)) {
    assert.equal(typeof e.tick, "number")
    assert.deepEqual(e, JSON.parse(JSON.stringify(e)))
    const want = e.type === "moved" ? e.kind === "unit" ? ["kind", "id", "x", "y", "z", "yaw", "falling"] : ["kind", "id", "weapon", "x", "y", "z"] : FIELDS[e.type]
    assert.deepEqual(Object.keys(e).sort(), ["type", "tick", ...want].sort(), e.type)
    also(e)
    seen.set(e.type, (seen.get(e.type) || 0) + 1)
  } }
  run(1)
  assert.equal(seen.get("turnStarted"), 1)
  assert.deepEqual(command(game, {type: "walk", id: "a1", x: game.units[0].x+1, z: game.units[0].z}), {ok: true, reason: ""})
  run(60)
  assert.ok(seen.get("moved"))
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
