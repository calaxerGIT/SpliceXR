// All coordinates are filtered CSS pixels. Never sample the opening fingers.
export function controls(view) {
  let drag, lastSeen, armed = false
  const cancel = () => {
    drag = null
    armed = false
    view.preview(null)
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
    if (drag.hit === 'actor') {
      const aim = distance < 18 ? null : {
        yaw: view.heading() + dx * .009,
        pitch: Math.max(.08, Math.min(1.48, .62 + dy * .006)),
        power: Math.min(1, distance / Math.min(145,innerHeight*.25))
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
    if (moved || (id === 'hand' && t-start < 40)) return
    if (typeof hit === 'function') return hit()
    if (hit === 'actor') {
      const last = samples.at(-1)
      if (!last?.aim) return
      const shot = id === 'hand' ? samples.findLast(s => t-s.t >= 65) || last : last
      if (shot.aim) view.fire(shot.aim)
    } else if (hit) view.walk(hit)
  }
  function tick(t) {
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
  return {cancelHand, begin, move, end, hand, tick, cancel, frozen:()=>drag?.hit === 'actor'}
}
