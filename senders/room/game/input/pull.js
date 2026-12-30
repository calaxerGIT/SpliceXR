// All coordinates are filtered CSS pixels. Never sample the opening fingers.
export function controls(view) {
  let drag, lastSeen, armed = false
  const cancel = () => {
    drag = null
    armed = false
    view.preview(null)
    view.steer?.(null)
  }
  function begin(id, x, y, t) {
    if (drag) return
    const hit = view.hit(x, y)
    drag = {id, x, y, t, hit, samples: [], moved:false}
  }
  function move(id, x, y, t) {
    if (drag?.id !== id) return
    const dx = x - drag.x, dy = y - drag.y
    const distance = Math.hypot(dx, dy)
    if (drag.hit === 'stick') view.steer(x, y)
    else if (drag.hit === 'actor') {
      // Hold at the chosen distance to lock power, then adjust pitch and yaw.
      if (distance < 18) {
        drag.power = null
        drag.anchor = null
      } else if (!drag.anchor || Math.abs(distance-drag.anchor.distance)>7) {
        drag.anchor = {distance,t}
      }
      const power = Math.min(1, distance / Math.min(145,innerHeight*.25))
      if (drag.anchor && t-drag.anchor.t >= 300) drag.power ??= power
      const off = view.away?.(x, y)            // over the cancel button: letting go there keeps the shot
      if (off) drag.power = drag.anchor = null
      const aim = off || distance < 18 ? null : {
        yaw: view.heading() + dx * .009,
        pitch: Math.max(-Math.PI/2, Math.min(Math.PI/2, -.42 + dy * .015)),
        power: drag.power ?? power
      }
      drag.samples.push({t, aim})
      if (drag.samples.length > 24) drag.samples.shift()
      view.preview(aim)
    } else if (id !== 'hand' && typeof drag.hit !== 'function' && (drag.moved || distance > 10)) {
      drag.moved = true
      view.look(dx * .006, dy * .005)
      drag.x = x
      drag.y = y
    }
  }
  function end(id, t) {
    if (drag?.id !== id) return
    const {samples, hit, moved, t:start} = drag
    cancel()
    if (hit === 'stick' || moved || (id === 'hand' && t-start < 40)) return
    if (typeof hit === 'function') return hit()
    if (hit === 'actor') {
      const last = samples.at(-1)
      if (!last?.aim) return
      const shot = id === 'hand' ? samples.findLast(s => t-s.t >= 65) || last : last
      if (shot.aim) view.fire(shot.aim)
    } else if (hit) view.walk(hit)
  }
  function tick(t) {
    // Touch delivers no move events during a stationary hold.
    if (drag?.anchor && !drag.power && t-drag.anchor.t>=300) {
      drag.power=drag.samples.at(-1)?.aim?.power
    }
    if (t-lastSeen > 250) {
      if (drag?.id === 'hand') cancel()
      armed = false
      view.cursor(null)
    }
  }
  function hand(h, t, thresholds) {
    tick(t)
    if (!h) return
    lastSeen = t
    view.cursor(h)
    if (h.gap > thresholds.open) {
      end('hand', t)
      armed = true
    } else if (h.gap < thresholds.close) {
      if (armed) begin('hand', h.x, h.y, t)
      armed = false
      move('hand', h.x, h.y, t)
    }
  }
  const cancelHand = () => { armed=false; if (drag?.id==='hand') cancel() }
  return {powerLocked:()=>!!drag?.power, cancelHand, begin, move, end, hand, tick, cancel, frozen:()=>drag?.hit === 'actor'}
}
