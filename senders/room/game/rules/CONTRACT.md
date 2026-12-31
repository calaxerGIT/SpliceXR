# Sky Lobbers rules: contract

Working title. An original 3D turn-based artillery game for the Splice XR phone page.
These files hold the rules only: no DOM, Three.js or network code. Claude owns this folder.
ChatGPT owns graphics, hand input and page integration.

```js
import { createGame, command, step, preview, snapshot, restore } from "./game/rules/index.js"
```

`phone.py` on every current branch serves only `/`, `/hands/*` and fixed paths. Integration must add a
fixed list of these files, served as `text/javascript`: `index.js`, `settings.js`, `math.js`, `terrain.js`,
`bodies.js`, `shots.js`, `stations.js`, `wood.js`, `bot.js`. Tests need not be served.

## Skin packs

The owner's plan: the first and main skin is **2030 warfare**, and its models and interface should feel like a
high-tech war simulation. Sci-fi/space, fantasy and medieval packs may follow. They are not started.

Skins belong to the page. The rules know nothing about them, and these lines keep it that way:

- A skin is looks, words and sounds only. It never changes gravity, damage, sizes, distances or timing.
- The rules use plain ids: weapons `rocket`, `grenade`, `digger`, causes `blast`, `fall`, `lost`, teams 0 and 1.
  Each skin supplies its own words, models and effects for all of them. Never show an id or compare shown text with one.
- A unit's model must fit the body above (1.6 m tall, 0.4 m radius), because that is what shots hit.
- A skin is a choice on one phone. It is not in commands, events or snapshots, so two players may use different skins
  in one game, and a skin can change in the middle of a game.
- All designs, names, art and sounds must be original: no real armies, makers or insignia, and nothing from other games.

## Units and axes

- Metres, seconds, radians. Y up, right-handed, as in Three.js.
- One `step` is 1/60 s, whatever the display rate. Keep an accumulator and limit catch-up (about 5 steps a frame).
- Yaw 0 looks along +Z and yaw π/2 along +X. A model that faces +Z can use `rotation.y = yaw`.
- Pitch 0 is level and π/2 is straight up.
- Aim direction: `(sin yaw · cos pitch, sin pitch, cos yaw · cos pitch)`.
- A unit's `x, y, z` is the point between its feet. It is 1.6 m tall with a 0.4 m radius.

## Functions

| Call | Result |
| --- | --- |
| `createGame({seed, teams, first?, size?})` | A game. `size` is soldiers a team, 1 to 4, 2 unless given. `seed` is a whole number: use a new one for each game. `teams` is two of `{name, computer?, level?, loadout?}`. `first` is the team that starts, 0 unless given |
| `command(game, cmd)` | `{ok: true, reason: ""}` or `{ok: false, reason}`. A refused command changes nothing |
| `step(game)` | Advances 1/60 s and returns an array of events |
| `preview(game, fire)` | `[{x, y, z}, …]`, one point per 3 steps. Last is the explosion, or where a digger enters the ground. Never changes the game. `[]` if `fire` would be refused |
| `snapshot(game)` | Plain data, safe for `JSON.stringify`, at any moment |
| `restore(data)` | A new game that continues exactly. Throws on data it does not know |
`squad: true` plays without a clock. Both teams get 24 m of stamina a turn (`game.walkLeft`), shared by all their units: `select` is allowed at any time while nobody is moving, and one shot ends the turn. Accuracy counts what the shooter moved (`unit.went`), not the team. `setup: true` starts in phase "setup", where both teams are placed with `deploy`; `game.placed` says who is ready. `idle(game)` is true while nothing can happen without a command. Two devices that only step while it is false, and give the same commands at the same `game.tick`, stay the same.

`test: true` unlocks everything for trying things out: every weapon at tier III, both steps of arms and a jet pack for everyone. Turns have no time limit and walking never runs out.

The team that starts has an advantage, so let the other one start a rematch.

`loadout` is `{weapon: level}` with levels 1 to 3. `rocket` and `mortar` are always there, and at most 2 more may be named.
Without it a team has every hand weapon at level 1. Each level above the first adds 12% damage and 6% blast radius. Big weapons
have no levels. A team earns a point for each health the other team loses in its turn, 25 for each soldier and 50 for the win.
Prices, and what is always there, are in `settings.js`. Keeping points between games is the page's work.

A team with `computer: true` plays by itself inside `step`. The page sends nothing for it.
`level` is how well it aims: `easy`, `normal` (unless given) or `hard`.

## Commands

| Command | Meaning |
| --- | --- |
| `{type: "walk", id, x, y, z}` | Walk to this place on whichever level `y` is, finding the way over ramps and through tunnels. Without `y`: walk straight towards it. A new walk replaces the old one. To stop, walk to where the unit is |
| `{type: "jet", id, x, y, z}` | Fly to this place. Needs a care package with a jet pack, which holds 2 flights, one a turn, each up to 16 m along its path. The turn goes on |
| `{type: "weapon", id, name}` | `rocket`, `grenade`, `mortar`, `flak`, `pulse` or `digger`, or the big weapon this unit owns. Remembered per unit |
| `{type: "take", id}` | Become the owner of the nearest big weapon within 2.5 m, also one of the other team's. From then on this unit can fire it from anywhere. A unit owns one at a time |
| `{type: "lift", id}` | Pick up the big weapon this unit owns, from within 2.5 m. It moves along and cannot fire |
| `{type: "place", id}` | Put it down here, from this unit's next turn on |
| `{type: "fire", id, yaw, pitch, power}` | Fires the chosen weapon. `power` 0 to 1, `pitch` -π/2 to π/2. Ends walking |
| `{type: "strike", id, chain: [{id, yaw, pitch, power}, …]}` | Squad games. One to four operators of the team fire their specials (`unit.signature`), one after another in this order, and the turn ends. Refused as a whole with `invalid-chain` or `cooldown`. One who dies before their shot keeps the special |
| `{type: "research", id, name}` | `walls` (2 steps), `arms` (2), `jet` (1, the jet pack) or `nuke` (4, after both of `arms`). Needs this unit within 3 m of its own base. It becomes the researcher: this turn ends, and it takes no more turns while others of its team live. A step is done after 2 turns of the team, and work goes on with the next. If the team has a researcher, this changes the subject for free |
| `{type: "package", id, to, name}` | Drops a care package with researched `arms` or `jet` on operator `to`. Free, but the team needs an operator beside its base. Each operator gets at most one a round (one team turn), one step of `arms` each time |
| `{type: "deploy", team, places, ready}` | Only in phase "setup": stands the team at `places`, one `{x, y, z}` for each unit, on its own half. `ready: true` fixes them, and once both teams are ready the first turn begins |
| `{type: "select", id, to}` | Operator `to` of the same team takes this turn instead. Only before anyone walked or flew, in a test game at any time. Turns go round from the one that was chosen |
| `{type: "recall", id}` | The researcher takes turns again. Free |
| `{type: "endTurn", id}` | Gives up the rest of the turn |

`id` is the unit's id and must be the active unit. `preview` takes the same fields as `fire`.

Reasons: `already-moved`, `dead`, `researching` (for `select`), `bad-command`, `unknown-unit`, `game-over`, `not-your-turn`, `computer-turn`, `wrong-phase`,
`falling`, `unknown-weapon`, `not-at-base`, `base-lost`, `researched` (all steps done), `needs-arms`, `no-researcher`, `no-jet` (no jet pack delivered), `not-researched`, `has-it`, `one-a-round`, `not-packed` (not in the loadout), `no-station` (not near, or not the owner), `carried`, `too-soon`, `empty` (no rounds left), `no-walk-left`, `no-route` (not reachable on foot), and for the jet pack `no-fuel`, `flown` (once a turn),
`too-far`, `blocked` (ground or a unit is in the way), `no-footing` (nothing to stand on there).

A walk stops at the target, at walls, at other units, when the metres run out, and before any drop of
more than 3 m. Walking therefore never kills. Units climb by themselves: ledges up to 1.2 m, and walls up to 4.8 m, which use up 1.5 m of walking for each metre; while they climb
or hop down, `walk` and `fire` give `falling`.

Twelve weapons. A team's `loadout` gives each one a tier from 1 to 3 (big weapons too; 1 unless given). `TIERS` in `settings.js`
has the numbers, and tier III keeps what II brought.

| Weapon | What sets it apart | Tier II | Tier III |
| --- | --- | --- | --- |
| `rocket` | Explodes on contact, full wind | Faster, half the wind | Bigger, stronger blast |
| `grenade` | Bounces, passes units, explodes after 3 s | Stops rolling away | Bigger blast and crater |
| `mortar` | Always steep (50° or more), over walls | Hardly any wind | Two shells |
| `flak` | Goes off 2.6 m above the ground | Wider burst | Three shells |
| `pulse` | Throws people far, little harm, no fires | Throws farther | Wider, and it hurts |
| `digger` | Tunnels 8 m, then explodes | 13 m | Stronger blast |
| `breaker` | 2.6 times the harm to a base, weak on people | 3.4 times | Double crater |
| `thermite` | Whoever it hits burns for 2 turns, 8 health each | 3 turns | Wider fire |
| `seeker` | On the way down it turns to an enemy within 7 m | 11 m | Turns faster, hits harder |
| `siege` | Big, 2 rounds, largest crater | Faster, no wind | Bigger blast |
| `salvo` | Big, 2 rounds, five rockets side by side | Seven | Stronger |
| `rail` | Big, 3 rounds, nearly straight, through 5 m of ground | 10 m | A third more harm |

**Taking time pays.** After at most 2 m of walking and no flight, a shot goes exactly along the aim line. Otherwise it strays by up to
0.03 radians (about 0.7 m at 25 m), half as much if that unit's last turn ended with `endTurn`. `endTurn` also digs the unit in
(`unit.dug`): blasts do 30% less until its next turn. `stray(game, unit)` says how far a shot may go wrong now.

Falls of more than 3 m hurt, 8 health a metre.

## Events

Every event has `type` and `tick`. They are plain data, in the order in which they happened.
Results of a command arrive with the next `step`. The first `step` returns the first `turnStarted`.

| type | Fields |
| --- | --- |
| `selected` | `id, team`: another operator takes the turn |
| `turnStarted` | `id, team, turn, wind: {x, z}, seconds, walk` |
| `moved` | `kind: "unit", id, x, y, z, yaw, falling` or `kind: "shot", id, weapon, x, y, z` |
| `jet` | `id, x, y, z` (where it will land), `left` (flights) |
| `fired` | `id, shot, weapon, x, y, z, vx, vy, vz` |
| `exploded` | `shot, weapon, x, y, z, radius` (blast radius) |
| `package` | `id` (who got it), `name, x, y, z` |
| `lab` | `team, id, name` when a researcher starts or changes the subject, `null` when recalled |
| `researched` | `id, team, name, step, of` when a step is done |
| `baseHit` | `team, amount, health, x, y, z` when a blast harms a base. It is destroyed at 0 |
| `terrainChanged` | `chunks: [index, …], carve: {x, y, z, radius}`, or `fell: [{x, y, z}, …]` in place of `carve` when loose ground fell apart |
| `station` | `what: "taken", "lifted", "placed" or "lost"`, `station, weapon, id` (owner), `x, y, z, rounds` |
| `wood` | `id, kind, state, x, y, z` when a tree or bush changes |
| `damaged` | `id, amount, health, cause: "blast", "fall" or "fire"` |
| `died` | `id, cause: "blast", "fall", "fire" or "lost"` (`lost` is below the islands) |
| `gameOver` | `winner` (team index, or `null` for a draw), `nuke` (true when research won it) |

A shot that leaves the world disappears without `exploded`: drop shot models that are not in `game.shots`.
`digger` sends several `terrainChanged` as it tunnels, then `exploded`.

## Reading the game

Read these at any time and never write them. Everything else on `game` is private.

```
game.tick, game.turn, game.active (unit id), game.winner (undefined until over)
game.phase      "aim" | "shot" | "settle" | "over"    commands work only in "aim"
game.ticksLeft  of the 45 s turn; counts down only in "aim"
game.walkLeft   metres, 10 a turn
game.jet        what is left of a flight, or null
game.wind       {x, z}, a push in m/s². Changes every turn
game.teams[i]   {name, computer, level, loadout, points, tech: {walls, arms, jet, nuke}, lab: {id, name, left} or null}
game.units[i]   {id, team, x, y, z, yaw, health, alive, weapon, jets, kit: {arms, jet}, packed, ablaze (turns left on fire), dug, waited, station (id or null), falling}    ids a1 … a4, b1 … b4
game.stations[i]  {id, weapon, x, y, z, yaw, pitch, rounds, owner (unit id or null), carried, since}    big weapons on the map
game.bases[i]   {team, x, y, z, health, alive}    a block 3.2 by 4 m and 2.6 m high, 300 health and more with walls
game.wood[i]    {id, kind: "tree" | "bush", x, y, z, size, turn, state: "whole" | "burning" | "burnt" | "gone"}
game.shots[i]   {id, weapon, x, y, z, vx, vy, vz}
game.terrain    below
```

## Fire control

`ballistics.js` tells what a fire-control computer would show. It reads the game and changes nothing.
`solve(game, unit, {yaw, pitch, power})` returns `{arc, from, to, end, lands, range, bearing, seconds, apex, drift, windy, sees, blocked}`. `arc` is the same path as
`preview`. `drift` is how many metres the wind moves the landing. `blocked` means that ground stops the shot close by or while it still climbs.
`marks(arc, every)` gives the points where the shot has covered another so many metres, `bearing(a, b)` a compass bearing (north is -z), and `sees(terrain, a, b)` a clear line.

## Terrain

```
terrain.data    Uint8Array of densities, index = i + nx * (j + ny * k)
terrain.nx, ny, nz    160, 64, 96 samples
terrain.voxel   0.5 m between samples
terrain.origin  {x: -40, y: 0, z: -24}, the position of sample 0,0,0
terrain.chunk   16 cells along each edge of a chunk
terrain.cx, cy, cz    10, 4, 6 chunks. Chunk index = a + cx * (b + cy * c)
```

- Density is 0 (empty) to 255 (solid). The surface is at 127.5, so marching cubes or surface nets can
  interpolate it. Outside the grid counts as 0.
- Chunk `(a, b, c)` has cells `16a … 16a+15` and so on, and shares the sample layer at `16a+16` with its
  neighbour. `terrainChanged` also lists a chunk when only its shared layer, or the one sample around it used
  for normals, changed. Rebuild exactly the listed chunks.
- `terrain.data` is changed in place. Build all 240 chunks after `createGame` and after `restore`.
- The map is two mirrored islands of open terraces: a low ledge with a sunken road (about 6.6 m), main ground (11.4), a
  middle terrace (15), a summit (19) and an outer terrace (13.2), and two islands (11.4) that both share, joined by sloping paths, with a thin bridge over the gap. About 93% of standing room
  is reachable on foot; the rest, such as the floating rocks, needs the jet pack. Cover is 0.9 to 1.5 m high (`blocks` have a `kind`: `barrier`, `bags`, `crate`, `wall`) and the road is open
  to the sky except under a short arch at each end, so nobody can hide from every shot.
- `terrain.plan` says where things stand on the untouched map, for decoration: `paths` (lists of `[x, y, z]`), `road`
  `{u, y, half, z, open}` (at `x = ±u`, along z from `-z` to `z`, without a roof between the two values of `open`), `outcrops` and `blocks` `{x, y, z, …}`. It never changes.
- The ground has three layers, counted from the surface as it was built: topsoil to 2.05 m, concrete to 2.95 m, then bedrock. `LAYERS` in
  `settings.js` says how much of a crater's radius each lets through: all, 80% and 62%. `carve.radius` in events is always the full radius. Tunnels are the
  same size in every layer. `layers(terrain)` in `terrain.js` gives the heights where layers begin, also after a restore.
- Each team has a base on its outer terrace. A blast cannot dig into it or under it while it stands. A team wins
  when the other has no soldiers left, or when it finishes its nuke. Without its base a team cannot research any more.
  Each step of walls adds 150 health and lets 20% less damage through. Each step of arms adds 12% damage for the operators who got it in a package.
- Walking goes round other units where there is room.
- Ground that an explosion cuts off falls apart if it is small. Floating rocks stay until their middle is hit.
- Explosions light trees and bushes. Fire burns for three turns, hurts whoever stands in it (8 a turn), and spreads up to 4 m.
- Units below `y = 0` are lost.

## Checks

```
cd senders/room/game/rules
npm test         # Node 22 or later, nothing to install
npm run bench    # times on this computer
```
