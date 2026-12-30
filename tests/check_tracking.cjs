// The tracking engine of the Halo page with made-up hands: node tests/check_tracking.cjs [--bench]
const assert=require('node:assert/strict'),{Tracker,Gaze,measure,DEFAULT}=require('../senders/room/tracking.js')
let seed=7;const rnd=()=>{seed=(seed*16807)%2147483647;return seed/2147483647},noise=()=>(rnd()+rnd()+rnd()-1.5)*.66
// A right hand, palm to the camera, as the camera sees it. gap in palms, fist, roll in radians. size: the palm on the picture.
function hand({x=.5,y=.5,gap=1,fist=false,roll=0,size=.12,side='Right',back=false,shake=0,score=.95}={}){
 const flip=(side==='Right')!==back?1:-1,p=Array(21)
 p[0]=[0,1];[[.32,-.02],[.12,-.12],[-.1,-.1],[-.3,.02]].forEach(([a,b],f)=>{const base=5+f*4
  p[base]=[a,b];const tip=fist?[a*.9,b+.36]:[a*1.25,b-.95],mid=fist?[a,b-.18]:[a*1.1,b-.4]
  p[base+1]=mid;p[base+2]=fist?[a,b+.1]:[(mid[0]+tip[0])/2,(mid[1]+tip[1])/2];p[base+3]=tip})
 const palm=Math.max(Math.hypot(.12,1.12)*.6,.63)
 p[1]=[.3,.8];p[2]=[.5,.5];p[3]=[.6,.2]
 if(!fist){p[8]=[.42,-.55];p[4]=[.42+gap*palm*.8,-.55+gap*palm*.6]}else p[4]=[.2,.15]
 const c=Math.cos(roll),s=Math.sin(roll)
 return{side,score,m:p.map(([a,b])=>{a*=flip;return{x:x+(a*c-b*s)*size*.75+noise()*shake,y:y+(a*s+b*c)*size+noise()*shake,z:0}})}}
class Run{
 constructor(o){this.t=new Tracker(o);this.now=0;this.all=[]}
 step(...hands){this.now+=33;const f=this.t.update(hands.map(h=>h.m),this.now,hands.map(h=>[{categoryName:h.side,score:h.score}]));this.all.push(...f.events);return this.last=f}
 for(n,...h){for(let i=0;i<n;i++)this.step(...h.map(x=>typeof x==='function'?x(i):x));return this.last}
 types(skip=['pinchmove','grabmove','twomove','rotate']){const a=this.all.map(e=>e.type).filter(t=>!skip.includes(t));this.all=[];return a}
}
const test=(name,f)=>{f();console.log('ok',name)}

test('a pinch begins and ends once, with a release',()=>{const r=new Run();r.for(5,hand());r.types()
 r.for(6,hand({gap:.1}));r.for(3,hand());assert.deepEqual(r.types(),['pinchstart','pinchend','release'])})
test('a quick tap still has both ends, in order',()=>{const r=new Run();r.for(5,hand());r.types()
 r.for(3,hand({gap:.1}));r.for(2,hand());const e=r.all.filter(e=>e.type==='pinchend')[0];assert.equal(e.cancelled,false);assert.deepEqual(r.types(),['pinchstart','pinchend','release'])})
test('one bad picture presses nothing',()=>{const r=new Run();r.for(5,hand());r.types();r.step(hand({gap:.1}));r.for(5,hand());assert.deepEqual(r.types(),[])})
test('a hand that arrives closed, or that the tracker doubts, presses nothing',()=>{
 let r=new Run();r.for(9,hand({gap:.1}));assert.deepEqual(r.types(),['found'])
 r=new Run();r.for(5,hand({score:.3}));r.for(9,hand({gap:.1,score:.3}));assert.deepEqual(r.types(),['found'])})
test('a fist is a grab and never a pinch',()=>{const r=new Run();r.for(5,hand());r.types();r.for(6,hand({fist:true}))
 assert.equal(r.last.hands[0].pose,'fist');assert.ok(r.last.hands[0].grab>.8);r.for(3,hand());assert.deepEqual(r.types(),['fiststart','fistend','release'])})
test('two hands that pinch together give one gesture and no click',()=>{for(const late of[0,1,2]){
 const r=new Run(),L=o=>hand({x:.3,side:'Left',...o}),R=o=>hand({x:.7,...o});r.for(6,L(),R());r.types()
 r.for(8,L({gap:.1}),i=>R({gap:i>=late?.1:1}));r.for(3,L(),R())
 assert.deepEqual(r.types().filter(t=>t!=='release'),['twostart','twoend'],'late '+late)}})
const clicks=r=>r.all.filter(e=>e.type==='pinchend'&&!e.cancelled).length
test('two quick taps that overlap are no click',()=>{for(const flip of[0,1]){const r=new Run(),L=o=>hand({x:.3,side:'Left',...o}),R=o=>hand({x:.7,...o});r.for(6,L(),R())
 for(let i=0;i<12;i++){const a=L({gap:i<3?.1:1}),b=R({gap:i>=2&&i<5?.1:1});r.step(...(flip?[b,a]:[a,b]))}assert.equal(clicks(r),0)
 for(let i=0;i<8;i++)r.step(L(),R({gap:i<4?.1:1}));assert.equal(clicks(r),1,'the next tap works')}})
test('a pinch held across a gap in the pictures is not a click',()=>{const r=new Run();r.for(5,hand());r.for(6,hand({gap:.1}));r.now+=5000;r.for(3,hand());assert.equal(clicks(r),0)})
test('a pinch that begins on one panel does nothing on the next',()=>{for(const n of[1,2,3,6]){const r=new Run();r.t.select('a');r.for(5,hand());r.for(n,hand({gap:.1}));r.all.push(...r.t.select('b',r.now))
 r.for(6,hand({gap:.1}));r.for(3,hand());assert.equal(r.all.filter(e=>e.panel==='b'&&/pinch/.test(e.type)).length,0);assert.equal(clicks(r),0);r.for(4,hand({gap:.1}));r.for(3,hand());assert.equal(clicks(r),1)}})
test('reset ends a two-hand gesture',()=>{const r=new Run(),h=[hand({x:.3,side:'Left'}),hand({x:.7})],p=[hand({x:.3,side:'Left',gap:.1}),hand({x:.7,gap:.1})];r.for(6,...h);r.for(6,...p)
 assert.deepEqual(r.t.reset().map(e=>e.type),['lost','lost','twoend'])})
test('a second pinch turns a held one into a cancelled one',()=>{
 const r=new Run(),L=o=>hand({x:.3,side:'Left',...o}),R=o=>hand({x:.7,...o});r.for(6,L(),R());r.types()
 r.for(8,L({gap:.1}),R());r.for(6,L({gap:.1}),R({gap:.1}));const end=r.all.find(e=>e.type==='pinchend');assert.equal(end.cancelled,true)
 assert.deepEqual(r.types(),['pinchstart','pinchend','twostart'])
 r.for(9,L({gap:.1}),R());assert.deepEqual(r.types(),['release','twoend'])}) // the hand still closed starts nothing new
test('scale and turn of two hands',()=>{const r=new Run(),L=o=>hand({x:.4,side:'Left',...o}),R=o=>hand({x:.6,...o});r.for(6,L(),R())
 r.for(5,L({gap:.1}),R({gap:.1}));r.for(25,i=>L({x:.4-.1*Math.min(1,i/8),gap:.1}),i=>R({x:.6+.1*Math.min(1,i/8),gap:.1}))
 const e=r.all.filter(e=>e.type==='twomove').at(-1);assert.ok(Math.abs(e.scale-2)<.35,'scale '+e.scale);assert.ok(Math.abs(e.angle)<.05)})
test('a clap presses nothing',()=>{const r=new Run();r.for(5,hand({x:.25,side:'Left'}),hand({x:.75}));r.types()
 r.for(7,i=>hand({x:.25+.035*i,side:'Left',gap:i>3?.1:1}),i=>hand({x:.75-.035*i,gap:i>3?.1:1}));r.for(4,hand({x:.25,side:'Left'}),hand({x:.75}))
 assert.deepEqual(r.types().filter(t=>/start|end/.test(t)),[])})
test('the owner stays the owner while the other hand comes and goes',()=>{const r=new Run(),R=o=>hand({x:.7,...o}),L=o=>hand({x:.3,side:'Left',...o})
 r.for(6,R());r.for(5,R({gap:.1}));const id=r.last.owner;assert.ok(id);r.for(5,L(),R({gap:.1}));assert.equal(r.last.owner,id)
 r.types();r.for(5,L({fist:true}),R({gap:.1}));const e=r.all.find(e=>e.type==='fiststart');assert.equal(e.owner,false);assert.equal(r.last.owner,id)})
test('a hand keeps its name when the list changes order, and when two pass each other',()=>{const r=new Run();r.for(6,hand({x:.3,side:'Left'}),hand({x:.7}))
 const was=Object.fromEntries(r.last.hands.map(h=>[h.id,h.side]));r.for(20,i=>i%2?hand({x:.3+.02*i,side:'Left'}):hand({x:.7-.02*i}),i=>i%2?hand({x:.7-.02*i}):hand({x:.3+.02*i,side:'Left'}))
 assert.deepEqual(Object.fromEntries(r.last.hands.map(h=>[h.id,h.side])),was)})
test('the same hand found twice is one hand',()=>{const r=new Run();r.for(5,hand(),hand({x:.505}));assert.equal(r.last.hands.length,1)})
test('a few missing pictures are forgiven, longer ones cancel',()=>{const r=new Run();r.for(5,hand());r.for(6,hand({gap:.1}));r.types();r.for(3)
 assert.ok(!r.last.hands[0].visible&&r.last.hands[0].confidence<.95);r.for(3,hand({gap:.1}));assert.deepEqual(r.types(),[])
 r.for(12);const e=r.all.find(e=>e.type==='pinchend');assert.equal(e.cancelled,true);assert.deepEqual(r.types(),['pinchend','lost'])})
test('changing the panel cancels what is held and starts nothing on the new one',()=>{const r=new Run();r.t.select('a');r.for(5,hand());r.for(6,hand({gap:.1}));
 assert.equal(r.all.find(e=>e.type==='pinchstart').panel,'a');r.types();const e=r.t.select('b',r.now);assert.deepEqual(e.map(e=>[e.type,e.panel,e.cancelled]),[['pinchend','a',true]])
 r.for(9,hand({gap:.1}));r.for(3,hand());assert.deepEqual(r.types(),[]);r.for(6,hand({gap:.1}));assert.equal(r.all.find(e=>e.type==='pinchstart').panel,'b')})
test('turning the wrist while holding',()=>{const r=new Run({mirrored:false});r.for(5,hand());r.for(6,hand({gap:.1}));assert.ok(!r.all.some(e=>e.type==='rotate'))
 r.for(30,i=>hand({gap:.1,roll:Math.min(.8,i*.06)}));const e=r.all.filter(e=>e.type==='rotate').at(-1);assert.ok(Math.abs(e.angle-.8)<.08,String(e.angle))})
test('turning past half a turn never jumps',()=>{const r=new Run({mirrored:false});let was
 for(let i=0;i<40;i++){const roll=r.step(hand({roll:2.6+i*.03})).hands[0].wrist.roll;if(i)assert.ok(Math.abs(roll-was)<.1);was=roll}})
test('palm or back, on both hands, mirrored or not',()=>{for(const mirrored of[true,false])for(const side of['Left','Right'])for(const back of[true,false]){
 const r=new Run({mirrored});r.for(5,hand({side,back}));const h=r.last.hands[0];assert.equal(h.side,side.toLowerCase());assert.equal(h.wrist.facing,back?'back':'palm',`${mirrored} ${side} ${back}`)}})
test('one hand only',()=>{const r=new Run({handed:1});r.for(6,hand({x:.5}),hand({x:.9,side:'Left'}));assert.equal(r.last.hands.length,1);assert.equal(r.last.hands[0].side,'right')})
test('nonsense is ignored',()=>{const t=new Tracker();for(const l of[null,[],[null],[[]],[Array(21).fill({x:NaN,y:0})]])assert.equal(t.update(l,Math.random()*1e3).hands.length,0)
 const r=new Run();r.for(3,hand());const n=r.t.hands[0].pointer.x;r.t.update([hand({x:.9}).m],1);assert.equal(r.t.hands[0].pointer.x,n)}) // an old picture
test('size does not matter',()=>{for(const size of[.05,.1,.25]){const r=new Run();r.for(5,hand({size}));r.for(5,hand({size,gap:.1}));assert.ok(r.all.some(e=>e.type==='pinchstart'),String(size))}})

const eyes=t=>({x:.02*(t.x-.5)+.004*(t.x-.5)**2+.003*(t.y-.5),y:.012*(t.y-.5)-.002*(t.x-.5)})
const dots=[.1,.5,.9].flatMap(y=>[.1,.5,.9].map(x=>({x,y}))),look=(t,n=12,s=.0006)=>Array.from({length:n},()=>{const e=eyes(t);return{x:e.x+noise()*s,y:e.y+noise()*s}})
test('gaze: learns, says how sure it is, and stops guessing',()=>{const g=new Gaze();assert.equal(g.update({x:0,y:0},1),null)
 assert.equal(g.calibrate().why,'too_few_dots');for(const d of dots)assert.ok(g.add(d,look(d)));const c=g.calibrate();assert.ok(c.ok&&c.error<.08,JSON.stringify(c))
 let at,now=0;for(let i=0;i<40;i++)at=g.update({...eyes({x:.3,y:.7}),confidence:1},now+=33);assert.ok(Math.hypot(at.x-.3,at.y-.7)<.08,JSON.stringify(at));assert.ok(at.confidence>.6)
 const later=g.update(null,now+200);assert.ok(later.confidence<at.confidence);assert.equal(g.update(null,now+500),null)
 let off;for(let i=0;i<9;i++)off=g.update({...eyes({x:1.4,y:.5}),confidence:1},now+=600);assert.ok(off.confidence<.2,JSON.stringify(off))})
test('gaze: eyes that say nothing are refused',()=>{const g=new Gaze();for(const d of dots)g.add(d,Array.from({length:12},()=>({x:noise()*.01,y:noise()*.01})));assert.equal(g.calibrate().ok,false);assert.equal(g.update({x:0,y:0},1),null)})

if(process.argv.includes('--bench')){
 const sd=a=>{const m=a.reduce((x,y)=>x+y)/a.length;return Math.sqrt(a.reduce((x,y)=>x+(y-m)**2,0)/a.length)}
 const r=new Run(),raw=[],out=[];for(let i=0;i<300;i++){const h=hand({shake:.004}),f=r.step(h);if(i>30){raw.push(measure(h.m,DEFAULT).aim.x);out.push(f.hands[0].pointer.x)}}
 const s=new Run();let behind=0,n=0;s.for(10,hand({x:.2}));for(let i=0;i<30;i++){const h=hand({x:.2+.02*i}),f=s.step(h);if(i>8){behind+=Math.abs(measure(h.m,DEFAULT).aim.x-f.hands[0].pointer.x)/(.02/33);n++}}
 const two=new Run(),t0=process.hrtime.bigint();for(let i=0;i<20000;i++)two.step(hand({x:.3,side:'Left'}),hand({x:.7}))
 console.log(JSON.stringify({resting_shake_raw_px:+(sd(raw)*1280).toFixed(2),resting_shake_out_px:+(sd(out)*1280).toFixed(2),lag_ms_at_0_6_widths_per_s:+(behind/n).toFixed(1),us_per_picture_two_hands:+(Number(process.hrtime.bigint()-t0)/2e7).toFixed(1)}))
}
