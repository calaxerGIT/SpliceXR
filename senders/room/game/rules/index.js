// Sky Lobbers rules. The interface is in CONTRACT.md. No DOM, graphics or network code belongs here.
import {buildMap, carve, crumble, emptyTerrain, groundBelow, inside, layout, pack, unpack} from "./terrain.js"
import {drop, fall, letGo, supported, walk} from "./bodies.js"
import {fly, gap, launch, reach, strength, trace} from "./shots.js"
import {cos, random, sin} from "./math.js"
import {think} from "./bot.js"
import {gun, near, ready, stationOf} from "./stations.js"
import {advance, assign, barred, deliver, kept, PACKED} from "./research.js"
import {burn, plant, scorch} from "./wood.js"
import {flight, footing, route} from "./paths.js"
import {ALWAYS, BASE, BODY, CALM, CLASSES, DT, FIRE, GRAVITY, HEALTH, JET, LEVELS, LOOSE, MAP, PAUSE, POINTS, SLOTS, SQUAD, TECH, TOP, TURN_TICKS, WALK, WEAPONS, WIND, spec} from "./settings.js"

const VERSION = 6, SETTLE_LIMIT = 20*60
const say = (game, type, more) => { game.pending.push({type, tick: game.tick, ...more}) }
const find = (game, id) => game.units.find(u => u.id === id)
const real = (...v) => v.every(n => typeof n === "number" && Number.isFinite(n) && Math.abs(n) <= 1e6)

const HAND = Object.keys(WEAPONS).filter(n => !WEAPONS[n].station)
function kit(loadout) {                      // {weapon: tier} for one team. Without a choice: every hand weapon at tier 1
  if (loadout === undefined) return Object.fromEntries(HAND.map(n => [n, 1]))
  const names = loadout && typeof loadout === "object" ? Object.keys(loadout) : [""]
  if (!names.every(n => Object.hasOwn(WEAPONS, n) && Number.isSafeInteger(loadout[n]) && loadout[n] >= 1 && loadout[n] <= TOP) || names.filter(n => HAND.includes(n) && !ALWAYS.includes(n)).length > SLOTS)
    throw new Error(`loadout must be up to ${SLOTS} more weapons with tiers 1 to ${TOP}`)
  return Object.fromEntries(Object.keys(WEAPONS).filter(n => ALWAYS.includes(n) || names.includes(n)).map(n => [n, loadout[n] ?? 1]))
}

export function createGame({seed = 1, teams = [{name: "One"}, {name: "Two"}], first = 0, size = 2, test = false, squad = false, setup = false} = {}) {
  if (!Number.isSafeInteger(seed)) throw new Error("seed must be a whole number")
  if (!Array.isArray(teams) || teams.length !== 2 || !teams.every(t => t && typeof t === "object")) throw new Error("teams must be two teams")
  if (!teams.every(t => t.level === undefined || typeof t.level === "string" && Object.hasOwn(LEVELS, t.level))) throw new Error("level must be easy, normal or hard")
  if (!Number.isInteger(size) || size < 1 || size > 4) throw new Error("size must be 1 to 4 soldiers a team")
  if (first !== 0 && first !== 1) throw new Error("first must be 0 or 1")
  const game = {version: VERSION, test: !!test, seed, rng: seed | 0, tick: 0, turn: 0, phase: "aim", active: null, ticksLeft: 0, walkLeft: 0, quiet: 0, settling: 0, flown: 0,
    wind: {x: 0, z: 0}, teams: teams.map((t, i) => ({name: String(t.name ?? `Team ${i+1}`), computer: t.computer === true, level: t.level ?? "normal", loadout: test ? Object.fromEntries(Object.keys(WEAPONS).map(n => [n, TOP])) : kit(t.loadout), points: 0, cooldowns: {}, tech: test ? {walls: 0, arms: TECH.arms.steps, jet: 1, nuke: 0} : {walls: 0, arms: 0, jet: 0, nuke: 0}, lab: null})),
    units: [], shots: [], shotCount: 0, target: null, route: null, climb: null, jet: null, bot: null, last: [-1, -1], pending: [], terrain: null}
  game.land = Math.floor(random(game)*2**31)       // the seed of the map alone
  game.terrain = buildMap(game.land)
  game.stations = game.terrain.plan.posts.map((p, n) => ({id: "g" + (n+1), weapon: p.weapon, x: p.x, y: footing(game.terrain, p.x, p.y, p.z) ?? p.y, z: p.z,
    yaw: p.x > 0 ? -Math.PI/2 : Math.PI/2, pitch: .4, rounds: WEAPONS[p.weapon].rounds, owner: null, carried: false, since: 0, vy: 0}))
  game.bases = game.terrain.plan.bases.map(b => ({...b, health: BASE.health, alive: true}))
  guard(game)
  const tiers = [MAP.ground, random(game) < .5 ? MAP.middle : MAP.upper, MAP.valley, MAP.outer]     // the same heights for both teams
  for (const team of [0, 1]) for (let n = 0; n < size; n++) {
    const {x, y, z} = place(game, team ? 1 : -1, tiers[n])
    game.units.push({...CLASSES[n], id: "ab"[team]+(n+1), team, x, y, z, yaw: team ? -Math.PI/2 : Math.PI/2, health: HEALTH, alive: true, weapon: "rocket", station: null, jets: test ? JET.flights : 0, kit: test ? {arms: TECH.arms.steps, jet: 1} : {arms: 0, jet: 0}, packed: 0, ablaze: 0, dug: false, waited: false,
      falling: false, vx: 0, vy: 0, vz: 0, peak: y, still: 0, hop: 0})
  }
  game.wood = plant(game.terrain, game.land, game.units)
  if (squad) game.squad = true
  if (setup) Object.assign(game, {phase: "setup", first, placed: [false, false], active: "ab"[first]+1})
  else begin(game, first)
  return game
}

function place(game, side, height) {           // level ground with room around it, away from the others
  const t = game.terrain
  for (let n = 0; ; n++) {
    const x = side*(6+random(game)*31), z = (random(game)-.5)*42, y = footing(t, x, height+.6, z), ease = n/400
    if (y === null || Math.abs(y-height) > 1.3+ease) continue
    if ([[1, 0], [-1, 0], [0, 1], [0, -1]].some(([a, b]) => {
      const g = footing(t, x+a, y, z+b)
      return g === null || Math.abs(g-y) > .7+ease || inside(t, x+a*.7, y+1, z+b*.7) > 0
    })) continue
    if (game.bases.some(b => (b.x-x)**2 + (b.z-z)**2 < 9)) continue
    if (n < 3000 && game.stations.some(s => (s.x-x)**2 + (s.z-z)**2 < 16)) continue
    if (game.units.every(u => (u.x-x)**2 + (u.z-z)**2 > (5-Math.min(3, ease))**2)) return {x, y, z}
  }
}

const stays = (u, p) => Math.abs(u.x-p.x) < 1e-3 && Math.abs(u.y-p.y) < 1e-3 && Math.abs(u.z-p.z) < 1e-3     // the page rounds what it sends

/** Why a team cannot start from these places, or "". One place for each of its units, on its own half. */
function unfit(game, {team, places}) {
  if (team !== 0 && team !== 1 || !Array.isArray(places)) return "bad-command"
  const mine = game.units.filter(u => u.team === team), side = team ? 1 : -1
  if (places.length !== mine.length || !places.every(p => p && real(p.x, p.y, p.z))) return "bad-command"
  if (game.placed[team]) return "already-placed"
  for (const [n, p] of places.entries()) {
    if (places.slice(0, n).some(o => (o.x-p.x)**2 + (o.z-p.z)**2 < SQUAD.apart**2)) return "no-room"
    if (stays(mine[n], p)) continue            // where the game put them is always allowed, or a team could be stuck unable to get ready
    if (p.x*side < SQUAD.line) return "other-half"
    const y = footing(game.terrain, p.x, p.y, p.z)
    if (y === null) return "no-room"
    if (game.bases.some(b => gap(b, p.x, y+.8, p.z) < BODY.radius+.2)) return "no-room"
  }
  return ""
}

function deploy(game, {team, places, ready}) {
  const mine = game.units.filter(u => u.team === team)
  mine.forEach((u, n) => {
    if (stays(u, places[n])) return
    const {x, z} = places[n], y = footing(game.terrain, x, places[n].y, z)
    Object.assign(u, {x, y, z, peak: y})
  })
  say(game, "deployed", {team, ready: !!ready})
  if (!ready) return
  game.placed[team] = true
  if (game.placed[0] && game.placed[1]) begin(game, game.first)
}

/** Nothing happens until the next command. Only in a squad game: there no clock runs. */
export const idle = game => {
  if (game.pending.length) return false
  if (game.phase === "setup" || game.phase === "over") return true
  const u = game.phase === "aim" && !!game.squad && find(game, game.active)
  return !!u && !game.target && !game.climb && !game.jet && !u.hop && !u.falling && !game.teams[u.team].computer
}

function begin(game, team) {
  const {cooldowns, loadout} = game.teams[team]
  for (const name in cooldowns) if (--cooldowns[name] <= 0) delete cooldowns[name]
  for (const u of game.units) if (u.team === team && cooldowns[u.weapon]) {
    u.weapon = HAND.find(name => loadout[name] && !cooldowns[name]) ?? u.weapon
  }
  const mine = game.units.filter(u => u.team === team), busy = game.teams[team].lab?.id, alone = mine.filter(u => u.alive).length < 2
  for (let n = 1; n <= mine.length; n++) {
    const at = (game.last[team]+n)%mine.length
    if (mine[at].alive && (mine[at].id !== busy || alone)) { game.last[team] = at; break }
  }
  const angle = random(game)*2*Math.PI, push = random(game)*WIND
  Object.assign(game, {active: mine[game.last[team]].id, turn: game.turn+1, phase: "aim", ticksLeft: TURN_TICKS, walkLeft: game.squad ? SQUAD.metres : WALK.metres,
    wind: {x: sin(angle)*push, z: cos(angle)*push}, target: null, route: null, climb: null, jet: null, bot: null, quiet: 0, settling: 0})
  const u = find(game, game.active)
  Object.assign(u, {waited: u.dug, dug: false})
  if (game.squad) for (const o of game.units) o.went = 0       // metres of the shared stamina each one used this turn
  say(game, "turnStarted", {id: game.active, team, turn: game.turn, wind: {...game.wind}, seconds: game.squad ? null : TURN_TICKS*DT, walk: game.walkLeft})
}

function refuse(game, cmd, inner) {            // the reason a command is not allowed, or ""
  if (!cmd || typeof cmd !== "object" || !["walk", "jet", "weapon", "fire", "take", "lift", "place", "research", "recall", "package", "select", "endTurn", "deploy", "steer", "strike"].includes(cmd.type)) return "bad-command"
  if (cmd.type === "deploy") return game.phase === "setup" ? unfit(game, cmd) : "wrong-phase"
  const u = find(game, cmd.id)
  if (!u) return "unknown-unit"
  if (game.phase === "over") return "game-over"
  if (game.phase === "setup") return "wrong-phase"
  if (cmd.id !== game.active) return "not-your-turn"
  if (game.teams[u.team].computer && !inner) return "computer-turn"
  if (cmd.type === "steer") {
    if (game.phase !== "shot" || game.shots[0]?.weapon !== "switchblade") return "wrong-phase"
    return real(cmd.yaw, cmd.pitch) && Math.abs(cmd.pitch) <= Math.PI/2 ? "" : "bad-command"
  }
  if (game.phase !== "aim") return "wrong-phase"
  if (cmd.type === "jet") return !real(cmd.x, cmd.y, cmd.z) ? "bad-command" : u.falling ? "falling" : u.jets <= 0 ? (u.kit.jet ? "no-fuel" : "no-jet") : game.flown === game.turn ? "flown" : ""
  if (cmd.type === "walk") return !real(cmd.x, cmd.z) || cmd.y !== undefined && !real(cmd.y) ? "bad-command" : game.walkLeft <= 0 ? "no-walk-left" : u.falling ? "falling" : ""
  if (cmd.type === "weapon") return typeof cmd.name === "string" && Object.hasOwn(WEAPONS, cmd.name) ? !WEAPONS[cmd.name].station && !game.teams[u.team].loadout[cmd.name] ? "not-packed" : ready(game, u, cmd.name) : "unknown-weapon"
  if (cmd.type === "research") return typeof cmd.name !== "string" || !Object.hasOwn(TECH, cmd.name) ? "bad-command" : u.falling ? "falling" : barred(game, u, cmd.name)
  if (cmd.type === "package") return PACKED.includes(cmd.name) ? kept(game, u, find(game, cmd.to), cmd.name) : "bad-command"
  if (cmd.type === "select") {
    const to = find(game, cmd.to)
    if (!to || to.team !== u.team) return "unknown-unit"
    if (!to.alive) return "dead"
    if (game.teams[u.team].lab?.id === to.id) return "researching"
    if (u.falling || to.falling) return "falling"
    return to !== u && !game.test && !game.squad && (game.walkLeft < WALK.metres || game.flown === game.turn) ? "already-moved" : ""
  }
  if (cmd.type === "recall") return game.teams[u.team].lab ? "" : "no-researcher"
  if (cmd.type === "take") return u.falling ? "falling" : near(game, u) ? "" : "no-station"
  if (cmd.type === "lift") return u.falling ? "falling" : stationOf(game, u)?.carried ? "carried" : near(game, u) && near(game, u) === stationOf(game, u) ? "" : "no-station"
  if (cmd.type === "place") return u.falling ? "falling" : !stationOf(game, u)?.carried ? "no-station" : stationOf(game, u).since >= game.turn ? "too-soon" : ""
  if (cmd.type === "strike") return barredStrike(game, u, cmd.chain)
  if (cmd.type === "fire") {
    if (!real(cmd.yaw, cmd.pitch, cmd.power) || cmd.power < 0 || cmd.power > 1 || Math.abs(cmd.pitch) > Math.PI/2) return "bad-command"
    return u.falling ? "falling" : ready(game, u, u.weapon)
  }
  return ""
}

/** Why these operators cannot strike together, or "". All are checked before any of them fires. */
function barredStrike(game, u, chain) {
  if (!game.squad || !Array.isArray(chain) || chain.length < 1 || chain.length > 4) return "invalid-chain"
  const team = game.teams[u.team], seen = new Set()
  for (const a of chain) {
    const o = a && find(game, a.id)
    if (!o?.alive || o.team !== u.team || o.falling || team.lab?.id === a.id || seen.has(a.id) || !real(a.yaw, a.pitch, a.power) ||
        a.power < 0 || a.power > 1 || Math.abs(a.pitch) > Math.PI/2) return "invalid-chain"
    if (team.cooldowns[o.signature]) return "cooldown"
    seen.add(a.id)
  }
  return u.falling ? "falling" : ""
}

/** Fires the next operator of a strike who still can. One whose turn to fire comes after they fell keeps their special. */
function follow(game) {
  while (game.chain?.length) {
    const cmd = game.chain.shift(), u = find(game, cmd.id)
    if (!u.alive || !game.units.some(o => o.alive && o.team !== u.team)) continue
    Object.assign(game, {active: u.id, phase: "shot", settling: 0, quiet: 0, target: null, route: null, climb: null, jet: null, bot: null})
    Object.assign(u, {yaw: cmd.yaw, dug: false})
    shoot(game, {...u, weapon: u.signature, tier: u.kit.arms+1}, cmd)
    return true
  }
  delete game.chain
  return false
}

export const command = (game, cmd) => obey(game, cmd, false)

function obey(game, cmd, inner) {
  const reason = refuse(game, cmd, inner)
  if (reason) return {ok: false, reason}
  if (cmd.type === "deploy") { deploy(game, cmd); return {ok: true, reason: ""} }
  const u = find(game, cmd.id)
  if (cmd.type === "steer") {
    const shot = game.shots[0], v = spec(shot.weapon, shot.tier).speed, c = v*cos(cmd.pitch)
    Object.assign(shot, {vx: c*sin(cmd.yaw), vy: v*sin(cmd.pitch), vz: c*cos(cmd.yaw)})
  } else if (cmd.type === "walk") {
    const way = cmd.y === undefined ? [{x: cmd.x, z: cmd.z}] : route(game.terrain, u, cmd, game.units)
    if (!way) return {ok: false, reason: "no-route"}
    game.target = way.shift()
    game.route = way
  } else if (cmd.type === "jet") {
    const {path, reason} = flight(game, u, cmd), end = path?.at(-1)
    if (reason) return {ok: false, reason}
    Object.assign(game, {target: null, route: null, climb: null, jet: path})
    u.jets--
    if (game.squad) u.went += JET.range
    game.flown = game.turn
    u.falling = true
    say(game, "jet", {id: u.id, x: end.x, y: end.y, z: end.z, left: u.jets})
  }
  else if (cmd.type === "weapon") u.weapon = cmd.name
  else if (cmd.type === "endTurn") { u.dug = true; leaveAim(game, "settle") }
  else if (cmd.type === "research") {
    const team = game.teams[u.team], fresh = !team.lab
    assign(game, u, cmd.name)
    say(game, "lab", {team: u.team, id: team.lab.id, name: cmd.name})
    if (fresh && !game.squad) leaveAim(game, "settle")
    if (fresh && game.squad) {
      const next = game.units.find(o => o.alive && o.team === u.team && o !== u && !o.falling)
      if (next) obey(game, {type: "select", id: u.id, to: next.id}, inner)
    }
  } else if (cmd.type === "package") {
    const to = find(game, cmd.to)
    deliver(game, to, cmd.name)
    if (game.squad && to.role === "Engineer" && cmd.name === "jet") to.jets++
    say(game, "package", {id: to.id, name: cmd.name, x: to.x, y: to.y, z: to.z})
  } else if (cmd.type === "select") {
    const to = find(game, cmd.to)
    if (to !== u) {                              // as if it had been their turn from the start; the other one stays as they were
      u.dug = u.waited && !u.went
      Object.assign(to, {waited: to.dug, dug: false})
      if (!game.squad) Object.assign(game, {walkLeft: WALK.metres, flown: 0})
      Object.assign(game, {active: to.id, target: null, route: null, climb: null, jet: null})
      game.last[to.team] = game.units.filter(o => o.team === to.team).indexOf(to)
      say(game, "selected", {id: to.id, team: to.team})
    }
  } else if (cmd.type === "strike") {
    game.chain = cmd.chain.map(({id, yaw, pitch, power}) => ({id, yaw, pitch, power}))
    leaveAim(game, "shot")
    follow(game)
  } else if (cmd.type === "recall") {
    game.teams[u.team].lab = null
    say(game, "lab", {team: u.team, id: null, name: null})
  } else if (cmd.type === "take") {
    const s = near(game, u)
    for (const o of game.units) if (o.station === s.id || o === u) letStation(game, o)
    Object.assign(s, {owner: u.id})
    u.station = s.id
    if (s.rounds) u.weapon = s.weapon
    tell(game, s, "taken")
  } else if (cmd.type === "lift") {
    const s = stationOf(game, u)
    Object.assign(s, {carried: true, since: game.turn, x: u.x, y: u.y, z: u.z})
    if (u.weapon === s.weapon) u.weapon = "rocket"
    tell(game, s, "lifted")
  } else if (cmd.type === "place") {
    const s = stationOf(game, u), x = u.x+sin(u.yaw)*1.1, z = u.z+cos(u.yaw)*1.1, y = footing(game.terrain, x, u.y, z)
    Object.assign(s, y !== null && Math.abs(y-u.y) < .8 ? {x, y, z} : {x: u.x, y: u.y, z: u.z}, {carried: false, yaw: u.yaw})
    if (s.rounds) u.weapon = s.weapon
    tell(game, s, "placed")
  } else {
    const from = gun(game, u), w = spec(u.weapon, from.tier), s = w.station && stationOf(game, u)
    if (s) Object.assign(s, {yaw: cmd.yaw, pitch: cmd.pitch, rounds: s.rounds-1})
    else u.yaw = cmd.yaw
    const wide = stray(game, u), off = () => wide && (random(game)*2-1)*wide, dy = off(), dp = off()
    leaveAim(game, "shot")
    shoot(game, from, {...cmd, yaw: cmd.yaw+dy, pitch: cmd.pitch+dp})
    if (s && !s.rounds) u.weapon = "rocket"
  }
  return {ok: true, reason: ""}
}

function shoot(game, from, cmd) {
  const w = spec(from.weapon, from.tier)
  // The next begin() decrements this before the team can act.
  if (game.squad) game.teams[from.team].cooldowns[from.weapon] = w.cooldown + 1
  for (const turn of w.fan ?? [0]) {
    const s = {id: "s" + ++game.shotCount, ...launch(from, {...cmd, yaw: cmd.yaw+turn})}
    game.shots.push(s)
    say(game, "fired", {id: from.id, shot: s.id, weapon: s.weapon, x: s.x, y: s.y, z: s.z, vx: s.vx, vy: s.vy, vz: s.vz})
  }
}

const tell = (game, s, what) => say(game, "station", {what, station: s.id, weapon: s.weapon, id: s.owner, x: s.x, y: s.y, z: s.z, rounds: s.rounds})

function letStation(game, u) {                 // gives up a big weapon. One that is being carried drops where its carrier is
  const s = stationOf(game, u)
  if (!s) return
  Object.assign(s, {owner: null, carried: false})
  u.station = null
  if (u.weapon === s.weapon) u.weapon = "rocket"
}

function sink(game) {                          // big weapons fall with the ground under them, and are lost below the islands
  let busy = false
  for (const s of [...game.stations]) {
    if (s.carried) continue
    const g = groundBelow(game.terrain, s.x, s.z, s.y+.3, 1.5)
    if (g !== null && s.y-g < .06) { s.vy = 0; continue }
    busy = true
    s.vy += GRAVITY*DT
    s.y = Math.max(g ?? -99, s.y-s.vy*DT)
    if (s.y > 0) continue
    tell(game, s, "lost")
    const u = find(game, s.owner)
    if (u) letStation(game, u)
    game.stations.splice(game.stations.indexOf(s), 1)
  }
  return busy
}

function leaveAim(game, phase) {
  Object.assign(game, {phase, target: null, route: null, climb: null, jet: null, bot: null, quiet: 0})
  letGo(game.terrain, find(game, game.active))
}

/** How far, in radians, a shot of the active unit may stray now. 0 when it took its time. */
export const stray = (game, u) => (game.squad ? u.went > CALM.metres : WALK.metres-game.walkLeft > CALM.metres || game.flown === game.turn) ? CALM.stray*(u.waited ? .5 : 1)*(game.squad && u.role === "Recon" ? .4 : 1) : 0

export function preview(game, fire) {
  if (refuse(game, {...fire, type: "fire"}, false)) return []
  const points = []
  trace(game, gun(game, find(game, fire.id)), fire, points)
  return points
}

export function step(game) {
  if (game.phase !== "over" && game.phase !== "setup") {
    game.tick++
    if (game.phase === "aim") aim(game)
    else {
      if (game.phase === "shot") fire(game)
      game.sinking = sink(game)
      tumble(game)
      if (game.phase === "settle") settle(game)
    }
  }
  const events = game.pending
  game.pending = []
  return events
}

function moved(game, u) {
  say(game, "moved", {kind: "unit", id: u.id, x: u.x, y: u.y, z: u.z, yaw: u.yaw, falling: u.falling})
}

function aim(game) {
  const u = find(game, game.active)
  if (game.teams[u.team].computer) {
    const cmd = think(game, u)
    if (cmd) obey(game, cmd, true)
    if (game.phase !== "aim") return
  }
  const left = game.walkLeft, went = walk(game, u)
  if (game.squad) {
    const distance = left-game.walkLeft
    u.went += distance
    if (u.role === "Assault") game.walkLeft += distance*.12
  }
  if (game.test) game.walkLeft = Math.max(game.walkLeft, WALK.metres-CALM.metres-.5)      // no end to walking, but a long walk still costs accuracy
  if (went) {
    moved(game, u)
    const s = stationOf(game, u)
    if (s?.carried) Object.assign(s, {x: u.x, y: u.y, z: u.z})
  }
  if (!game.test && !game.squad && --game.ticksLeft <= 0) leaveAim(game, "settle")
}

function fire(game) {
  for (const s of [...game.shots]) {
    let end = s.bore ? bore(game, s) : fly(game.terrain, game.units, game.wind, s)
    if (end === "hit" && spec(s.weapon).bore && !s.bore) {
      const v = Math.sqrt(s.vx*s.vx + s.vy*s.vy + s.vz*s.vz) || 1, {speed, metres} = spec(s.weapon, s.tier).bore
      Object.assign(s, {vx: s.vx/v*speed, vy: s.vy/v*speed, vz: s.vz/v*speed, bore: {left: metres, next: 0}})
      end = ""
    }
    say(game, "moved", {kind: "shot", id: s.id, weapon: s.weapon, x: s.x, y: s.y, z: s.z})
    if (!end) continue
    game.shots.splice(game.shots.indexOf(s), 1)
    if (end !== "out") explode(game, s)
  }
  if (!game.shots.length) { game.phase = "settle"; game.quiet = 0 }
}

function bore(game, s) {                       // tunnels straight on until it runs out or breaks through
  const {speed, radius, every} = spec(s.weapon, s.tier).bore, b = s.bore, go = speed*DT
  if (b.left <= 0) return "hit"
  if (b.next <= 0) {
    if (!dig(game, s.x, s.y, s.z, radius, true)) return "hit"
    b.next = every
  }
  s.x += s.vx*DT; s.y += s.vy*DT; s.z += s.vz*DT
  b.next -= go; b.left -= go
  return ""
}

function dig(game, x, y, z, radius, drill = false) {
  const chunks = carve(game.terrain, x, y, z, radius, drill)
  if (!chunks.length) return false
  say(game, "terrainChanged", {chunks, carve: {x, y, z, radius}})
  loosen(game)
  return true
}
const alight = (game, list) => { for (const w of list) say(game, "wood", {id: w.id, kind: w.kind, state: w.state, x: w.x, y: w.y, z: w.z}) }
const loosen = game => { for (const u of game.units) if (u.alive && !u.falling && !supported(game.terrain, u)) drop(u) }

function collapse(game, x, y, z, radius) {     // what a blast cut off falls apart
  const fell = crumble(game.terrain, x, y, z, radius, LOOSE)
  if (!fell) return
  say(game, "terrainChanged", {chunks: fell.chunks, fell: fell.points})
  loosen(game)
}

function score(game, u, points) {               // whoever has the turn earns what the other team loses
  const team = find(game, game.active).team
  if (team !== u.team) game.teams[team].points += points
}

function hurt(game, u, amount, cause) {
  amount = Math.min(u.health, amount)
  if (amount <= 0) return
  u.health -= amount
  score(game, u, amount)
  say(game, "damaged", {id: u.id, amount, health: u.health, cause})
  if (!u.health) die(game, u, cause)
}

function die(game, u, cause) {
  letStation(game, u)
  score(game, u, u.health+POINTS.kill)
  Object.assign(u, {alive: false, falling: false, health: 0, vx: 0, vy: 0, vz: 0})
  say(game, "died", {id: u.id, cause})
}

// While a base stands, blasts cannot dig into it or under it: only its health counts.
const guard = game => { game.terrain.guard = game.bases.filter(b => b.alive) }

function pound(game, x, y, z, w) {             // what a blast does to the bases
  for (const b of game.bases) {
    if (!b.alive) continue
    const amount = Math.min(b.health, Math.round(w.damage*(w.breach ?? 1)*TECH.walls.through[game.teams[b.team].tech.walls]*Math.max(0, 1-gap(b, x, y, z)/w.blast)))
    if (amount <= 0) continue
    b.health -= amount
    b.alive = b.health > 0
    score(game, b, amount)
    say(game, "baseHit", {team: b.team, amount, health: b.health, x: b.x, y: b.y, z: b.z})
    if (b.alive) continue
    guard(game)
    for (const side of [-1, 1]) dig(game, b.x, b.y+1.3, b.z+side, 2.1, true)
  }
}

function explode(game, {id, owner, weapon, x, y, z}) {
  const w = strength(game, find(game, owner), weapon)
  say(game, "exploded", {shot: id, weapon, x, y, z, radius: w.blast})
  for (const u of game.units) {
    const near = u.alive ? 1-reach(u, x, y, z)/w.blast : 0
    if (near <= 0) continue
    hurt(game, u, Math.round(w.damage*near*(u.dug ? 1-CALM.cover : 1)), "blast")
    if (!u.alive) continue
    if (w.ablaze) u.ablaze = Math.max(u.ablaze, w.ablaze)
    const dx = u.x-x, dy = u.y+BODY.height/2-y, dz = u.z-z, d = Math.sqrt(dx*dx + dy*dy + dz*dz) || 1, v = w.knock*near*(game.squad && u.role === "Heavy" ? .7 : 1)
    drop(u, dx/d*v, dy/d*v + 2*near, dz/d*v)
  }
  dig(game, x, y, z, w.crater)
  pound(game, x, y, z, w)
  collapse(game, x, y, z, w.crater+(w.bore ? w.bore.metres : 0))
  alight(game, scorch(game, x, y, z, weapon === "pulse" ? 0 : w.blast))
}

function tumble(game) {
  for (const u of game.units) {
    if (!u.alive || !u.falling) continue
    const pain = fall(game.terrain, u)
    moved(game, u)
    if (u.y < 0) die(game, u, "lost")
    else if (pain) hurt(game, u, pain, "fall")
  }
}

function settle(game) {
  const busy = game.sinking || game.units.some(u => u.falling)
  if (busy && ++game.settling < SETTLE_LIMIT) { game.quiet = 0; return }
  if (++game.quiet < PAUSE) return
  for (const u of game.units) u.falling = false
  // Resolve all craters, collapse and falls first. Burn and research tick only once per team turn.
  if (game.chain && follow(game)) return
  for (const u of game.units) if (u.alive && u.ablaze) { u.ablaze--; hurt(game, u, FIRE.damage, "fire") }
  alight(game, burn(game, (u, amount) => hurt(game, u, amount, "fire")))
  const left = [0, 1].filter(t => game.units.some(u => u.alive && u.team === t))
  const next = 1-find(game, game.active).team, done = left.length === 2 && advance(game, next)
  if (done) say(game, "researched", done)
  const nuke = game.teams.findIndex(t => t.tech.nuke >= TECH.nuke.steps)
  if (left.length === 2 && nuke < 0) return begin(game, next)
  game.phase = "over"
  game.winner = nuke >= 0 ? nuke : left.length ? left[0] : null
  if (game.winner !== null) game.teams[game.winner].points += POINTS.win
  say(game, "gameOver", {winner: game.winner, nuke: nuke >= 0})
}

export function snapshot(game) {
  const {terrain, ...rest} = game
  return {...JSON.parse(JSON.stringify(rest)), ...(terrain.plan ? {} : {bare: true}), density: pack(terrain.data)}      // bare: ground that is no map
}

export function restore(data) {
  if (!data || data.version !== VERSION || !Array.isArray(data.units) || !Array.isArray(data.stations) || !Array.isArray(data.wood) || !Array.isArray(data.bases) || !Array.isArray(data.shots) || !Array.isArray(data.pending) || !Number.isSafeInteger(data.land))
    throw new Error("Not a snapshot this version knows")
  const {density, bare, ...rest} = data, terrain = emptyTerrain()
  unpack(density, terrain.data)
  if (!bare) terrain.plan = layout(rest.land)
  Object.defineProperty(terrain, "worn", {value: true, enumerable: false})      // may have holes: its layers come from the map as it was built
  const game = {...JSON.parse(JSON.stringify(rest)), terrain}
  for (const t of game.teams) t.cooldowns ??= {}
  for (const u of game.units) Object.assign(u, CLASSES[Number(u.id[1])-1])
  guard(game)
  return game
}
