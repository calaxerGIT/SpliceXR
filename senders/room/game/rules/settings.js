// Every number that shapes play. Metres, seconds, radians.
export const DT = 1/60
export const GRAVITY = 9.8
export const TURN_TICKS = 45*60
export const WALK = {metres: 10, speed: 2.4, ledge: 3}
// A squad game: no clock, and all operators of a team share these metres of walking and climbing each turn. One shot ends the turn.
// Before it starts each team is placed on its own half, at least `line` from the middle and `apart` from each other.
export const SQUAD = {metres: 24, line: 3, apart: 1.2}
export const CLIMB = {step: 1.2, reach: 4.8, speed: 1.5, cost: 1.5}     // up to `step` is a quick pull; higher walls use up `cost` metres of walking for each metre
export const FALL = {free: 3, perMetre: 8}      // drops up to `free` do no harm
export const WIND = 3                           // strongest push, m/s²
export const BODY = {radius: .4, height: 1.6, chest: 1.1}
export const HEALTH = 100
export const PAUSE = 30                         // quiet steps between turns
export const MAP = {valley: 6.6, ground: 11.4, middle: 15, upper: 19, outer: 13.2}   // heights of the terraces
export const JET = {flights: 2, range: 16, speed: 6}   // flights each once the team has researched it, one a turn; metres along the path of one flight
export const WEAPONS = {
  rocket:  {cooldown: 1, speed: 28, wind: 1,   crater: 2.5, blast: 4,   damage: 46, knock: 5},
  grenade: {cooldown: 1, speed: 25, wind: .25, crater: 3,   blast: 4.5, damage: 68, knock: 5.5, fuse: 3, bounce: .5, grip: .8},
  mortar:  {cooldown: 1, speed: 31, wind: 1.1, crater: 2.8, blast: 4.5, damage: 60, knock: 5, steep: .87},       // never flatter than this, 50 degrees
  flak:    {cooldown: 2, speed: 29, wind: .8,  crater: 1,   blast: 5,   damage: 54, knock: 4, burst: 2.6},      // goes off this far above the ground
  pulse:   {cooldown: 1, speed: 28, wind: .5,  crater: .8,  blast: 5.5, damage: 24, knock: 7},
  digger:  {cooldown: 2, speed: 26, wind: .5,  crater: 2,   blast: 3,   damage: 45, knock: 3.5, bore: {metres: 8, speed: 6, radius: 1.3, every: .7}},
  breaker: {cooldown: 2, speed: 26, wind: .7,  crater: 2,   blast: 3,   damage: 40, knock: 3,  breach: 2.6},     // times as much harm to a base
  thermite:{cooldown: 2, speed: 28, wind: 1,   crater: .8,  blast: 3.6, damage: 26, knock: 1.5,  ablaze: 2},       // whoever it hits burns for this many turns
  seeker:  {cooldown: 3, speed: 26, wind: .3,  crater: 1.4, blast: 3,   damage: 43, knock: 3.5,  seek: {range: 7, turn: 1.6}},      // on the way down it turns to an enemy this near, so many radians a second
  // Big weapons stand on the map with a few rounds each.
  siege:   {cooldown: 2, speed: 32, wind: .6,  crater: 4.2, blast: 6.5, damage: 85, knock: 6.5, station: true, rounds: 2},
  salvo:   {cooldown: 2, speed: 28, wind: 1,   crater: 1.6, blast: 3,   damage: 25, knock: 2.5,  station: true, rounds: 2, fan: [-.1, -.05, 0, .05, .1]},
  rail:    {cooldown: 1, speed: 75, wind: 0,   crater: 1.2, blast: 2.5, damage: 68, knock: 7, station: true, rounds: 3, drop: .1, bore: {metres: 5, speed: 36, radius: .9, every: .6}},
}
// Loadouts: these weapons are always there, and SLOTS more can be picked. Levels run from 1 to TOP.
export const ALWAYS = ["rocket", "mortar"], SLOTS = 2, TOP = 3
// Every weapon has three tiers. What tier II and tier III change; III keeps what II brought.
export const TIERS = {
  rocket:   [{speed: 32, wind: .5},           {blast: 5, damage: 49}],
  grenade:  [{bounce: .3, grip: .55},         {blast: 5.5, crater: 3.8, damage: 78}],
  mortar:   [{wind: .3},                      {fan: [-.05, .05], damage: 40}],
  flak:     [{blast: 6.2},                    {fan: [-.09, 0, .09], damage: 26}],
  pulse:    [{knock: 9},                     {damage: 28, blast: 6.5}],
  digger:   [{bore: {metres: 13, speed: 8, radius: 1.3, every: .7}}, {blast: 4.4, damage: 48}],
  breaker:  [{breach: 3.4},                   {crater: 4, damage: 50}],
  thermite: [{ablaze: 3},                     {blast: 5.2}],
  seeker:   [{seek: {range: 11, turn: 1.9}},  {damage: 54, seek: {range: 11, turn: 3}}],
  siege:    [{wind: .1, speed: 34},           {blast: 7.8, crater: 5}],
  salvo:    [{fan: [-.15, -.1, -.05, 0, .05, .1, .15]}, {blast: 3.8, damage: 26}],
  rail:     [{bore: {metres: 10, speed: 36, radius: .9, every: .6}}, {damage: 80, knock: 9}],
}
// Signatures are intentionally outside the armory and its unlock economy.
// Cooldown counts future friendly turns blocked. Arms packages upgrade the signature.
export const CLASSES = [
  {role: "Assault", signature: "xm7"},
  {role: "Recon", signature: "mk22"},
  {role: "Heavy", signature: "m4"},
  {role: "Engineer", signature: "switchblade"},
]
const SIGNATURES = {
  xm7: {label: "XM7", cooldown: 1, speed: 61, wind: .1, drop: .35, crater: .4, blast: 1.5, damage: 48, knock: 2},
  mk22: {label: "MK22", cooldown: 2, speed: 86, wind: .07, drop: .15, crater: .35, blast: 1.1, damage: 80, knock: 3},
  m4: {label: "M4", cooldown: 3, speed: 33, wind: .45, crater: 4, blast: 5, damage: 75, knock: 6},
  switchblade: {label: "Switchblade 300", cooldown: 3, speed: 14, wind: .1, drop: 0, fuse: 12, crater: 2, blast: 4, damage: 47, knock: 4},
}
const TABLE = Object.fromEntries(Object.entries(WEAPONS).map(([n, w]) => [n, [w, {...w, ...TIERS[n][0]}, {...w, ...TIERS[n][0], ...TIERS[n][1]}]]))
for (const [key, w] of Object.entries(SIGNATURES)) {
  const improvement = {xm7: {speed: 7}, mk22: {damage: 5}, m4: {crater: .4}, switchblade: {blast: .4}}[key]
  TABLE[key] = [0, 1, 2].map(level => {
    const upgraded = {...w}
    for (const [field, value] of Object.entries(improvement)) upgraded[field] += value*level
    return upgraded
  })
}
export const spec = (name, tier = 1) => TABLE[name][tier-1]
// The ground lies in three layers. `under` is how deep each reaches below the first surface; `give` is the share of a crater's radius that it lets through.
export const LAYERS = [{name: "topsoil", under: 2.05, give: 1}, {name: "concrete", under: 2.95, give: .8}, {name: "bedrock", under: Infinity, give: .62}]
export const BASE = {health: 300, x: 1.6, z: 2, height: 2.6, near: 3}   // half widths, and how close an operator must be to research
// Research: a step takes `turns` turns of the team, while one operator stays at the base. Walls: health added and the share of damage that still gets through. Arms: damage added a step.
// Whoever finishes the nuke wins.
export const TECH = {walls: {steps: 2, turns: 2, health: 150, through: [1, .8, .6]}, arms: {steps: 2, turns: 2, damage: .12}, jet: {steps: 1, turns: 2}, nuke: {steps: 4, turns: 2}}
// Slow play pays. After at most `metres` of walking and no flight a shot goes exactly along the aim line. Otherwise it strays by up
// to `stray` radians, half as much after a dug-in turn. Ending a turn without a shot digs the operator in: blasts do less until their next turn.
export const CALM = {metres: 2, stray: .008, cover: .3}
export const POINTS = {kill: 25, win: 50}             // on top of one point for each health taken from the other team
export const PRICES = {unlock: {flak: 200, thermite: 250, pulse: 300, breaker: 350, digger: 400, seeker: 450}, upgrade: [250, 500]}
export const FIRE = {turns: 3, damage: 8, reach: 1.5, spread: 4}   // how long wood burns, and what it does each turn
export const REACH = 2.5                         // how near a big weapon must be to take it or lift it
export const LOOSE = 3000                       // ground cut off in pieces of fewer samples than this falls apart
export const LEVELS = {easy: 3, normal: 1.6, hard: .7}   // how far off the computer aims
