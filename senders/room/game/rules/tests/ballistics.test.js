// The fire-control numbers, and the layers of the ground.
import test from "node:test"
import assert from "node:assert/strict"
import {createGame, command, preview, restore, snapshot} from "../index.js"
import {bearing, marks, sees, solve} from "../ballistics.js"
import {carve, layerAt, layers} from "../terrain.js"
import {LAYERS} from "../settings.js"
import {TEAMS, act, flat, lab, nextTurn, only, unit} from "./helpers.js"

test("a solution is the path the shot takes, with range, time and drift", () => {
  const game = lab(flat(10)), u = unit(game, "a1"), aim = {yaw: Math.PI/2, pitch: .7, power: .5}
  game.wind = {x: 0, z: 0}
  const calm = solve(game, u, aim)
  assert.deepEqual(calm.arc, preview(game, {id: u.id, ...aim}))
  assert.ok(calm.lands && calm.drift === 0 && !calm.windy && calm.sees && !calm.blocked && Math.abs(calm.bearing-90) < .01)
  assert.ok(calm.seconds > .5 && calm.apex > 1 && calm.range > 5)
  game.wind = {x: 0, z: 2.8}
  const windy = solve(game, u, aim)
  assert.ok(windy.windy && windy.drift > .5 && windy.to.z > calm.to.z)
  assert.ok(solve(game, u, {...aim, pitch: -1}).range < 3 && solve(game, u, {...aim, pitch: -1}).blocked)
  const list = marks(calm.arc, 2)
  assert.equal(list.length, Math.floor(calm.range/2))
  assert.ok(list.every(m => Math.abs(Math.hypot(m.x-calm.from.x, m.z-calm.from.z)-m.metres) < 1e-9))
})

test("bearings run clockwise from north, and hills hide what is behind them", () => {
  const o = {x: 0, y: 12, z: 0}
  assert.deepEqual([[0, -1], [1, 0], [0, 1], [-1, 0]].map(([x, z]) => Math.round(bearing(o, {x, z}))), [0, 90, 180, 270])
  const t = createGame({seed: 3, teams: TEAMS}).terrain
  assert.ok(sees(t, {x: -5, y: 30, z: 0}, {x: 5, y: 30, z: 0}) && !sees(t, {x: -30, y: 11, z: 0}, {x: 0, y: 11, z: 0}))
})

test("concrete and bedrock stand up to blasts better than topsoil", () => {
  assert.deepEqual([0, 2.5, 6].map(d => LAYERS[layerAt(d)].name), ["topsoil", "concrete", "bedrock"])
  const cut = (drill, depth, radius = 2.5) => {
    const {terrain: t} = createGame({seed: 3, teams: TEAMS}), {strata} = layers(t), before = t.data.slice(), column = 122+160*64*48
    const y = Math.max(...Array.from({length: 64}, (_, j) => strata[column+160*j]))-depth
    carve(t, 21, y, 0, radius, drill)
    let gone = 0
    for (let n = 0; n < before.length; n++) if (strata[n]) gone += before[n]-t.data[n]
    return gone
  }
  assert.ok(cut(false, 5) < cut(true, 5)*.4, "bedrock")
  assert.ok(cut(false, 2.5) < cut(true, 2.5)*.8, "concrete")
  assert.ok(cut(false, 0, 1.5) > cut(true, 0, 1.5)*.8, "topsoil")
})

test("a restored game keeps its layers, also under holes, and plays on the same", () => {
  const game = createGame({seed: 4, teams: TEAMS})
  const shoot = g => { act(g, "fire", {yaw: 1.4, pitch: .3, power: .3}); return only(nextTurn(g), "terrainChanged").length }
  shoot(game)
  const copy = restore(JSON.parse(JSON.stringify(snapshot(game))))
  shoot(game); shoot(copy)
  assert.deepEqual(copy.terrain.data, game.terrain.data)
  assert.deepEqual(layers(copy.terrain).strata, layers(game.terrain).strata)
})
