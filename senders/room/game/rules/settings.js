// Every number that shapes play. Metres, seconds, radians.
export const DT = 1/60
export const GRAVITY = 9.8
export const TURN_TICKS = 45*60
export const WALK = {metres: 8, speed: 3, ledge: 3, climb: 1.2}
export const FALL = {free: 3, perMetre: 8}      // drops up to `free` do no harm
export const WIND = 3                           // strongest push, m/s²
export const BODY = {radius: .4, height: 1.6, chest: 1.1}
export const HEALTH = 100
export const PAUSE = 30                         // quiet steps between turns
export const ISLANDS = [{x: -15, y: 18, z: 0}, {x: 15, y: 18, z: 0}]
export const ISLAND = {radius: 11, depth: 9}
export const WEAPONS = {
  rocket:  {speed: 24, wind: 1,   crater: 2.5, blast: 4,   damage: 50, knock: 9},
  grenade: {speed: 20, wind: .25, crater: 3,   blast: 4.5, damage: 55, knock: 10, fuse: 3, bounce: .5, grip: .8},
  digger:  {speed: 20, wind: .5,  crater: 2,   blast: 3,   damage: 35, knock: 6, bore: {metres: 8, speed: 6, radius: 1.3, every: .7}},
}
export const LEVELS = {easy: 3, normal: 1.6, hard: .7}   // how far off the computer aims
// Only until the page has its own skin packs, see CONTRACT.md. No rule uses these words.
export const LABELS = {
  weapons: {rocket: "Strike Rocket", grenade: "Bounce Grenade", digger: "Breach Drone"},
  wind: "Wind",
  causes: {blast: "Hit", fall: "Hard landing", lost: "Signal lost"},
}
