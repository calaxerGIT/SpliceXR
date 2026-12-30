// Trees and bushes. Shots pass through their leaves, explosions set them alight, and fire spreads and hurts.
import {groundBelow} from "./terrain.js"
import {random} from "./math.js"
import {FIRE} from "./settings.js"

/** Six trees and up to 26 bushes, clear of paths, blocks, outcrops, the road and each other. */
export function plant(t, seed, keep) {
  const p = t.plan, r = {rng: seed | 0}, wood = [], flat = (a, b) => Math.sqrt((a[0]-b[0])**2 + (a[1]-b[1])**2)
  const taken = [...p.blocks, ...p.posts, ...p.bases, ...p.bases.map(b => ({x: b.x, z: b.z+2})), ...p.bases.map(b => ({x: b.x, z: b.z-2})), ...keep, ...p.outcrops.flatMap(a => [{x: a.x, z: a.z-3.5}, {x: a.x, z: a.z+3.5}])].map(o => [o.x, o.z])
  let trees = 0
  for (let n = 0; n < 4000 && wood.length < 32; n++) {
    const x = (random(r)*2-1)*38, z = (random(r)*2-1)*23, tree = trees < 6 && n < 2600, room = tree ? 1.7 : .8, y = groundBelow(t, x, z, 31, 31)
    if (y === null || y < p.road.y+1.2 && Math.abs(Math.abs(x)-p.road.u) < 3.6 && Math.abs(z) < 8.5) continue
    if (taken.some(o => flat(o, [x, z]) < room+(tree ? 1.4 : .4))) continue
    if (tree && wood.filter(w => w.x*x > 0).length > 2) continue           // three on each side
    if ([[1, 0], [-1, 0], [0, 1], [0, -1]].some(([a, b]) => { const g = groundBelow(t, x+a*room/2, z+b*room/2, 31, 31); return g === null || Math.abs(g-y) > .45 })) continue
    if (p.paths.some(way => way.slice(1).some((b, k) => {
      const a = way[k], ex = b[0]-a[0], ez = b[2]-a[2], s = Math.max(0, Math.min(1, ((x-a[0])*ex + (z-a[2])*ez)/(ex*ex + ez*ez || 1)))
      return flat([a[0]+ex*s, a[2]+ez*s], [x, z]) < room+.4
    }))) continue
    taken.push([x, z])
    trees += tree
    wood.push({id: "w" + (wood.length+1), kind: tree ? "tree" : "bush", x, y, z, size: tree ? .72+random(r)*.34 : .8+random(r)*.6, turn: random(r)*6.28, state: "whole", left: 0})
  }
  return wood
}

const far = (w, x, y, z) => Math.sqrt((w.x-x)**2 + (w.y+(w.kind === "tree" ? 1 : .3)-y)**2 + (w.z-z)**2)

/** After an explosion: what is close to it burns, and what lost its ground is gone. Returns the pieces that changed. */
export function scorch(game, x, y, z, radius) {
  const changed = []
  for (const w of game.wood) {
    if (w.state === "gone") continue
    const g = groundBelow(game.terrain, w.x, w.z, w.y+.3, .6)     // it can lean on ground up to 30 cm lower
    if (g === null) w.state = "gone"
    else if (w.state === "whole" && far(w, x, y, z) < radius) Object.assign(w, {state: "burning", left: FIRE.turns})
    else continue
    changed.push(w)
  }
  return changed
}

/** Once a turn: fire hurts whoever stands in it, spreads, and burns down. */
export function burn(game, hurt) {
  const alight = game.wood.filter(w => w.state === "burning"), changed = []
  for (const u of game.units) {
    const n = u.alive ? alight.filter(w => Math.sqrt((w.x-u.x)**2 + (w.z-u.z)**2) < FIRE.reach*(w.kind === "tree" ? 1.3 : 1) && Math.abs(w.y-u.y) < 2).length : 0
    if (n) hurt(u, FIRE.damage*Math.min(2, n))
  }
  for (const w of alight) {
    for (const o of game.wood) if (o.state === "whole" && far(o, w.x, w.y+.5, w.z) < FIRE.spread) { Object.assign(o, {state: "burning", left: FIRE.turns}); changed.push(o) }
    if (--w.left <= 0) { w.state = "burnt"; changed.push(w) }
  }
  return changed
}
