// Research. A team leaves one operator beside its base. That operator no longer takes turns, and the work moves on
// with every turn of the team. teams[i].lab is {id, name, left}, or null when nobody works.
import {BASE, TECH} from "./settings.js"
import {gap} from "./shots.js"

export const homeOf = (game, u) => game.bases.find(b => b.team === u.team) ?? null
export const atHome = (game, u) => { const b = homeOf(game, u); return !!b?.alive && gap(b, u.x, u.y+.8, u.z) < BASE.near }

/** Why this unit's team cannot work on something now, or "". Without a researcher the unit itself has to be at the base. */
export function barred(game, u, name) {
  const {tech, lab} = game.teams[u.team]
  if (!homeOf(game, u)?.alive) return "base-lost"
  if (!lab && !atHome(game, u)) return "not-at-base"
  if (tech[name] >= TECH[name].steps) return "researched"
  return name === "nuke" && tech.arms < TECH.arms.steps ? "needs-arms" : ""
}

/** Starts or changes the work. Changing the subject starts its step again. */
export function assign(game, u, name) {
  const team = game.teams[u.team]
  if (team.lab?.name !== name) team.lab = {id: team.lab?.id ?? u.id, name, left: TECH[name].turns}
}

/** At each turn of a team. Returns the step that was finished, or null. */
export function advance(game, side) {
  const team = game.teams[side], {lab, tech} = team, u = lab && game.units.find(u => u.id === lab.id)
  if (!lab) return null
  if (!u.alive || !atHome(game, u)) { team.lab = null; return null }
  if (--lab.left > 0) return null
  const {name} = lab, done = {id: u.id, team: side, name, step: ++tech[name], of: TECH[name].steps}
  if (name === "walls") homeOf(game, u).health += TECH.walls.health
  const next = [name, "arms", "nuke", "walls"].find(n => !barred(game, u, n))
  team.lab = next ? {id: u.id, name: next, left: TECH[next].turns} : null
  return done
}
