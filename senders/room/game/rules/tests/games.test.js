// Whole games, in a file of their own so that they run beside the others.
import test from "node:test"
import assert from "node:assert/strict"
import {createGame, step, snapshot, restore} from "../index.js"
import {inside} from "../terrain.js"
import {WEAPONS} from "../settings.js"
import {act, only, TEAMS, unit} from "./helpers.js"

const ARMS = Object.keys(WEAPONS)
const text = game => JSON.stringify(snapshot(game))

test("two computers play whole games, and restore in mid-thought changes nothing", () => {
  const teams = [{name: "One", computer: true}, {name: "Two", computer: true}]
  let finished = 0, damage = 0, turns = 0
  for (let seed = 1; seed <= 12; seed++) {
    let game = createGame({seed, teams})
    const twin = seed === 1 ? createGame({seed, teams}) : null
    for (let n = 0; n < 60*60*20 && game.phase !== "over"; n++) {
      if (twin && n%997 === 0) game = restore(JSON.parse(text(game)))
      const events = step(game)
      if (twin) assert.equal(JSON.stringify(step(twin)), JSON.stringify(events))
      damage += only(events, "damaged").reduce((sum, e) => sum+e.amount, 0)
      for (const u of game.units) assert.ok([u.x, u.y, u.z, u.health].every(Number.isFinite) && (!u.alive || inside(game.terrain, u.x, u.y+.8, u.z) < .3), `seed ${seed} tick ${game.tick} ${u.id}`)
    }
    finished += game.phase === "over"
    turns += game.turn
  }
  console.log(`# computers: ${finished}/12 finished, ${(turns/12).toFixed(1)} turns a game, ${(damage/turns).toFixed(1)} damage a turn`)
  assert.equal(finished, 12)
})

test("random play never breaks the game", () => {
  let dice = 1
  const roll = () => (dice = dice*48271%2147483647)/2147483647
  for (let seed = 0; seed < 25; seed++) {
    const game = createGame({seed, teams: TEAMS})
    if (seed%2) for (const u of game.units) {           // half the games start beside the big weapons
      const s = game.stations[game.units.indexOf(u)]
      Object.assign(u, {x: s.x, y: s.y, z: s.z})
    }
    let last = 0
    for (let n = 0; n < 40000 && game.phase !== "over"; n++) {
      if (game.phase === "aim" && roll() < .02) {
        const pick = roll()
        if (pick < .6) act(game, "walk", {x: unit(game, game.active).x+(roll()-.5)*16, z: unit(game, game.active).z+(roll()-.5)*16})
        else if (pick < .8) act(game, "weapon", {name: ARMS[Math.floor(roll()*ARMS.length)]})
        else if (pick < .87) act(game, ["take", "lift", "place"][Math.floor(roll()*3)])
        else act(game, "fire", {yaw: roll()*6.3, pitch: roll()*3-1.5, power: roll()})
      }
      for (const e of step(game)) {
        if (e.type === "turnStarted") last = game.tick
        if (e.type === "died" && e.cause === "lost") assert.notEqual(game.phase, "aim", "walking never kills")
        if (e.type === "damaged" && e.cause !== "fire") assert.notEqual(game.phase, "aim", "walking never hurts")
      }
      assert.ok(game.tick-last < (45+31+21)*60, "turns end")
      for (const u of game.units) if (u.alive) {
        assert.ok([u.x, u.y, u.z].every(Number.isFinite))
        assert.ok(inside(game.terrain, u.x, u.y+.8, u.z) < .3, `in the ground: seed ${seed} tick ${game.tick} ${u.id} ${game.phase} ${inside(game.terrain, u.x, u.y+.8, u.z)}`)
      }
    }
  }
})
