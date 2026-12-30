// Sky Lobbers rules. The interface is in CONTRACT.md. No DOM, graphics or network code belongs here.
import {buildMap, carve, emptyTerrain, inside, layout, pack, unpack} from "./terrain.js"
import {drop, fall, letGo, supported, walk} from "./bodies.js"
import {fly, launch, reach, trace} from "./shots.js"
import {cos, random, sin} from "./math.js"
import {think} from "./bot.js"
import {flight, footing, route} from "./paths.js"
import {BODY, DT, HEALTH, JET, LEVELS, MAP, PAUSE, TURN_TICKS, WALK, WEAPONS, WIND} from "./settings.js"

const VERSION = 2, SETTLE_LIMIT = 20*60
const say = (game, type, more) => { game.pending.push({type, tick: game.tick, ...more}) }
const find = (game, id) => game.units.find(u => u.id === id)
const real = (...v) => v.every(n => typeof n === "number" && Number.isFinite(n) && Math.abs(n) <= 1e6)

export function createGame({seed = 1, teams = [{name: "One"}, {name: "Two"}], first = 0} = {}) {
  if (!Number.isSafeInteger(seed)) throw new Error("seed must be a whole number")
  if (!Array.isArray(teams) || teams.length !== 2 || !teams.every(t => t && typeof t === "object")) throw new Error("teams must be two teams")
  if (!teams.every(t => t.level === undefined || typeof t.level === "string" && Object.hasOwn(LEVELS, t.level))) throw new Error("level must be easy, normal or hard")
  if (first !== 0 && first !== 1) throw new Error("first must be 0 or 1")
  const game = {version: VERSION, seed, rng: seed | 0, tick: 0, turn: 0, phase: "aim", active: null, ticksLeft: 0, walkLeft: 0, quiet: 0, settling: 0,
    wind: {x: 0, z: 0}, teams: teams.map((t, i) => ({name: String(t.name ?? `Team ${i+1}`), computer: t.computer === true, level: t.level ?? "normal"})),
    units: [], shots: [], shotCount: 0, target: null, route: null, climb: null, jet: null, bot: null, last: [-1, -1], pending: [], terrain: null}
  game.land = Math.floor(random(game)*2**31)       // the seed of the map alone
  game.terrain = buildMap(game.land)
  const tiers = random(game) < .5 ? [MAP.ground, MAP.middle] : [MAP.ground, MAP.upper]     // the same heights for both teams
  for (const team of [0, 1]) for (const n of [0, 1]) {
    const {x, y, z} = place(game, team ? 1 : -1, tiers[n])
    game.units.push({id: "ab"[team]+(n+1), team, x, y, z, yaw: team ? -Math.PI/2 : Math.PI/2, health: HEALTH, alive: true, weapon: "rocket", jets: JET.flights,
      falling: false, vx: 0, vy: 0, vz: 0, peak: y, still: 0, hop: 0})
  }
  begin(game, first)
  return game
}

function place(game, side, height) {           // level ground with room around it, away from the others
  const t = game.terrain
  for (let n = 0; ; n++) {
    const x = side*(9+random(game)*17), z = (random(game)-.5)*22, y = footing(t, x, height+.6, z), ease = n/400
    if (y === null || Math.abs(y-height) > 1.3+ease) continue
    if ([[1, 0], [-1, 0], [0, 1], [0, -1]].some(([a, b]) => {
      const g = footing(t, x+a, y, z+b)
      return g === null || Math.abs(g-y) > .7+ease || inside(t, x+a*.7, y+1, z+b*.7) > 0
    })) continue
    if (game.units.every(u => (u.x-x)**2 + (u.z-z)**2 > (5-Math.min(3, ease))**2)) return {x, y, z}
  }
}

function begin(game, team) {
  const mine = game.units.filter(u => u.team === team)
  for (let n = 1; n <= mine.length; n++) {
    const at = (game.last[team]+n)%mine.length
    if (mine[at].alive) { game.last[team] = at; break }
  }
  const angle = random(game)*2*Math.PI, push = random(game)*WIND
  Object.assign(game, {active: mine[game.last[team]].id, turn: game.turn+1, phase: "aim", ticksLeft: TURN_TICKS, walkLeft: WALK.metres,
    wind: {x: sin(angle)*push, z: cos(angle)*push}, target: null, route: null, climb: null, jet: null, bot: null, quiet: 0, settling: 0})
  say(game, "turnStarted", {id: game.active, team, turn: game.turn, wind: {...game.wind}, seconds: TURN_TICKS*DT, walk: WALK.metres})
}

function refuse(game, cmd, inner) {            // the reason a command is not allowed, or ""
  if (!cmd || typeof cmd !== "object" || !["walk", "jet", "weapon", "fire", "endTurn"].includes(cmd.type)) return "bad-command"
  const u = find(game, cmd.id)
  if (!u) return "unknown-unit"
  if (game.phase === "over") return "game-over"
  if (cmd.id !== game.active) return "not-your-turn"
  if (game.teams[u.team].computer && !inner) return "computer-turn"
  if (game.phase !== "aim") return "wrong-phase"
  if (cmd.type === "jet") return !real(cmd.x, cmd.y, cmd.z) ? "bad-command" : u.falling ? "falling" : u.jets <= 0 ? "no-fuel" : ""
  if (cmd.type === "walk") return !real(cmd.x, cmd.z) || cmd.y !== undefined && !real(cmd.y) ? "bad-command" : game.walkLeft <= 0 ? "no-walk-left" : u.falling ? "falling" : ""
  if (cmd.type === "weapon") return typeof cmd.name === "string" && Object.hasOwn(WEAPONS, cmd.name) ? "" : "unknown-weapon"
  if (cmd.type === "fire") {
    if (!real(cmd.yaw, cmd.pitch, cmd.power) || cmd.power < 0 || cmd.power > 1 || Math.abs(cmd.pitch) > Math.PI/2) return "bad-command"
    return u.falling ? "falling" : ""
  }
  return ""
}

export const command = (game, cmd) => obey(game, cmd, false)

function obey(game, cmd, inner) {
  const reason = refuse(game, cmd, inner)
  if (reason) return {ok: false, reason}
  const u = find(game, cmd.id)
  if (cmd.type === "walk") {
    const way = cmd.y === undefined ? [{x: cmd.x, z: cmd.z}] : route(game.terrain, u, cmd, game.units)
    if (!way) return {ok: false, reason: "no-route"}
    game.target = way.shift()
    game.route = way
  } else if (cmd.type === "jet") {
    const {path, reason} = flight(game, u, cmd), end = path?.at(-1)
    if (reason) return {ok: false, reason}
    Object.assign(game, {target: null, route: null, climb: null, jet: path})
    u.jets--
    u.falling = true
    say(game, "jet", {id: u.id, x: end.x, y: end.y, z: end.z, left: u.jets})
  }
  else if (cmd.type === "weapon") u.weapon = cmd.name
  else if (cmd.type === "endTurn") leaveAim(game, "settle")
  else {
    const s = {id: "s" + ++game.shotCount, ...launch(u, cmd)}
    u.yaw = cmd.yaw
    leaveAim(game, "shot")
    game.shots.push(s)
    say(game, "fired", {id: u.id, shot: s.id, weapon: s.weapon, x: s.x, y: s.y, z: s.z, vx: s.vx, vy: s.vy, vz: s.vz})
  }
  return {ok: true, reason: ""}
}

function leaveAim(game, phase) {
  Object.assign(game, {phase, target: null, route: null, climb: null, jet: null, bot: null, quiet: 0})
  letGo(game.terrain, find(game, game.active))
}

export function preview(game, fire) {
  if (refuse(game, {...fire, type: "fire"}, false)) return []
  const points = []
  trace(game, find(game, fire.id), fire, points)
  return points
}

export function step(game) {
  if (game.phase !== "over") {
    game.tick++
    if (game.phase === "aim") aim(game)
    else {
      if (game.phase === "shot") fire(game)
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
  if (walk(game, u)) moved(game, u)
  if (--game.ticksLeft <= 0) leaveAim(game, "settle")
}

function fire(game) {
  for (const s of [...game.shots]) {
    let end = s.bore ? bore(game, s) : fly(game.terrain, game.units, game.wind, s)
    if (end === "hit" && WEAPONS[s.weapon].bore && !s.bore) {
      const v = Math.sqrt(s.vx*s.vx + s.vy*s.vy + s.vz*s.vz) || 1, {speed, metres} = WEAPONS[s.weapon].bore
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
  const {speed, radius, every} = WEAPONS[s.weapon].bore, b = s.bore, go = speed*DT
  if (b.left <= 0) return "hit"
  if (b.next <= 0) {
    if (!dig(game, s.x, s.y, s.z, radius)) return "hit"
    b.next = every
  }
  s.x += s.vx*DT; s.y += s.vy*DT; s.z += s.vz*DT
  b.next -= go; b.left -= go
  return ""
}

function dig(game, x, y, z, radius) {
  const chunks = carve(game.terrain, x, y, z, radius)
  if (!chunks.length) return false
  say(game, "terrainChanged", {chunks, carve: {x, y, z, radius}})
  for (const u of game.units) if (u.alive && !u.falling && !supported(game.terrain, u)) drop(u)
  return true
}

function hurt(game, u, amount, cause) {
  amount = Math.min(u.health, amount)
  if (amount <= 0) return
  u.health -= amount
  say(game, "damaged", {id: u.id, amount, health: u.health, cause})
  if (!u.health) die(game, u, cause)
}

function die(game, u, cause) {
  Object.assign(u, {alive: false, falling: false, health: 0, vx: 0, vy: 0, vz: 0})
  say(game, "died", {id: u.id, cause})
}

function explode(game, {id, weapon, x, y, z}) {
  const w = WEAPONS[weapon]
  say(game, "exploded", {shot: id, weapon, x, y, z, radius: w.blast})
  for (const u of game.units) {
    const near = u.alive ? 1-reach(u, x, y, z)/w.blast : 0
    if (near <= 0) continue
    hurt(game, u, Math.round(w.damage*near), "blast")
    if (!u.alive) continue
    const dx = u.x-x, dy = u.y+BODY.height/2-y, dz = u.z-z, d = Math.sqrt(dx*dx + dy*dy + dz*dz) || 1, v = w.knock*near
    drop(u, dx/d*v, dy/d*v + 3*near, dz/d*v)
  }
  dig(game, x, y, z, w.crater)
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
  const busy = game.units.some(u => u.falling)
  if (busy && ++game.settling < SETTLE_LIMIT) { game.quiet = 0; return }
  if (++game.quiet < PAUSE) return
  for (const u of game.units) u.falling = false
  const left = [0, 1].filter(t => game.units.some(u => u.alive && u.team === t))
  if (left.length === 2) return begin(game, 1-find(game, game.active).team)
  game.phase = "over"
  game.winner = left.length ? left[0] : null
  say(game, "gameOver", {winner: game.winner})
}

export function snapshot(game) {
  const {terrain, ...rest} = game
  return {...JSON.parse(JSON.stringify(rest)), density: pack(terrain.data)}
}

export function restore(data) {
  if (!data || data.version !== VERSION || !Array.isArray(data.units) || !Array.isArray(data.shots) || !Array.isArray(data.pending) || !Number.isSafeInteger(data.land))
    throw new Error("Not a snapshot this version knows")
  const {density, ...rest} = data, terrain = emptyTerrain()
  unpack(density, terrain.data)
  terrain.plan = layout(rest.land)
  return {...JSON.parse(JSON.stringify(rest)), terrain}
}
