// Hand tracking for the Halo page, without any page: landmarks in, steady hands and events out.
// The page draws and decides what a gesture means. See docs/halo-contract.md, "Tracking".
// Works as a plain script (window.SpliceTracking) and in Node.
(root=>{
'use strict'
const DEFAULT={
 handed:2,        // 1: follow one hand only
 mirrored:true,   // the picture is shown like a mirror, as with a front camera
 aspect:4/3,      // width / height of the camera picture
 lost:250,        // ms a hand may be missing before it is let go
 enter:.32,leave:.5,   // thumb to index, in palms: closer than enter is a pinch, wider than leave ends it
 hold:40,         // ms a pinch or fist has to last before it counts. One bad picture is shorter
 together:90,     // ms. Two pinches that begin this close together are one gesture of two hands, not two clicks
 clap:.55,        // palms between two hands that rush together. No pinch begins there
 steady:.9,quick:18,   // how firmly a resting hand is held still, and how readily a fast one is followed
 turn:.12,        // radians of wrist turn before 'rotate' starts
 least:.45        // hands the tracker is less sure of than this start nothing
}
const clamp=(n,a=0,b=1)=>Math.max(a,Math.min(b,n)),near=a=>Math.atan2(Math.sin(a),Math.cos(a))

// The One Euro filter: calm while slow, quick while fast.
class Euro{
 constructor(min,beta){this.min=min;this.beta=beta;this.x=null;this.d=0}
 static mix(cut,dt){const r=2*Math.PI*cut*dt;return r/(r+1)}
 next(v,dt){
  if(this.x===null||!(dt>0))return this.x=this.x??v
  this.d+=Euro.mix(3,dt)*((v-this.x)/dt-this.d)
  return this.x+=Euro.mix(this.min+this.beta*Math.abs(this.d),dt)*(v-this.x)}
}
const good=m=>Array.isArray(m)&&m.length===21&&m.every(p=>p&&Number.isFinite(p.x)&&Number.isFinite(p.y))

// What one picture of a hand says, in units of the palm, so that it does not matter how far away the hand is.
function measure(points,o){
 const q=points.map(p=>({x:(o.mirrored?1-p.x:p.x)*o.aspect,y:p.y,z:(p.z||0)*o.aspect}))
 const d=(a,b)=>Math.hypot(q[a].x-q[b].x,q[a].y-q[b].y),d3=(a,b)=>Math.hypot(q[a].x-q[b].x,q[a].y-q[b].y,(q[a].z-q[b].z)*.5)
 const palm=Math.max(d3(0,9)*.6,d3(5,17),.01)
 // A finger is curled when its tip is no further from the wrist than its middle joint
 const curl=[5,9,13,17].map(b=>clamp((1.25-d(0,b+3)/Math.max(.01,d(0,b+1)))/.5))
 const a={x:q[5].x-q[0].x,y:q[5].y-q[0].y,z:q[5].z-q[0].z},b={x:q[17].x-q[0].x,y:q[17].y-q[0].y,z:q[17].z-q[0].z}
 const n={x:a.y*b.z-a.z*b.y,y:a.z*b.x-a.x*b.z,z:a.x*b.y-a.y*b.x},long=Math.max(1e-9,Math.hypot(n.x,n.y,n.z))
 return{q,palm,gap:d(4,8)/palm,curl,normal:{x:n.x/long,y:n.y/long,z:n.z/long},
  aim:{x:(q[4].x+q[8].x)/2/o.aspect,y:(q[4].y+q[8].y)/2},center:{x:q[9].x/o.aspect,y:q[9].y},
  roll:Math.atan2(q[9].x-q[0].x,q[0].y-q[9].y),                 // 0 points up, positive leans right on the screen
  pitch:Math.atan2(-(q[9].z-q[0].z),Math.max(.01,d(0,9)))}}     // positive leans towards the camera. The tracker's weakest guess

class Tracker{
 constructor(options={}){this.o={...DEFAULT,...options};this.hands=[];this.count=0;this.owner=null;this.pair=null;this.panel=null}
 // list: MediaPipe landmarks per hand, sides: [{categoryName,score}] per hand. now: ms, going up.
 update(list,now,sides=[]){
  const o=this.o,events=[],say=(type,h,more)=>events.push({type,hand:h.id,side:h.side,time:now,panel:this.panel,...more})
  if(this.time!==undefined&&now<=this.time)return this.frame(now,events) // the same picture again, or an old one
  this.time=now
  let seen=[]
  for(let i=0;i<(list||[]).length;i++)if(good(list[i])){
   const s=[].concat(sides[i]||[])[0]||{};seen.push({...measure(list[i],o),name:s.categoryName,score:clamp(s.score??.5)})}
  if(seen.length>1){ // the tracker sometimes finds the same hand twice
   seen.sort((a,b)=>b.score-a.score)
   seen=seen.filter((a,i)=>!seen.slice(0,i).some(b=>[0,5,9,13,17].reduce((n,k)=>n+Math.hypot(a.q[k].x-b.q[k].x,a.q[k].y-b.q[k].y),0)/5<b.palm*.4))}
  // Let go before pairing: after a gap nobody knows what the hand did meanwhile
  for(const h of this.hands.filter(h=>now-h.at>o.lost)){this.end(h,say,'lost');say('lost',h);this.hands.splice(this.hands.indexOf(h),1)}
  // The nearest pairs first, so that two hands that pass each other are not mixed up by their order in the list.
  const pairs=[],free=new Set(this.hands),fresh=new Set(seen)
  for(const h of this.hands)for(const m of seen){const far=Math.hypot((m.center.x-h.center.x-(h.vx||0))*o.aspect,m.center.y-h.center.y-(h.vy||0))/Math.max(m.palm,h.palm)
   if(far<3)pairs.push([far+(m.name&&h.side!=='unknown'&&m.name.toLowerCase()!==h.side&&m.score>.8?.8:0),h,m])}
  pairs.sort((a,b)=>a[0]-b[0])
  for(const[,h,m]of pairs)if(free.has(h)&&fresh.has(m)){free.delete(h);fresh.delete(m);this.follow(h,m,now)}
  if(o.handed===1&&this.hands.length)fresh.clear()
  for(const m of [...fresh].sort((a,b)=>Math.hypot(a.center.x-.5,a.center.y-.5)-Math.hypot(b.center.x-.5,b.center.y-.5)).slice(0,(o.handed===1?1:2)-this.hands.length)){
   const h={id:'h'+ ++this.count,side:'unknown',vote:0,pose:'open',fx:new Euro(o.steady,o.quick),fy:new Euro(o.steady,o.quick),fr:new Euro(.8,2),
    armed:false,began:now,center:m.center,palm:m.palm};this.hands.push(h);this.follow(h,m,now);say('found',h)}
  const here=this.hands.filter(h=>h.at===now),[a,b]=here
  const close=here.length===2&&Math.hypot((a.center.x-b.center.x)*o.aspect,a.center.y-b.center.y)<(a.palm+b.palm)*(1+o.clap)
  const rush=close&&this.apart!==undefined&&this.apart-Math.hypot(a.center.x-b.center.x,a.center.y-b.center.y)>.006
  this.apart=here.length===2?Math.hypot(a.center.x-b.center.x,a.center.y-b.center.y):undefined
  if(rush)this.clapped=now
  for(const h of here)this.intend(h,now)
  for(const h of here)this.gesture(h,now,say,now-(this.clapped??-1e9)<300)
  this.together(now,say)
  // While both hands are open the owner is whoever acted last, so that a resting second hand steals nothing.
  if(this.owner&&!this.hands.includes(this.owner))this.owner=null
  return this.frame(now,events)}
 follow(h,m,now){
  const dt=h.at===undefined?0:(now-h.at)/1000
  h.vx=h.at===undefined?0:(m.center.x-h.center.x)*.5;h.vy=h.at===undefined?0:(m.center.y-h.center.y)*.5
  Object.assign(h,{at:now,m,palm:m.palm,center:m.center,confidence:h.confidence===undefined?m.score:h.confidence*.7+m.score*.3})
  h.pointer={x:h.fx.next(m.aim.x,dt),y:h.fy.next(m.aim.y,dt)}
  h.turned=(h.turned??m.roll)+near(m.roll-(h.turned??m.roll)) // never jumps from half a turn to the other side
  h.roll=h.fr.next(h.turned,dt)
  if(m.name&&m.score>.6){h.vote=clamp(h.vote+(m.name==='Left'?-1:1),-6,6);if(Math.abs(h.vote)>1)h.side=h.vote<0?'left':'right'}
  h.pinch=clamp((.9-m.gap)/(.9-this.o.enter));h.grab=m.curl.reduce((a,b)=>a+b,0)/4}
 // What each hand seems to do, for all hands before any of them acts on it
 intend(h,now){
  const o=this.o,m=h.m,fist=m.curl.filter(c=>c>.62).length===4
  const loose=m.curl.filter(c=>c<.45).length>=3
  // In a fist the thumb lies near the index finger too, so a fist is never a pinch
  const want=h.want=h.pose==='pinch'?(m.gap>o.leave?'open':'pinch'):h.pose==='fist'?(loose?'open':'fist'):fist?'fist':m.gap<o.enter?'pinch':'open'
  if(want==='open'&&m.gap>o.leave&&!fist)h.armed=true // a hand that comes into view closed has not chosen anything
  if(want===h.pose){h.next=null}
  else if(h.next?.pose!==want)h.next={pose:want,since:now,x:h.pointer.x,y:h.pointer.y}}
 // Exactly one hand may press at a time. The other one's pinch only counts as part of a two-hand gesture.
 gesture(h,now,say,clapping){
  const o=this.o,want=h.want
  // The other hand may have begun to close within that time and only need another picture to be sure.
  const other=this.hands.find(k=>k!==h&&k.next?.pose==='pinch'&&k.armed&&now-k.at<=o.lost&&k.next.since-h.start?.time<=o.together),joining=!!other
  if(h.next&&(want==='open'||now-h.next.since>=o.hold)){
   const from=h.next;h.next=null
   if(want==='open'){if(h.pending&&joining)h.spent=other.next.spent=true // two hands tapped together, too quickly for a gesture: no click at all
    this.end(h,say,'open')}
   else if(h.armed&&!clapping&&h.confidence>=o.least){
    h.pose=want;h.start={time:from.since,x:from.x,y:from.y,roll:h.roll};h.turning=false
    h.spent=!!from.spent;h.owns=!h.spent&&(!this.owner||!this.owner.start||this.owner===h)
    if(h.owns)this.owner=h
    if(want==='fist')say('fiststart',h,{owner:h.owns,x:from.x,y:from.y})
    else if(h.owns)h.pending=true}            // told after `together`, when it is sure to be one hand's own
   else h.armed=false}
  if(h.pending&&now-h.start.time>=o.together&&!joining){h.pending=false;say('pinchstart',h,{x:h.start.x,y:h.start.y})}
  if(h.start&&!h.pending&&h.owns){
   const turn=near(h.roll-h.start.roll)
   if(!h.turning&&Math.abs(turn)>o.turn){h.turning=true}
   if(h.turning)say('rotate',h,{angle:turn})
   if(h.pose==='pinch')say('pinchmove',h,{x:h.pointer.x,y:h.pointer.y,dx:h.pointer.x-h.start.x,dy:h.pointer.y-h.start.y})
   else say('grabmove',h,{x:h.pointer.x,y:h.pointer.y,dx:h.pointer.x-h.start.x,dy:h.pointer.y-h.start.y})}}
 end(h,say,why){
  if(h.start){const cancelled=why!=='open'||!!h.spent,more={x:h.pointer.x,y:h.pointer.y,held:this.time-h.start.time,cancelled}
   if(h.pose==='fist')say('fistend',h,{...more,owner:h.owns})
   else if(h.owns&&!h.spent){if(h.pending)say('pinchstart',h,{x:h.start.x,y:h.start.y}) // a quick tap: both ends in one go
    say('pinchend',h,more)}
   if(why==='open')say('release',h,{from:h.pose,cancelled})}
  h.pose='open';h.start=null;h.pending=h.owns=h.spent=h.turning=false;if(why!=='open')h.armed=false}
 // Both hands pinched: one gesture. Whatever one of them had begun is cancelled first, so it can never click as well.
 together(now,say){
  const p=this.hands.filter(h=>h.pose==='pinch'&&h.start)
  const shape=()=>{const[a,b]=p,x=(b.pointer.x-a.pointer.x)*this.o.aspect,y=b.pointer.y-a.pointer.y;return{x:(a.pointer.x+b.pointer.x)/2,y:(a.pointer.y+b.pointer.y)/2,d:Math.max(.02,Math.hypot(x,y)),r:Math.atan2(y,x)}}
  if(p.length===2){
   if(!this.pair){
    for(const h of p){if(h.owns&&!h.pending&&!h.spent)say('pinchend',h,{x:h.pointer.x,y:h.pointer.y,held:now-h.start.time,cancelled:true});h.spent=true;h.pending=h.owns=false}
    this.pair={hands:p.map(h=>h.id),from:shape()};say('twostart',p[0],{hands:this.pair.hands,x:this.pair.from.x,y:this.pair.from.y})}
   else{const s=shape(),f=this.pair.from;say('twomove',p[0],{hands:this.pair.hands,x:s.x,y:s.y,dx:s.x-f.x,dy:s.y-f.y,scale:s.d/f.d,angle:near(s.r-f.r)})}}
  else if(this.pair){say('twoend',this.hands[0]||{id:this.pair.hands[0],side:'unknown'},{hands:this.pair.hands});this.pair=null}}
 // Input belongs to one panel. Changing it cancels what is held, so nothing begun on one panel ends on another.
 select(panel,now=this.time??0){
  const events=[]
  if(panel!==this.panel){const say=(type,h,more)=>events.push({type,hand:h.id,side:h.side,time:now,panel:this.panel,...more})
   // also a pinch that has only just begun to close: the hand has to open on the new panel first
   for(const h of this.hands){if(h.start)this.end(h,say,'panel');h.next=null;if(!(h.m.gap>this.o.leave))h.armed=false}
   if(this.pair){say('twoend',{id:this.pair.hands[0],side:'unknown'},{hands:this.pair.hands});this.pair=null}
   this.panel=panel}
  return events}
 reset(now=this.time??0){const events=[],say=(type,h,more)=>events.push({type,hand:h.id,side:h.side,time:now,panel:this.panel,...more})
  for(const h of this.hands){this.end(h,say,'reset');say('lost',h)}
  if(this.pair)say('twoend',{id:this.pair.hands[0],side:'unknown'},{hands:this.pair.hands})
  this.hands=[];this.owner=this.pair=null;this.time=this.apart=this.clapped=undefined;return events}
 frame(now,events){
  return{version:1,time:now,panel:this.panel,owner:this.owner?.id??null,events,hands:this.hands.map(h=>({
   id:h.id,side:h.side,confidence:+(h.confidence*clamp(1-(now-h.at)/this.o.lost)).toFixed(3),visible:h.at===now,owner:this.owner===h,
   pose:h.pose,pointer:{...h.pointer},pinch:+h.pinch.toFixed(3),grab:+h.grab.toFixed(3),size:h.palm,
   wrist:{x:h.m.q[0].x/this.o.aspect,y:h.m.q[0].y,roll:h.roll,pitch:h.m.pitch,
    // Which side of the hand the camera sees. It needs to know left from right first.
    facing:h.side==='unknown'?null:Math.abs(h.m.normal.z)<.35?'edge':(h.m.normal.z>0)===((h.side==='right')===this.o.mirrored)?'palm':'back'}}))}}
}

// Where somebody looks, from any two numbers that move with the eyes. Fits a curve to known dots and checks it on others.
class Gaze{
 constructor(options={}){this.o={least:6,ridge:1e-3,most:.16,stale:400,...options};this.reset()}
 reset(){this.dots=[];this.fit=null;this.error=null;this.fx=new Euro(.6,3);this.fy=new Euro(.6,3);this.time=undefined;this.last=null}
 static terms(e){return[1,e.x,e.y,e.x*e.y,e.x*e.x,e.y*e.y]}
 // samples: what the eyes measured while looking at target, both {x,y}. target: 0 to 1 on the screen.
 add(target,samples){
  const v=(samples||[]).filter(s=>s&&Number.isFinite(s.x)&&Number.isFinite(s.y));if(v.length<5)return false
  const mid=k=>{const a=v.map(s=>s[k]).sort((a,b)=>a-b);return a[a.length>>1]},c={x:mid('x'),y:mid('y')}
  this.dots.push({target:{x:target.x,y:target.y},eye:c});this.fit=null;return true}
 // Returns {ok, error}: the usual distance between the dot and the guess, on dots left out of the fit.
 calibrate(){
  this.fit=null;this.error=null
  if(this.dots.length<this.o.least)return{ok:false,error:null,why:'too_few_dots'}
  const miss=[]
  for(const d of this.dots){const f=this.solve(this.dots.filter(e=>e!==d));if(!f)return{ok:false,error:null,why:'no_fit'}
   const g=this.guess(f,d.eye);miss.push(Math.hypot(g.x-d.target.x,g.y-d.target.y))}
  miss.sort((a,b)=>a-b);this.error=miss[miss.length>>1]
  if(this.error>this.o.most)return{ok:false,error:this.error,why:'too_far_off'}
  this.fit=this.solve(this.dots);return{ok:true,error:this.error}}
 solve(dots){ // least squares, with a little pull towards zero so that few dots cannot give a wild curve
  const n=6,A=Array.from({length:n},()=>Array(n+2).fill(0)),mean=k=>dots.reduce((a,d)=>a+d.eye[k],0)/dots.length
  const c={x:mean('x'),y:mean('y')},w={x:Math.max(1e-6,...dots.map(d=>Math.abs(d.eye.x-c.x))),y:Math.max(1e-6,...dots.map(d=>Math.abs(d.eye.y-c.y)))}
  for(const d of dots){const t=Gaze.terms({x:(d.eye.x-c.x)/w.x,y:(d.eye.y-c.y)/w.y})
   for(let i=0;i<n;i++){for(let j=0;j<n;j++)A[i][j]+=t[i]*t[j];A[i][n]+=t[i]*d.target.x;A[i][n+1]+=t[i]*d.target.y}}
  for(let i=1;i<n;i++)A[i][i]+=this.o.ridge*dots.length*(i>2?20:1)
  for(let i=0;i<n;i++){let p=i;for(let r=i+1;r<n;r++)if(Math.abs(A[r][i])>Math.abs(A[p][i]))p=r
   if(Math.abs(A[p][i])<1e-12)return null;[A[i],A[p]]=[A[p],A[i]]
   for(let r=0;r<n;r++)if(r!==i){const f=A[r][i]/A[i][i];for(let k=i;k<n+2;k++)A[r][k]-=f*A[i][k]}}
  return{c,w,x:A.map((r,i)=>r[n]/r[i]),y:A.map((r,i)=>r[n+1]/r[i])}}
 guess(f,e){const t=Gaze.terms({x:(e.x-f.c.x)/f.w.x,y:(e.y-f.c.y)/f.w.y});return{x:t.reduce((a,v,i)=>a+v*f.x[i],0),y:t.reduce((a,v,i)=>a+v*f.y[i],0)}}
 // eye: {x,y,confidence} or null when no eyes are seen. Null until calibrated, or when it would be a guess.
 update(eye,now){
  if(!this.fit)return null
  if(eye&&Number.isFinite(eye.x)&&Number.isFinite(eye.y)){
   const g=this.guess(this.fit,eye),dt=this.time===undefined?0:(now-this.time)/1000
   if(dt<0)return this.last
   if(dt*1000>this.o.stale){this.fx=new Euro(.6,3);this.fy=new Euro(.6,3)}
   const off=Math.max(0,-g.x,g.x-1,-g.y,g.y-1) // looking past the screen
   this.time=now;this.last={x:clamp(this.fx.next(g.x,dt)),y:clamp(this.fy.next(g.y,dt)),error:this.error,time:now,
    confidence:clamp((eye.confidence??1)*(1-this.error/this.o.most*.5)*(1-off*4))}
   return this.last}
  if(!this.last||now-this.time>this.o.stale)return null
  return{...this.last,confidence:this.last.confidence*(1-(now-this.time)/this.o.stale)}}
}
const api={version:1,DEFAULT,Tracker,Gaze,Euro,measure}
if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.SpliceTracking=api
})(typeof globalThis!=='undefined'?globalThis:this)
