// Big weapons that stand on the map. A unit that has been next to one owns it and fires it from anywhere.
import {REACH, WEAPONS} from "./settings.js"

export const stationOf = (game, u) => u.station && game.stations.find(s => s.id === u.station) || null

/** The nearest big weapon in reach that nobody is carrying, or null. */
export function near(game, u) {
  let best = null, least = REACH
  for (const s of game.stations) {
    const d = Math.sqrt((s.x-u.x)**2 + (s.y-u.y)**2 + (s.z-u.z)**2)
    if (!s.carried && d < least) { best = s; least = d }
  }
  return best
}

/** Why this unit cannot use a weapon now, or "". */
export function ready(game, u, name) {
  if (game.teams[u.team].cooldowns?.[name]) return "cooldown"
  if (!WEAPONS[name].station) return ""
  const s = stationOf(game, u)
  return s?.weapon !== name ? "no-station" : s.carried ? "carried" : s.rounds ? "" : "empty"
}

/** Where a unit's shots start: itself, or its big weapon wherever that stands. */
export function gun(game, u, weapon = u.weapon) {
  if (weapon === u.signature) return {...u, weapon, tier: u.kit.arms+1}      // a special, for its arc and numbers
  const s = WEAPONS[weapon].station && stationOf(game, u)
  const tier = game.teams[u.team].loadout[weapon] ?? 1
  return s ? {...u, weapon, tier, x: s.x, y: s.y+.25, z: s.z} : {...u, weapon, tier}
}
