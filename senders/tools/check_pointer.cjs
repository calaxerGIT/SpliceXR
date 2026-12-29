// From senders run node tools/check_pointer.cjs. Exercise the actual page functions.
const assert=require('node:assert/strict')
const html=require('node:fs').readFileSync('room/index.html','utf8')
const section=(a,b)=>html.slice(html.indexOf(a),html.indexOf(b,html.indexOf(a)))
const code=section('const HAND=', 'function readHands')+section('function press(h,now)','const BONES')
const events=[]
const {press,carry,release,euro,openAim,mode}=Function('assert','events',`
const cur=0,S=[1,2,3].map(()=>({e:{classList:{remove(){}}}}))
const cornerAt=()=>null,xNear=()=>null,holdX=()=>{},showX=()=>{},shut=()=>{},hint=()=>{}
let session=null,handed=1,busy=false,solo=true,yaw=0,pitch=0,sx=0,sy=0
const document={elementsFromPoint:()=>[]},$=()=>({}),handMouse=()=>true,inside=()=>true
const aimed=(h,p=h)=>p,where=p=>({x:p.x,y:p.y}),tell=(kind,p)=>events.push([kind,p.x])
const dropMouse=h=>{if(h.mouse.kind==='drag')tell('up',h.mouse.at);h.mouse=null}
const wake=()=>{},chirp=()=>{},filling=()=>{} // pinch sounds have their own check
${code}
return {press,carry,release,euro,openAim,mode:n=>handed=n}
`)(assert,events)
for(const n of [1,2]){
 mode(n)
 function gesture(distance,ms){
  events.length=0
  const h={x:150,y:80,history:[{x:0,y:80,t:1},{x:90,y:80,t:500},{x:110,y:80,t:700}]}
  press(h,800)
  h.x+=distance
  carry(h,800+ms)
  release(h,800+ms)
  if(events.length)assert.equal(events[0][1],110) // 90 px was still on the way there, so it does not count
  return events.map(e=>e[0])
 }
 assert.deepEqual(gesture(150,250),['click'])
 assert.deepEqual(gesture(n===1?60:22,300),['click'])
 assert.deepEqual(gesture(n===1?61:23,300),['down','move','up'])
 assert.deepEqual(gesture(0,1000),['right'])
 assert.deepEqual(gesture(0,900),[]) // let go while the ring was filling
 assert.deepEqual(gesture(0,30),[]) // one bad picture
}
let prev,old=0,time=0
const rows=[]
for(let i=0;i<160;i++){
 time+=i%2?46:54
 const goal=i<100?0:(i-100)*25
 const raw=goal+3*Math.sin(i*2.1)
 old+=.55*(raw-old)
 prev=euro(prev,raw,time)
 rows.push([Math.abs(old-goal),Math.abs(prev.pos-goal)])
}
for(const [label,samples] of [['still',rows.slice(10,100)],['moving',rows.slice(110)]]){
 const mean=[0,1].map(k=>samples.reduce((s,row)=>s+row[k],0)/samples.length)
 console.log(label,'mean absolute error in px, old/new',mean)
 assert(mean[1]<mean[0])
}
assert.equal(euro(prev,42,time+500).pos,42)
// A pinch straight after a fast sweep lands where the hand arrived. Steady samples are still averaged.
const sweep={history:[0,60,120,180,198].map((x,i)=>({x,y:0,t:i*50}))}
assert.equal(openAim(sweep,250).x,198)
const still={history:[102,98,102,98].map((x,i)=>({x,y:0,t:i*50}))}
assert(Math.abs(openAim(still,200).x-100)<1.5)
