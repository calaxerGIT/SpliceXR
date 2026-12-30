// Every number that shapes play. Metres, seconds, radians.
export const DT = 1/60
export const GRAVITY = 9.8
export const TURN_TICKS = 45*60
export const WALK = {metres: 10, speed: 2.4, ledge: 3, climb: 1.2}
export const FALL = {free: 3, perMetre: 8}      // drops up to `free` do no harm
export const WIND = 3                           // strongest push, m/s²
export const BODY = {radius: .4, height: 1.6, chest: 1.1}
export const HEALTH = 100
export const PAUSE = 30                         // quiet steps between turns
export const MAP = {valley: 6.6, ground: 11.4, middle: 15, upper: 19, outer: 13.2}   // heights of the terraces
export const JET = {flights: 2, range: 16, speed: 6}   // flights for a whole game, one a turn; metres along the path of one flight
export const WEAPONS = {
  rocket:  {speed: 24, wind: 1,   crater: 2.5, blast: 4,   damage: 50, knock: 9},
  grenade: {speed: 20, wind: .25, crater: 3,   blast: 4.5, damage: 55, knock: 10, fuse: 3, bounce: .5, grip: .8},
  mortar:  {speed: 26, wind: 1.1, crater: 2.8, blast: 4.5, damage: 48, knock: 9, steep: .87},       // never flatter than this, 50 degrees
  flak:    {speed: 24, wind: .8,  crater: 1,   blast: 5,   damage: 42, knock: 7, burst: 2.6},      // goes off this far above the ground
  pulse:   {speed: 22, wind: .5,  crater: .8,  blast: 5.5, damage: 12, knock: 11},
  digger:  {speed: 20, wind: .5,  crater: 2,   blast: 3,   damage: 35, knock: 6, bore: {metres: 8, speed: 6, radius: 1.3, every: .7}},
  // Big weapons stand on the map with a few rounds each.
  siege:   {speed: 30, wind: .6,  crater: 4.2, blast: 6.5, damage: 75, knock: 12, station: true, rounds: 2},
  salvo:   {speed: 26, wind: 1,   crater: 1.6, blast: 3,   damage: 22, knock: 5,  station: true, rounds: 2, fan: [-.1, -.05, 0, .05, .1]},
  rail:    {speed: 70, wind: 0,   crater: 1.2, blast: 2.5, damage: 60, knock: 14, station: true, rounds: 3, drop: .1, bore: {metres: 5, speed: 36, radius: .9, every: .6}},
}
// Loadouts: these weapons are always there, and SLOTS more can be picked. Levels run from 1 to TOP.
export const ALWAYS = ["rocket", "mortar"], SLOTS = 2, TOP = 3
export const UPGRADE = {damage: .12, blast: .06}      // more for each level above the first
export const BASE = {health: 300, x: 1.6, z: 2, height: 2.6, near: 3}   // half widths, and how close an operator must be to research
// Research: a step takes `turns` turns of the team, while one operator stays at the base. Walls: health added and the share of damage that still gets through. Arms: damage added a step.
// Whoever finishes the nuke wins.
export const TECH = {walls: {steps: 2, turns: 2, health: 150, through: [1, .8, .6]}, arms: {steps: 2, turns: 2, damage: .12}, nuke: {steps: 4, turns: 2}}
export const POINTS = {kill: 25, win: 50}             // on top of one point for each health taken from the other team
export const PRICES = {unlock: {flak: 200, pulse: 300, digger: 400}, upgrade: [250, 500]}
export const FIRE = {turns: 3, damage: 8, reach: 1.5, spread: 4}   // how long wood burns, and what it does each turn
export const REACH = 2.5                         // how near a big weapon must be to take it or lift it
export const LOOSE = 3000                       // ground cut off in pieces of fewer samples than this falls apart
export const LEVELS = {easy: 3, normal: 1.6, hard: .7}   // how far off the computer aims
