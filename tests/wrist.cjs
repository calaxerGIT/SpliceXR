const assert = require('node:assert/strict')
const html = require('node:fs').readFileSync(__dirname+'/../senders/room/index.html','utf8')
const code = html.slice(html.indexOf('function wristPose'),html.indexOf('// Halo uses the room'))
const {wristPose,wristTarget} = Function(code+';return {wristPose,wristTarget}')()
function fist(x=.5, side=1) {
  const points = Array.from({length:21},()=>({x,y:.5}))
  for (const base of [5,9,13,17]) {
    const y=.5+(base-9)*.009
    ;[.12,.16,.135,.1].forEach((d,i)=>points[base+i]={x:x+side*d,y})
  }
  return points
}
const left=fist(.44), right=fist(.56,-1), pinch=fist()
pinch[12].x=.76
assert(wristPose(left) && wristPose(right))
assert(!wristPose(pinch))
assert(!wristPose(left.map(({x,y})=>({x:y,y:x}))))
assert(!wristPose([]))
const step=(t,...hands)=>wristTarget(hands,t,true)
for (const t of [0,150,300]) assert.equal(step(t,left,right),null)
assert.equal(step(450,right,left),1)
assert.equal(step(500,fist(.28)),0)
assert.equal(step(550,fist(.18)),0)
assert.equal(step(600),null)
assert.equal(step(900,right),null)
assert.equal(step(1050,right),null)
assert.equal(step(1200,right),null)
assert.equal(step(1350,right),0)
assert.equal(wristTarget([right],1400,false),null)
assert.equal(step(1450,right),null)
for(const t of [1600,1800,2000,2200]) assert.equal(step(t,fist(.1)),null)
console.log('Wrist pose and dwell checks passed')
