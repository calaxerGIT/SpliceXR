// The sums behind the TV setup, with made-up cameras. Run: node tests/tv_setup.cjs   Simulated: not a real phone or TV.
const assert=require('node:assert/strict')
const T=require('../senders/room/tv-setup.js')
let seed=20;const rnd=()=>{seed=(seed+0x6D2B79F5)|0;let t=Math.imul(seed^seed>>>15,1|seed);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296}
const gauss=()=>Math.sqrt(-2*Math.log(rnd()+1e-12))*Math.cos(2*Math.PI*rnd()),between=(a,b)=>a+(b-a)*rnd(),pick=a=>a[Math.floor(rnd()*a.length)]
const rad=Math.PI/180,cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],unit=a=>{const n=Math.hypot(...a);return a.map(v=>v/n)},dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2]
const near=(a,b,e,why)=>assert(Math.abs(a-b)<=e,`${why}: ${a}, not ${b}`)
const some=a=>{const s=[...a].sort((x,y)=>x-y);return{n:s.length,median:s[s.length>>1],worst5:s[Math.min(s.length-1,Math.floor(s.length*.95))]}}
const say=(name,a)=>{const s=some(a);console.log(`${name}: median ${s.median.toFixed(2)}%, worst 5% above ${s.worst5.toFixed(2)}% (${s.n})`);return s}

// A phone's back camera: its width of view, a lens that is not quite central, bends lines a little, and focuses closer or further.
const lens=(upright=rnd()<.5)=>{const w=upright?1440:1920,h=upright?1920:1440;return{w,h,f:.5*1920/Math.tan(between(55,80)/2*rad),x:w/2+gauss()*1920*.004,y:h/2+gauss()*1920*.004,k:gauss()*.006}}
// from: where it stands in mm, from the TV's middle, y down, z towards the room is negative. It looks at the TV, not quite at its middle.
function camera(c,from,roll=gauss()*4,miss=60,breath=1+gauss()*.004){
 const z=unit([gauss()*miss-from[0],gauss()*miss-from[1],-from[2]]);let x=unit(cross([0,1,0],z)),y=cross(z,x);const s=Math.sin(roll*rad),k=Math.cos(roll*rad);[x,y]=[x.map((v,i)=>v*k+y[i]*s),y.map((v,i)=>v*k-x[i]*s)]
 return p=>{const d=p.map((v,i)=>v-from[i]),u=dot(d,x)/dot(d,z),v=dot(d,y)/dot(d,z),r=1+c.k*(u*u+v*v)*4;return[c.x+c.f*breath*u*r,c.y+c.f*breath*v*r]}}
const tvAt=(inch,p)=>[(p[0]-.5)*T.wide(inch),(p[1]-.5)*T.wide(inch)*T.HIGH,0]
const jitter=(p,s)=>[p[0]+gauss()*s,p[1]+gauss()*s],inside=(c,q)=>q.every(p=>p[0]>20&&p[1]>20&&p[0]<c.w-20&&p[1]<c.h-20)
const marks=(cam,inch,s=.4)=>T.MARKS.map(m=>jitter(cam(tvAt(inch,m)),s))
// How far away the camera must be for the TV to fill about this much of the picture
const back=(c,inch,fill)=>T.wide(inch)*c.f/(Math.min(c.w,c.h*16/9)*fill)

{ // 1. sizes that are typed or passed on
 for(const[t,v]of[['QN65Q80AAFXZA',65],['UN55NU7100',55],['UE50TU7020',50],['qn100qn80f',100],['55',55],['54.6"',54.6],['138 cm',54.3],['QE 55 S95C',55],['QN90Q80A',90]])assert.equal(T.readSize(t),v,t)
 for(const t of['','abc','QN','QN5','5','999','UN05X','QN130X',null,undefined,'55 bananas','1e2','-55'])assert.equal(T.readSize(t),null,String(t))
 assert.deepEqual(T.sizes([55,55,3,400,NaN,'QN65Q80A','x',null,{}]),[55,65]);assert.deepEqual(T.sizes('no'),[])
 near(T.inches(T.wide(55)),55,1e-9,'there and back');near(T.wide(55),1217.6,.2,'55 inch width')}

{ // flat geometry
 const q=[[100,80],[900,140],[860,640],[60,560]],h=T.homography(T.MARKS,q);T.MARKS.forEach((m,i)=>{const p=T.apply(h,m);near(p[0],q[i][0],1e-6,'x');near(p[1],q[i][1],1e-6,'y')})
 for(const bad of[null,[],[[0,0],[1,1],[2,2],[3,3]],[[0,0],[1,0],[1,1],[1,1]],[[0,0],[1,1],[1,0],[0,1]],[[0,0],[1,0],[NaN,1],[0,1]]])assert.equal(T.homography(bad,T.MARKS),null)}

{ // a round marker seen from the side: its middle of area is not its centre
 let before=0,after=0;for(let n=0;n<60;n++){const c=lens(),i=55,a=between(35,55)*rad*(rnd()<.5?-1:1),d=back(c,i,.9),cam=camera({...c,k:0,x:c.w/2,y:c.h/2},[Math.sin(a)*d,between(-300,300),-Math.cos(a)*d],0,0,1)
  const seen=T.MARKS.map(m=>{const o=tvAt(i,m),r=T.DOT/2*T.wide(i);let A=0,x=0,y=0;const e=Array.from({length:200},(_,k)=>cam([o[0]+r*Math.cos(k*Math.PI/100),o[1]+r*Math.sin(k*Math.PI/100),0]));e.forEach((p,k)=>{const q=e[(k+1)%200],z=p[0]*q[1]-q[0]*p[1];A+=z;x+=z*(p[0]+q[0])/3;y+=z*(p[1]+q[1])/3});return[x/A,y/A]})
  const real=T.MARKS.map(m=>cam(tvAt(i,m))),out=T.centres(seen),far=(a,b)=>Math.max(...a.map((p,i)=>Math.hypot(p[0]-b[i][0],p[1]-b[i][1])));before=Math.max(before,far(seen,real));after=Math.max(after,far(out,real))}
 assert(before>1&&after<.1,`${before} ${after}`);console.log(`Marker centres seen from the side: off by up to ${before.toFixed(1)} px, ${after.toFixed(3)} px after the correction`)}

{ // 2. the bank card, held a little off the glass, a little crooked, with handles placed about a pixel off
 const error=[];let no=0,cover=0,warn=0
 for(let n=0;n<600;n++){const inch=pick([43,50,55,65,75]),c=lens(),fill=between(.6,.9),d=back(c,inch,fill),a=between(-30,30)*rad,cam=camera(c,[Math.sin(a)*d,between(-.2,.2)*d,-Math.cos(a)*d])
  const turn=between(0,Math.PI*2),at=[between(-.25,.25)*T.wide(inch),between(-.2,.2)*T.wide(inch)*T.HIGH],lift=between(1,6),bend=[gauss()*.03,gauss()*.03]
  const card=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([u,v])=>{const x=u*T.CARD[0]/2,y=v*T.CARD[1]/2,p=[at[0]+x*Math.cos(turn)-y*Math.sin(turn),at[1]+x*Math.sin(turn)+y*Math.cos(turn)];return[...p,-lift+x*bend[0]+y*bend[1]]})
  const m=marks(cam,inch);if(!inside(c,m))continue
  const out=T.cardSize(m,card.map(p=>jitter(cam(p),.8)),1);if(out.why){no++;assert(out.why.length>20);continue}
  const e=Math.abs(out.inch/inch-1)*100;error.push(e);cover+=Math.abs(out.inch-inch)<=out.range;if(T.nearest(out.inch)!==inch)warn++}
 const s=say('Bank card, size error',error);console.log(`  refused ${no}, inside its own range ${Math.round(cover/error.length*100)}%, nearest usual size wrong ${Math.round(warn/error.length*100)}%`)
 assert(error.length>200&&s.median<1.5&&s.worst5<4&&cover/error.length>.85)
 const c={w:1920,h:1440,f:1500,x:960,y:720,k:0},cam=camera(c,[300,0,-1500],0,0,1),m=T.MARKS.map(p=>cam(tvAt(55,p))),q=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([u,v])=>[u*42.8,v*26.99,0])
 near(T.cardSize(m,q.map(cam)).inch,55,.01,'a perfect card');near(T.cardSize(m,q.map(p=>cam([p[1],p[0],0])).reverse()).inch,55,.01,'upright, the other way round')
 assert.match(T.cardSize(m,q.map(p=>cam([p[0]*1.1,p[1],0]))).why,/apart/);assert.match(T.cardSize(m,q.map((p,i)=>cam([p[0]*(i<2?1.15:.95),p[1],0]))).why,/opposite|apart/)
 assert(T.cardSize(m,[[1,1],[2,2],[3,3],[4,4]]).why);assert(T.cardSize([...m].reverse(),q.map(cam)).why);assert(T.cardSize(null,null).why);assert(T.cardSize(m,q.map(p=>cam(p.map(v=>v*.1)))).why)}

{ // 3. two pictures from spots a known distance apart, by tape measure (1 cm off)
 const run=(name,angles,far=[.45,.8])=>{const error=[],all=[];let no=0,cover=0
  for(let n=0;n<160;n++){const inch=pick([43,55,65,75]),c=lens(),spots=angles().map(a=>{const d=back(c,inch,between(...far));return[Math.sin(a*rad)*d,between(-.25,.05)*d,-Math.cos(a*rad)*d]})
   const v=spots.map(s=>({w:c.w,h:c.h,at:marks(camera(c,s),inch)}));if(!v.every(x=>inside(c,x.at)))continue
   const apart=Math.hypot(...spots[0].map((p,i)=>p-spots[1][i])),out=T.twoSize(v[0],v[1],apart+gauss()*10);if(out.inch)all.push(Math.abs(out.inch/inch-1)*100)
   if(out.why){no++;continue}error.push(Math.abs(out.inch/inch-1)*100);cover+=Math.abs(out.inch-inch)<=out.range}
  console.log(`Two pictures, ${name}: accepted ${error.length}, refused ${no}`);const s=error.length?say('  size error',error):null;if(s)console.log(`  inside its own range ${Math.round(cover/error.length*100)}%`);return{s,no,cover:cover/error.length,all:some(all)}}
 const wideApart=run('40 to 55 degrees to each side',()=>[between(-55,-40),between(40,55)])
 assert(wideApart.s.n>40&&wideApart.s.median<3&&wideApart.s.worst5<8&&wideApart.cover>.85)
 const mild=run('15 to 30 degrees to each side',()=>[between(-30,-15),between(15,30)]);if(mild.s)assert(mild.s.worst5<9)
 const front=run('both straight in front, one further back',()=>[gauss()*2,gauss()*2],[.35,.9]);assert(front.no>.95*(front.no+(front.s?.n||0)),'a frontal pair must be refused')
 console.log(`  had they not been refused: median ${front.all.median.toFixed(0)}%, worst 5% above ${front.all.worst5.toFixed(0)}%`)
 const c={w:1920,h:1440,f:1500,x:960,y:720,k:0},v=[-1700,1700].map(x=>({w:1920,h:1440,at:T.MARKS.map(p=>camera(c,[x,0,-1900],0,0,1)(tvAt(55,p)))}))
 near(T.twoSize(v[0],v[1],3400).inch,55,.4,'two perfect pictures');assert(T.twoSize(v[0],v[1],10).why);assert(T.twoSize(v[0],v[1],NaN).why);assert(T.twoSize(v[0],{...v[1],at:[[0,0],[1,1],[2,2],[3,3]]},3400).why)
 assert(T.twoSize(v[0],{...v[1],at:v[1].at.map((p,i)=>i?p:[p[0]+90,p[1]])},3400).why,'views that contradict each other')}

{ // distance and angle from the sofa, and how wide the camera sees
 for(const[name,a,help]of[['30 to 50 degrees from the side',[30,50],false],['almost straight in front',[0,6],false],['almost straight in front, with an earlier picture from the side',[0,6],true]]){
  const e=[],v=[],lean=[];let cover=0,sure=0;for(let n=0;n<160;n++){const inch=pick([43,55,65,75]),c=lens(),d=between(1500,4000),t=between(...a)*(rnd()<.5?-1:1)*rad,seen=x=>({w:c.w,h:c.h,at:marks(x,inch)}),one=seen(camera(c,[Math.sin(t)*d,0,-Math.cos(t)*d]))
   if(!inside(c,one.at))continue
   const b=back(c,inch,.6),old=help?[seen(camera(c,[Math.sin(.8)*b,0,-Math.cos(.8)*b]))]:[],o=T.distance(one,inch,old);assert(o);e.push(Math.abs(o.metres*1000/d-1)*100);v.push(Math.abs(o.degrees/(2*Math.atan(960/c.f)/rad)-1)*100);lean.push(Math.abs(o.angle-Math.abs(t)/rad));cover+=o.low*1000<=d&&d<=o.high*1000;sure+=o.sure}
  const s=say(`Distance, ${name}`,e),f=some(v);console.log(`  width of view off by a median ${f.median.toFixed(1)}%, angle by ${some(lean).median.toFixed(1)} degrees. Called sure ${Math.round(sure/e.length*100)}%, real distance inside the range ${Math.round(cover/e.length*100)}%`)
  assert(cover/e.length>.88,name);if(a[0]===30)assert(s.median<6);else if(!help)assert(sure/e.length<.1,'a view from straight in front does not say how far');else assert(s.median<4&&sure/e.length>.9)}
 assert.equal(T.look([],1),null);assert.equal(T.distance({w:1920,h:1440,at:[[0,0],[0,0],[0,0],[0,0]]},55),null)
 assert.equal(T.textScale(2.5,55),1);assert.equal(T.textScale(9,43),1.6);assert.equal(T.textScale(.5,75),.8)}

{ // aiming
 const hand=[[.7,.3],[.42,.31],[.43,.52],[.69,.5]],a=T.aim(hand);assert(a.map&&!a.why);hand.forEach((p,i)=>{const q=T.apply(a.map,p);near(q[0],T.AIMS[i][0],1e-9,'aim');near(q[1],T.AIMS[i][1],1e-9,'aim')})
 near(T.missed(a.map,hand[0],[.05,.05]),0,1e-9,'same corner');assert(T.missed(a.map,[.6,.4],[.05,.05])>T.LIMIT.repeat)
 for(const bad of[null,[[.5,.5],[.5,.5],[.5,.5],[.5,.5]],[[.5,.5],[.49,.5],[.49,.51],[.5,.51]],[[.7,.3],[.4,.5],[.4,.3],[.7,.5]],[...hand].reverse(),hand.map(([x,y])=>[1-x,y]),[[.7,.3],[.42,.45],[.43,.52],[.69,.6]],[[.7,.3],[.4,.3],[.55,.38],[.69,.5]]])assert(T.aim(bad).why,JSON.stringify(bad))}

{ // the finder, on drawn pictures: noise, blur, tilt, lamps, a card, burnt-out markers
 function draw(o){const w=o.w||960,h=o.h||720,c={w,h,f:w*.8,x:w/2,y:h/2,k:0},inch=55,d=back(c,inch,o.fill||.75),cam=camera(c,[Math.sin(o.a*rad)*d,(o.up||0)*d,-Math.cos(o.a*rad)*d],o.roll||0,0,1),hm=T.homography(T.MARKS,T.MARKS.map(m=>cam(tvAt(inch,m)))),q=[1,2,3,4].map(()=>0),inv=T.homography(T.MARKS.map(m=>cam(tvAt(inch,m))),T.MARKS)
  const col=[[255,20,20],[20,220,40],[40,70,255],[250,220,20]],p=new Float32Array(w*h*3),lamps=Array.from({length:o.lamps||0},()=>[rnd()*w,rnd()*h,8+rnd()*30,pick([[255,60,40],[60,200,90],[70,90,240],[240,200,60],[250,250,250]])])
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){const[u,v]=T.apply(inv,[x+.5,y+.5]);let r=o.wall||[120,110,98]
   if(u>-.02&&v>-.03&&u<1.02&&v<1.03){r=[10,10,12];T.MARKS.forEach((m,i)=>{const e=Math.hypot(u-m[0],(v-m[1])*T.HIGH)/(T.DOT/2);if(e<1)r=o.burnt&&e<.75?[255,252,248]:col[i]})
    if(o.card&&Math.abs(u-.45)<.0351&&Math.abs(v-.5)<.0394)r=[190,60,60]}
   else for(const l of lamps)if(Math.hypot(x-l[0],y-l[1])<l[2])r=l[3]
   for(let k=0;k<3;k++)p[(y*w+x)*3+k]=r[k]*(o.light||1)*(o.warm?[1.1,1,.75][k]:1)}
  const R=Math.round(o.blur||0);for(let t=0;t<(R?2:0);t++)for(const[sx,sy]of[[1,0],[0,1]]){const s=p.slice();for(let y=R;y<h-R;y++)for(let x=R;x<w-R;x++)for(let k=0;k<3;k++){let n=0;for(let j=-R;j<=R;j++)n+=s[((y+j*sy)*w+x+j*sx)*3+k];p[(y*w+x)*3+k]=n/(2*R+1)}}
  const data=new Uint8ClampedArray(w*h*4);for(let i=0;i<w*h;i++){for(let k=0;k<3;k++)data[i*4+k]=p[i*3+k]+gauss()*(o.noise||0);data[i*4+3]=255}
  return{pic:{data,width:w,height:h},want:T.MARKS.map(m=>cam(tvAt(inch,m)))}}
 const off=[],cases=[['plain',{a:0}],['tilted 45',{a:45}],['tilted -50, from above',{a:-50,up:-.25}],['rolled 25',{a:15,roll:25}],['noisy',{a:20,noise:22}],['blurred',{a:20,blur:3,noise:8}],['small',{a:10,fill:.32,noise:6}],['dim',{a:20,light:.45,noise:8}],['warm light',{a:10,warm:true}],['burnt out',{a:20,burnt:true,noise:5}],['with a card',{a:10,card:true,noise:5}],['upright picture',{a:25,w:720,h:960,noise:6}],['lamps',{a:-20,lamps:14,noise:6}],['large picture',{a:30,w:1920,h:1440,noise:8}]]
 for(const[name,o]of cases){const{pic,want}=draw(o),got=T.findMarks(pic);assert(got,'not found: '+name);const e=Math.max(...got.map((p,i)=>Math.hypot(p[0]-want[i][0],p[1]-want[i][1])));off.push(e);assert(e<1,`${name}: ${e.toFixed(2)} px off`)}
 console.log(`Marker finder: ${cases.length} drawn pictures, furthest marker off by a median ${some(off).median.toFixed(2)} px, at most ${Math.max(...off).toFixed(2)} px`)
 // nothing there, one marker covered, or colours in the wrong places
 const{pic}=draw({a:0,lamps:20,noise:6}),blank=new Uint8ClampedArray(pic.data.length).fill(90);assert.equal(T.findMarks({...pic,data:blank}),null)
 const flip=draw({a:0}),d=flip.pic.data,w=flip.pic.width;for(let y=0;y<flip.pic.height;y++)for(let x=0;x<w/2;x++)for(let k=0;k<4;k++){const i=(y*w+x)*4+k,j=(y*w+w-1-x)*4+k;[d[i],d[j]]=[d[j],d[i]]}assert.equal(T.findMarks(flip.pic),null,'a mirrored picture')
 const hid=draw({a:0});for(let y=0;y<360;y++)for(let x=0;x<480;x++)hid.pic.data.fill(60,(y*960+x)*4,(y*960+x)*4+3);assert.equal(T.findMarks(hid.pic),null,'one marker covered')
 // bigger tests keep the whole chain honest: found markers into the card's sum
 const o=draw({a:20,w:1920,h:1440,noise:8,card:true}),got=T.findMarks(o.pic);assert(T.homography(got,T.MARKS))}

{ // has the phone moved?
 const w=128,h=96,room=(()=>{const a=new Float32Array(260*200).fill(120);for(let n=0;n<90;n++){const x=rnd()*260|0,y=rnd()*200|0,ww=6+rnd()*50|0,hh=6+rnd()*50|0,v=30+rnd()*200;for(let j=y;j<Math.min(200,y+hh);j++)for(let i=x;i<Math.min(260,x+ww);i++)a[j*260+i]=v}return a})()
 const see=(dx=0,dy=0,o={})=>{const g=new Float32Array(w*h);for(let y=0;y<h;y++)for(let x=0;x<w;x++){let v=room[(y+50+dy)*260+x+60+dx];if(o.side)v=v*(.6+.8*x/w);v=v*(o.light||1)+(o.add||0);if(o.person&&Math.hypot((x-o.person)/16,(y-70)/40)<1)v=90+20*Math.sin(x*.7+(o.sway||0));g[y*w+x]=Math.max(0,Math.min(255,v+gauss()*1.5))}return T.edges(g,w,h)}
 const base=see();for(const[name,b]of[['nothing',see()],['brighter',see(0,0,{light:1.35})],['darker',see(0,0,{light:.5})],['a lamp on one side',see(0,0,{side:true})],['somebody there',see(0,0,{person:60})],['somebody and less light',see(0,0,{person:90,light:.6})]])assert.equal(T.shifted(base,b),'same',name)
 assert.equal(T.shifted(see(0,0,{person:40}),see(0,0,{person:85,sway:2})),'same','somebody walking')
 for(const[dx,dy]of[[2,0],[0,2],[-3,1],[4,4],[14,0],[30,-20],[0,25]]){assert.equal(T.shifted(base,see(dx,dy)),'moved',`${dx} ${dy}`);assert.equal(T.shifted(base,see(dx,dy,{light:.7,person:60})),'moved',`${dx} ${dy} with somebody`)}
 assert.equal(T.shifted(base,T.edges(new Float32Array(w*h).fill(3),w,h)),null,'lights off cannot be told');assert.equal(T.shifted(null,base),null)
 near(T.tilted(T.down(80,2),T.down(80,2)),0,1e-4,'still');near(T.tilted(T.down(80,2),T.down(77,2)),3,.01,'tipped');near(T.tilted(T.down(10,88),T.down(170,-88)),4,.2,'past upright')}
console.log('TV setup checks passed')
