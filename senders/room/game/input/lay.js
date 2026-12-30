// Fire control by keys, buttons and wheel: an aim that stays where it is put, for fine work. It knows no game and no page: it keeps
// {yaw, pitch, power}, moves them smoothly while something is held, and reports every change.
// Rates in radians (or share of the charge) a second: when a key goes down, and after it has been held for a second.
const RATE={yaw:[.09,.9],pitch:[.07,.6],power:[.06,.45]}, STEP={yaw:Math.PI/360,pitch:Math.PI/360,power:.01}
const LIMIT={pitch:[-Math.PI/2,Math.PI/2],power:[.02,1]}
export function laying(changed) {
  let aim=null
  const held=new Map()                         // axis -> {way, time}
  function add(axis,by) {
    if (!aim) return
    const was=aim[axis], [low,high]=LIMIT[axis]||[-Infinity,Infinity]
    aim[axis]=Math.max(low,Math.min(high,was+by))
    if (aim[axis]!==was) changed(aim,axis)
  }
  return {
    get aim(){return aim},
    open(start) { aim={...start}; changed(aim,'') },
    close() { const was=aim; aim=null; held.clear(); if (was) changed(null,'') },
    /** One small step: half a degree, or 1% of the charge. */
    nudge:(axis,steps)=>add(axis,STEP[axis]*steps),
    press(axis,way) { if (held.get(axis)?.way!==way) held.set(axis,{way,time:0}) },
    release(axis,way) { if (way===undefined || held.get(axis)?.way===way) held.delete(axis) },
    rest() { held.clear() },
    tick(dt,fine=false) {
      for (const [axis,h] of held) {
        h.time+=dt
        const [slow,fast]=RATE[axis], k=Math.min(1,h.time*h.time)
        add(axis,h.way*dt*(slow+(fast-slow)*k)*(fine ? .2 : 1))
      }
    }
  }
}

// Keys that are held, and keys that do something once.
const HOLD={ArrowLeft:['yaw',1],ArrowRight:['yaw',-1],ArrowUp:['pitch',1],ArrowDown:['pitch',-1],Equal:['power',1],NumpadAdd:['power',1],Minus:['power',-1],NumpadSubtract:['power',-1]}
const WALK={KeyW:[0,-1],KeyS:[0,1],KeyA:[-1,0],KeyD:[1,0]}
/** target: where to listen. act: {ready(), hold(axis, way, down), walk({x, y} or null), fine(on), once: {KeyF: () => …}, sure(code)}.
    sure(code) says whether Enter, Space or Escape belong to the game now and not to the page. */
export function keyboard(target,act) {
  const walking=new Set()
  function walk() {
    let x=0, y=0
    for (const code of walking) { x+=WALK[code][0]; y+=WALK[code][1] }
    const far=Math.hypot(x,y)
    act.walk(far ? {x:x/far,y:y/far} : null)
  }
  function down(e) {
    if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing || !act.ready() || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target?.tagName)) return
    act.fine(e.shiftKey)
    const {code}=e
    if (['Enter','Space','Escape'].includes(code) && !act.sure(code,e.target)) return
    if (HOLD[code]) { if (!e.repeat) act.hold(...HOLD[code],true) }
    else if (WALK[code]) { walking.add(code); walk() }
    else if (act.once[code]) { if (!e.repeat) act.once[code]() }
    else return
    e.preventDefault()
    e.stopPropagation()
  }
  function up(e) {
    act.fine(e.shiftKey)
    if (HOLD[e.code]) act.hold(...HOLD[e.code],false)
    if (walking.delete(e.code)) walk()
  }
  function away() { act.fine(false); walking.clear(); act.walk(null); act.rest() }       // the window lost the keys: nothing stays pressed
  target.addEventListener('keydown',down,true)
  target.addEventListener('keyup',up,true)
  window.addEventListener('blur',away)
  return {dispose() {
    target.removeEventListener('keydown',down,true)
    target.removeEventListener('keyup',up,true)
    window.removeEventListener('blur',away)
  }}
}
