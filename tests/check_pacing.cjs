// Runs the page's real picture timing on a simulated clock, 60 Hz display and network. No browser needed.
// With a file from bench_pacing.py --trace, it replays the arrival times measured there in every mode.
const assert=require('node:assert/strict'),fs=require('node:fs')
const html=fs.readFileSync(__dirname+'/../senders/room/index.html','utf8')
const a=html.indexOf('const HOLD='),b=html.indexOf('function anew(',a);assert(a>0&&b>a)
const HZ=1000/60
function world(mode){
 const w={now:0,open:0,most:0,shown:[],raf:[],taps:0}
 Object.assign(w,Function('w','mode',`
  const performance={now:()=>w.now},requestAnimationFrame=f=>w.raf.push(f),pts=new Map(),seen=[],s={live:null,held:[],num:0},S=[s],cur=0
  let motion=mode,shade=false
  const frame=(s,pic)=>{s.live?.close();s.live=pic;w.show(pic)}
  ${html.slice(a,b)}
  return {s,pts,HOLD,pacer,present,drop,hide:v=>shade=v}`)(w,mode))
 w.show=pic=>{w.shown.push({num:pic.num,at:pic.at,got:pic.got,t:w.inside?w.now:Math.ceil(w.now/HZ-1e-9)*HZ})}
 w.pic=(num,at)=>{w.open++;const p={num,at,got:w.now,width:4,height:3,close(){assert(!p.over,'closed twice');p.over=true;w.open--}};return p}
 // events: [ready, taken, num]. steer: when the owner's finger is down.
 w.play=(events,steer=()=>false)=>{
  const list=[...events].sort((x,y)=>x[0]-y[0]),end=list.at(-1)[0]+200;let i=0
  for(let v=Math.floor(list[0][0]/HZ);v*HZ<end;v++){
   for(;i<list.length&&list[i][0]<=v*HZ;i++){
    w.now=list[i][0];steer(w.now)?w.pts.set(1,1):w.pts.clear()
    if(list[i][2]<=w.s.num)continue // taken() has closed it already
    w.present(w.s,w.pic(list[i][2],list[i][1]));w.most=Math.max(w.most,w.s.held.length)}
   w.now=v*HZ;steer(w.now)?w.pts.set(1,1):w.pts.clear()
   w.inside=true;for(const f of w.raf.splice(0))f(w.now);w.inside=false}
  return w.shown}
 return w}
function dice(seed){return()=>{seed=seed*1664525+1013904223>>>0;return seed/2**32}}
function journey(seed,n=600,first=5e6){ // a picture every 35 to 40 ms, about 100 ms on the way, and other clocks at both ends
 const r=dice(seed),out=[],noise=()=>Math.abs(r()+r()+r()-1.5)*16;let t=0
 for(let i=1;i<=n;i++){t+=35+r()*5;out.push([t+100+noise()+noise()+(r()<.04?32:0),t+first,i])}
 return out}
function judge(shown){
 const one=(v,q)=>[...v].sort((x,y)=>x-y)[Math.floor((v.length-1)*q)],gap=[],off=[]
 for(let i=1;i<shown.length;i++){gap.push(shown[i].t-shown[i-1].t);off.push(Math.abs(gap.at(-1)-(shown[i].at-shown[i-1].at)))}
 const mid=one(gap,.5),wait=shown.map(s=>s.t-s.got),mean=v=>v.reduce((x,y)=>x+y,0)/v.length
 return{fps:1000*gap.length/(shown.at(-1).t-shown[0].t),gap50:mid,gap95:one(gap,.95),long:100*gap.filter(g=>g>1.5*mid+2).length/gap.length,
  uneven:mean(off),uneven95:one(off,.95),wait:mean(wait),waitMax:Math.max(...wait)}}
const say=o=>Object.entries(o).map(([k,v])=>k+' '+v.toFixed(1)).join('  ')
if(process.argv[2]){
 const runs=fs.readFileSync(process.argv[2],'utf8').trim().split('\n').map(JSON.parse)
 for(const mbit of new Set(runs.map(r=>r.mbit)))for(const mode of['Latency','Balanced','Smooth']){
  const got=runs.filter(r=>r.mbit===mbit).map(r=>judge(world(mode).play(r.ready.filter(x=>x[2]&&x[1]>r.start).map(x=>[x[1]-r.start,x[2]-r.start+1e6,x[0]]))))
  const mean=Object.fromEntries(Object.keys(got[0]).map(k=>[k,got.reduce((n,g)=>n+g[k],0)/got.length]))
  console.log(mbit+' Mbit/s',mode.padEnd(8),got.length+' runs ',say(mean))}
}else{
 const all={}
 for(const mode of['Latency','Balanced','Smooth']){
  const each=[1,2,3,4,5].map(seed=>{
   const w=world(mode),shown=w.play(journey(seed))
   for(let i=1;i<shown.length;i++)assert(shown[i].num>shown[i-1].num,'went back in time')
   assert.equal(w.open,1,'only the picture on the screen may stay open')
   assert.equal(w.s.held.length,0);assert(w.most<=4,'a queue of '+w.most)
   const j=judge(shown);assert(j.waitMax<=w.HOLD[mode]+HZ*1.5,mode+' waited '+j.waitMax);return j})
  const mean=all[mode]=Object.fromEntries(Object.keys(each[0]).map(k=>[k,each.reduce((n,g)=>n+g[k],0)/each.length]))
  console.log(mode.padEnd(8),say(mean))}
 assert(all.Balanced.uneven<.85*all.Latency.uneven&&all.Smooth.uneven<=all.Balanced.uneven+.3)
 assert(all.Balanced.wait-all.Latency.wait<25)
 // While the owner steers, nothing waits: shown at the very next refresh. Afterwards the wait comes back gradually.
 const w=world('Smooth'),steer=t=>t>8000&&t<12000,shown=w.play(journey(9),steer)
 for(const s of shown)if(steer(s.got))assert(s.t-s.got<=HZ+.01,'waited while steering')
 const after=shown.filter(s=>s.got>=12000).slice(0,3);assert(after.every(s=>s.t-s.got<2*HZ))
 // What was waiting when the finger came down appears at once.
 assert(shown.filter(s=>s.got<8000).every(s=>s.t<=8000+HZ))
 // A single change after a rest is not held, and neither is the first picture after the PC restarted with another clock.
 const lone=world('Smooth').play([[100,1000,1],[1000,1900,2],[2000,2890,3],[2500,50,4]]);assert.equal(lone.length,4)
 assert(lone.every(s=>s.t-s.got<=HZ+.01))
 // One very late picture does not make the following ones late.
 const list=journey(3);list[100][0]+=700
 const w2=world('Balanced'),seen=w2.play(list);assert(seen.every(s=>s.t-s.got<=40+1.5*HZ)&&w2.open===1)
 // Hiding everything closes what is waiting.
 const w3=world('Smooth');w3.play(journey(4,50));w3.present(w3.s,w3.pic(51,journey(4,51)[50][1]));w3.now+=1;w3.hide(true);w3.now+=99;w3.raf.splice(0).forEach(f=>f(w3.now))
 assert.equal(w3.s.held.length,0);assert.equal(w3.open,1)
 console.log('Even motion, steering, restarts, late pictures and closing passed (simulated)')}
