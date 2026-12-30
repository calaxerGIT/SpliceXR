import {createGame, command, step} from "../index.js"
import {emptyTerrain, groundBelow} from "../terrain.js"

export const TEAMS = [{name: "One"}, {name: "Two"}]
export const unit = (game, id) => game.units.find(u => u.id === id)

/** A real game on simple ground: solid(x, y, z) gives metres inside. Units stand at the given places. */
export function lab(solid, places = {}, {seed = 1, teams = TEAMS, wind = {x: 0, z: 0}} = {}) {
  const game = createGame({seed, teams}), t = game.terrain = emptyTerrain()
  for (let k = 0; k < t.nz; k++) for (let j = 0; j < t.ny; j++) for (let i = 0; i < t.nx; i++)
    t.data[i + t.nx*(j + t.ny*k)] = Math.round(127.5 + 127.5*Math.max(-1, Math.min(1, solid(t.origin.x+i/2, j/2, t.origin.z+k/2))))
  Object.assign(game, {bases: [], wood: []})
  const spots = {a1: [-20, 0], a2: [-20, 10], b1: [20, 0], b2: [20, 10], ...places}
  for (const [id, [x, z]] of Object.entries(spots)) Object.assign(unit(game, id), {x, z, y: groundBelow(t, x, z, 31, 31)})
  game.wind = wind
  step(game)
  return game
}
export const flat = height => (x, y) => height-y

/** Steps until something is true, collecting events. */
export function until(game, done, limit = 6000) {
  const events = []
  for (let n = 0; n < limit; n++) {
    events.push(...step(game))
    if (done(game, events)) return events
  }
  throw new Error("Nothing happened in time")
}
export const nextTurn = game => { const turn = game.turn; return until(game, g => g.turn > turn || g.phase === "over") }
export const act = (game, type, more = {}) => command(game, {type, id: game.active, ...more})
export const only = (events, type) => events.filter(e => e.type === type)
