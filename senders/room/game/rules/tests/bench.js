// node tests/bench.js. Times on this computer, not on a phone.
import {performance} from "node:perf_hooks"
import {createGame, command, step, snapshot, restore, preview} from "../index.js"
import {buildMap, carve} from "../terrain.js"
import {WEAPONS} from "../settings.js"

const show = (name, list) => {
  list.sort((a, b) => a-b)
  const at = p => list[Math.min(list.length-1, Math.floor(list.length*p))].toFixed(3)
  console.log(`${name.padEnd(34)} median ${at(.5)}  99% ${at(.99)}  worst ${at(1)} ms  (${list.length})`)
}
const time = f => { const t = performance.now(); f(); return performance.now()-t }
const many = (n, f) => Array.from({length: n}, (_, i) => time(() => f(i)))

const kinds = {thinking: [], "shot or falling": []}, dig = []
for (let seed = 1; seed <= 10; seed++) {
  const game = createGame({seed, teams: [{name: "One", computer: true}, {name: "Two", computer: true}]})
  while (game.phase !== "over") {
    const kind = game.phase !== "aim" ? "shot or falling" : "thinking"
    let events
    const ms = time(() => { events = step(game) })
    if (seed === 1) continue                         // warm-up
    kinds[kind].push(ms)
    if (events.some(e => e.type === "terrainChanged")) dig.push(ms)
  }
}
const idle = createGame({seed: 1, teams: [{name: "One"}, {name: "Two"}]})
show("step, waiting for a player", many(2600, () => step(idle)))
const walks = []
for (let seed = 1; seed <= 40; seed++) {
  const game = createGame({seed, teams: [{name: "One"}, {name: "Two"}]})
  command(game, {type: "walk", id: "a1", x: -15, z: 0})
  while (game.target || game.climb) walks.push(time(() => step(game)))
}
show("step, walking", walks)
show("step, computer thinking", kinds.thinking)
show("step, shot or falling", kinds["shot or falling"])
show("step that changes the ground", dig)
const biggest = Math.max(...Object.values(WEAPONS).map(w => w.crater)), maps = Array.from({length: 10}, (_, i) => buildMap(i)), fresh = Array.from({length: 200}, (_, i) => ({...maps[i%10], data: maps[i%10].data.slice()}))
show(`largest crater alone (${biggest} m)`, many(200, i => carve(fresh[i], i%2 ? 15 : -15, 15, 0, biggest)))
const game = createGame({seed: 2, teams: [{name: "One"}, {name: "Two"}]}), data = snapshot(game)
show("preview, long rocket", many(500, i => preview(game, {id: "a1", yaw: 1.5+i/5000, pitch: .9, power: 1})))
show("createGame", many(30, seed => createGame({seed, teams: [{name: "One"}, {name: "Two"}]})))
show("snapshot", many(30, () => snapshot(game)))
show("restore", many(30, () => restore(data)))
console.log(`snapshot size ${(JSON.stringify(data).length/1024).toFixed(0)} KB`)
