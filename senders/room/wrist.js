// MediaPipe coordinates before display mirroring. Center of view approximates attention.
function wristPose(points) {
  if (!Array.isArray(points) || points.length !== 21 ||
      !points.every(p => p && Number.isFinite(p.x) && Number.isFinite(p.y))) return false
  const distance = (a,b) => Math.hypot(points[a].x-points[b].x,points[a].y-points[b].y)
  const palm = distance(0,9)
  if (palm < .035 || Math.abs(points[9].x-points[0].x) < palm*.64) return false
  // Four fingers folded back towards the palm. Thumb may rest over or beside them.
  return [5,9,13,17].every(base =>
    distance(0,base+3) < distance(0,base+1) + palm*.05 &&
    distance(base,base+3) < palm*.78)
}

const wristTarget = (() => {
  const dwell = 420, gap = 240
  let anchor = null, since = 0, last = 0, active = false
  return (hands, nowMs, enabled) => {
    if (!enabled || nowMs < last || nowMs-last > gap) {
      anchor = null
      active = false
    }
    if (!enabled) return null
    let best = -1, score = Infinity
    for (let i=0; i<hands.length; i++) {
      if (!wristPose(hands[i])) continue
      const p = hands[i][0]
      const center = Math.hypot((p.x-.5)/.24,(p.y-.5)/.29)
      const motion = anchor ? Math.hypot(p.x-anchor.x,p.y-anchor.y) : 0
      if (center > (active ? 1.6 : 1) || motion > (active ? .20 : .11)) continue
      const rank = anchor ? motion : center
      if (rank < score) { best = i; score = rank }
    }
    if (best < 0) {
      if (!active) anchor = null
      return null
    }
    if (!anchor) since = nowMs
    anchor = {x:hands[best][0].x,y:hands[best][0].y}
    last = nowMs
    active = nowMs-since >= dwell
    return active ? best : null
  }
})()

if (typeof module !== 'undefined' && module.exports) module.exports = {wristPose,wristTarget}
