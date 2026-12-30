// Math.sin, cos and atan2 may differ in the last digit between browsers. These use only + - * / and
// Math.sqrt, which may not, so the same seed and commands give the same game on every device.
const PI = Math.PI

export function sin(a) {
  a -= 2*PI*Math.round(a/(2*PI))
  if (a > PI/2) a = PI-a
  else if (a < -PI/2) a = -PI-a
  let term = a, sum = a
  for (let n = 1; n < 10; n++) sum += term *= -a*a/((2*n)*(2*n+1))
  return sum
}
export const cos = a => sin(a + PI/2)

function atan(t) {                       // t from 0 to 1
  t /= 1+Math.sqrt(1+t*t)
  t /= 1+Math.sqrt(1+t*t)
  let term = t, sum = t
  for (let n = 3; n < 27; n += 2) { term *= -t*t; sum += term/n }
  return 4*sum
}
export function atan2(y, x) {
  const a = Math.abs(y), b = Math.abs(x)
  if (!a && !b) return 0
  let r = a > b ? PI/2-atan(b/a) : atan(a/b)
  if (x < 0) r = PI-r
  return y < 0 ? -r : r
}

export const clamp = (v, lo, hi) => v < lo ? lo : v > hi ? hi : v

export function random(game) {           // 0 to 1. The state is one whole number on the game
  game.rng = (game.rng + 0x6D2B79F5) | 0
  let t = Math.imul(game.rng ^ game.rng >>> 15, 1 | game.rng)
  t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t
  return ((t ^ t >>> 14) >>> 0) / 4294967296
}
