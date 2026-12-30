// A small stand-in with the interface in CONTRACT.md, for building the page before the real rules.
// Flat islands, plain arcs, no bounces, wind, falling damage or computer. Not for playing.
export const LABELS = {
  weapons: {rocket: "Ion Rocket", grenade: "Pulse Grenade", digger: "Bore Drone"},
  wind: "Solar wind",
  causes: {blast: "Blasted", fall: "Hard landing", lost: "Lost in space"},
}

const DT = 1/60, G = 9.8, NAMES = ["rocket", "grenade", "digger"]
const no = reason => ({ok: false, reason}), yes = () => ({ok: true, reason: ""})
const num = (...v) => v.every(n => typeof n === "number" && Number.isFinite(n))

const grid = () => ({nx: 128, ny: 64, nz: 64, voxel: .5, origin: {x: -32, y: 0, z: -16}, chunk: 16, cx: 8, cy: 4, cz: 4,
  data: new Uint8Array(128*64*64)})

function shape(t, x0, y0, z0, x1, y1, z1, change) {   // change(x, y, z, old) -> metres inside, within a box
  const chunks = new Set(), v = t.voxel, o = t.origin
  const lo = (a, b) => Math.max(0, Math.floor((a-b)/v)), hi = (a, b, n) => Math.min(n-1, Math.ceil((a-b)/v))
  for (let k = lo(z0, o.z); k <= hi(z1, o.z, t.nz); k++) for (let j = lo(y0, o.y); j <= hi(y1, o.y, t.ny); j++)
    for (let i = lo(x0, o.x); i <= hi(x1, o.x, t.nx); i++) {
      const n = i + t.nx*(j + t.ny*k), old = t.data[n]
      const now = change(o.x+i*v, o.y+j*v, o.z+k*v, old)
      if (now === old) continue
      t.data[n] = now
      for (const c of [k-2, k+1]) for (const b of [j-2, j+1]) for (const a of [i-2, i+1]) {
        const p = Math.floor(a/16), q = Math.floor(b/16), r = Math.floor(c/16)
        if (p >= 0 && q >= 0 && r >= 0 && p < 8 && q < 4 && r < 4) chunks.add(p + 8*(q + 4*r))
      }
    }
  return [...chunks].sort((a, b) => a-b)
}
const level = metres => Math.round(127.5 + 127.5*Math.max(-1, Math.min(1, metres)))

function solid(t, x, y, z) {
  const i = Math.round((x-t.origin.x)/t.voxel), j = Math.round((y-t.origin.y)/t.voxel), k = Math.round((z-t.origin.z)/t.voxel)
  return i >= 0 && j >= 0 && k >= 0 && i < t.nx && j < t.ny && k < t.nz && t.data[i + t.nx*(j + t.ny*k)] > 127
}

export function createGame({seed = 1, teams = [{name: "One"}, {name: "Two"}]} = {}) {
  const terrain = grid()
  for (const c of [-15, 15]) shape(terrain, c-12, 8, -12, c+12, 20, 12, (x, y, z, old) => {
    const r = Math.sqrt((x-c)**2 + z*z)/11
    return Math.max(old, level(Math.min(18-y, (y-18+9*(1-r*r))*.55)))
  })
  const unit = (id, team, x, z) => ({id, team, x, y: 18, z, yaw: team ? -Math.PI/2 : Math.PI/2, health: 100, alive: true, weapon: "rocket", falling: false})
  const game = {fake: true, seed, tick: 0, turn: 0, active: "a1", phase: "aim", ticksLeft: 2700, walkLeft: 8, wind: {x: 0, z: 0},
    teams: teams.map(t => ({name: String(t.name), computer: false})), terrain, shots: [], shotCount: 0, target: null, pending: [],
    units: [unit("a1", 0, -15, -3), unit("a2", 0, -17, 4), unit("b1", 1, 15, 3), unit("b2", 1, 17, -4)]}
  begin(game, "a1")
  return game
}

const say = (game, type, more) => game.pending.push({type, tick: game.tick, ...more})
const find = (game, id) => game.units.find(u => u.id === id)

function begin(game, id) {
  Object.assign(game, {active: id, turn: game.turn+1, phase: "aim", ticksLeft: 2700, walkLeft: 8, target: null})
  say(game, "turnStarted", {id, team: find(game, id).team, turn: game.turn, wind: {...game.wind}, seconds: 45, walk: 8})
}

function next(game) {
  const left = [0, 1].filter(t => game.units.some(u => u.alive && u.team === t))
  if (left.length < 2) {
    game.phase = "over"
    game.winner = left.length ? left[0] : null
    return say(game, "gameOver", {winner: game.winner})
  }
  const order = ["a1", "b1", "a2", "b2"], at = order.indexOf(game.active)
  const other = [1, 2, 3, 4].map(n => order[(at+n)%4]).find(id => find(game, id).alive && find(game, id).team !== find(game, game.active).team)
  begin(game, other)
}

function check(game, cmd) {
  if (!cmd || typeof cmd !== "object" || !["walk", "weapon", "fire", "endTurn"].includes(cmd.type)) return "bad-command"
  if (!find(game, cmd.id)) return "unknown-unit"
  if (game.phase === "over") return "game-over"
  if (cmd.id !== game.active) return "not-your-turn"
  if (game.phase !== "aim") return "wrong-phase"
  if (cmd.type === "walk") return !num(cmd.x, cmd.z) ? "bad-command" : game.walkLeft <= 0 ? "no-walk-left" : ""
  if (cmd.type === "weapon") return NAMES.includes(cmd.name) ? "" : "unknown-weapon"
  if (cmd.type === "fire") return num(cmd.yaw, cmd.pitch, cmd.power) && cmd.power >= 0 && cmd.power <= 1 &&
    Math.abs(cmd.pitch) <= Math.PI/2 ? "" : "bad-command"
  return ""
}

function launch(game, cmd) {
  const u = find(game, cmd.id), v = 24*cmd.power, c = Math.cos(cmd.pitch)
  const d = {x: Math.sin(cmd.yaw)*c, y: Math.sin(cmd.pitch), z: Math.cos(cmd.yaw)*c}
  return {weapon: u.weapon, x: u.x+d.x, y: u.y+1.1+d.y, z: u.z+d.z, vx: d.x*v, vy: d.y*v, vz: d.z*v}
}

function fly(game, s) {   // "" while flying
  s.vy -= G*DT
  s.x += s.vx*DT; s.y += s.vy*DT; s.z += s.vz*DT
  if (s.y < -5) return "out"
  return solid(game.terrain, s.x, s.y, s.z) ? "hit" : ""
}

export function command(game, cmd) {
  const reason = check(game, cmd)
  if (reason) return no(reason)
  const u = find(game, cmd.id)
  if (cmd.type === "walk") game.target = {x: cmd.x, z: cmd.z}
  if (cmd.type === "weapon") u.weapon = cmd.name
  if (cmd.type === "endTurn") { game.phase = "settle"; game.target = null }
  if (cmd.type === "fire") {
    const s = {id: "s" + ++game.shotCount, ...launch(game, cmd)}
    game.shots.push(s)
    Object.assign(game, {phase: "shot", target: null})
    u.yaw = cmd.yaw
    const {id, ...rest} = s
    say(game, "fired", {id: u.id, shot: id, ...rest})
  }
  return yes()
}

export function preview(game, fire) {
  if (check(game, {...fire, type: "fire"})) return []
  const s = launch(game, fire), points = [{x: s.x, y: s.y, z: s.z}]
  for (let n = 1; n < 900; n++) {
    const end = fly(game, s)
    if (end || n%3 === 0) points.push({x: s.x, y: s.y, z: s.z})
    if (end) break
  }
  return points
}

function explode(game, s) {
  const at = {x: s.x, y: s.y, z: s.z}, r = 3
  say(game, "exploded", {shot: s.id, weapon: s.weapon, ...at, radius: 4.5})
  const chunks = shape(game.terrain, at.x-r-1, at.y-r-1, at.z-r-1, at.x+r+1, at.y+r+1, at.z+r+1, (x, y, z, old) =>
    Math.min(old, level(Math.sqrt((x-at.x)**2 + (y-at.y)**2 + (z-at.z)**2) - r)))
  if (chunks.length) say(game, "terrainChanged", {chunks, carve: {...at, radius: r}})
  for (const u of game.units) {
    const d = Math.sqrt((u.x-at.x)**2 + (u.y+.8-at.y)**2 + (u.z-at.z)**2)
    if (!u.alive || d >= 4.5) continue
    const amount = Math.min(u.health, Math.round(50*(1-d/4.5)))
    u.health -= amount
    say(game, "damaged", {id: u.id, amount, health: u.health, cause: "blast"})
    if (!u.health) { u.alive = false; say(game, "died", {id: u.id, cause: "blast"}) }
  }
}

export function step(game) {
  if (game.phase !== "over") advance(game)
  const events = game.pending
  game.pending = []
  return events
}

function advance(game) {
  game.tick++
  const u = find(game, game.active)
  if (game.phase === "aim") {
    if (game.target) {
      const dx = game.target.x-u.x, dz = game.target.z-u.z, d = Math.sqrt(dx*dx + dz*dz), go = Math.min(d, .05, game.walkLeft)
      const x = d ? u.x+dx/d*go : u.x, z = d ? u.z+dz/d*go : u.z
      if (go < 1e-6 || !solid(game.terrain, x, u.y-.6, z)) game.target = null
      else {
        Object.assign(u, {x, z, yaw: Math.atan2(dx, dz)})
        game.walkLeft -= go
        say(game, "moved", {kind: "unit", id: u.id, x, y: u.y, z, yaw: u.yaw, falling: false})
      }
    }
    if (--game.ticksLeft <= 0) game.phase = "settle"
  } else if (game.phase === "shot") {
    const s = game.shots[0], end = fly(game, s)
    say(game, "moved", {kind: "shot", id: s.id, weapon: s.weapon, x: s.x, y: s.y, z: s.z})
    if (end) { game.shots = []; game.phase = "settle" }
    if (end === "hit") explode(game, s)
  } else {
    for (const v of game.units) {
      if (!v.alive) continue
      v.falling = !solid(game.terrain, v.x, v.y-.3, v.z)
      if (!v.falling) continue
      v.y -= .2
      say(game, "moved", {kind: "unit", id: v.id, x: v.x, y: v.y, z: v.z, yaw: v.yaw, falling: true})
      if (v.y < 0) { v.alive = v.falling = false; v.health = 0; say(game, "died", {id: v.id, cause: "lost"}) }
    }
    if (!game.units.some(v => v.falling)) next(game)
  }
}

export function snapshot(game) {
  const {terrain, ...rest} = game
  return JSON.parse(JSON.stringify({...rest, density: Array.from(terrain.data)}))
}

export function restore(data) {
  if (!data?.fake) throw new Error("Not a snapshot of the stand-in game")
  const {density, ...rest} = JSON.parse(JSON.stringify(data)), terrain = grid()
  terrain.data.set(density)
  return {...rest, terrain}
}
