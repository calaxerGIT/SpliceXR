// Run node tests/check_pinky.cjs [older page.html]. Thumb to pinky goes back to all the screens; look-alikes must not.
// A 3D hand is posed, turned, projected as the phone's front camera sees it, and blurred like the tracker's output.
const fs=require('node:fs'),assert=require('node:assert/strict'),path=require('node:path')
const own=path.join(__dirname,'../senders/room/index.html'),html=fs.readFileSync(process.argv[2]||own,'utf8')
const section=(a,b)=>{const i=html.indexOf(a),j=html.indexOf(b,i);assert(i>=0&&j>i,a);return html.slice(i,j)}
const source=section('const reach=(q','async function load()')+section('const far=','const reachSlider')+section('let paths=[]','const HAND=')+
 section('const HAND=','// The button under a hand')+section('function press(h,now)','const BONES')+section('function dropTab(h)','function pointing()')+
 (html.includes('function leaning(')?section('function leaning(','function showNext('):'')
function page(w,h,handed,next){return Function('W','H','handed','next',`
 let seen=[],two=null,busy=false,handRuns=0,shade=false,firm=false,active=true,session=null,flip={from:0,last:-1e9,done:false},
 solo=true,yaw=0,pitch=0,sx=0,sy=0,sz=1,cur=0,backs=0,toggles=0
 const out=[],S=[{n:'A',e:{classList:{remove(){}}}}],document={elementsFromPoint:()=>[]},control=()=>toggles++
 const $=()=>({videoWidth:W,videoHeight:H}),handMouse=()=>solo,inside=()=>true,setTimeout=()=>{},hint=t=>{if(/fitted/.test(t))backs++},paint=()=>{},seeAll=()=>{},
 closeOne=()=>{backs++},aimed=(h,p=h)=>p,where=e=>({x:e.x/W,y:e.y/H}),handCursor=p=>p,held=v=>v,local=(x,y)=>[x,y],
 grab=m=>({...m}),apply=()=>{},tell=k=>out.push(k),toPage=p=>({x:(1-p.x)*W*.55,y:p.y*H*.55}),pointing=()=>{},show=()=>{},
 xNear=()=>null,cornerAt=()=>null,can=()=>next,neighbour=()=>({}),showNext=()=>{},goNext=()=>out.push('next')
 ${source}
 return {readHands,out,get backs(){return backs+(out.includes('tabstart')?1:0)},get toggles(){return toggles},get little(){return seen.some(h=>h.little)}}`)(w,h,handed,next)}
let seed=1;const rnd=()=>{seed=seed*48271%2147483647;return seed/2147483647},gauss=()=>Math.sqrt(-2*Math.log(rnd()))*Math.cos(6.2832*rnd()),span=(a,b)=>a+(b-a)*rnd()
// Centimetres. x towards the pinky, y along the fingers, z away from the camera, with the palm facing the camera.
const KNUCKLE=[[-2.6,9,0],[-.3,9.3,0],[1.8,8.8,.1],[3.6,7.8,.4]],BONE=[[4.5,2.6,2.2],[5,3,2.4],[4.6,2.9,2.4],[3.6,2.1,2]]
function pose({bend,thumb,touch}){ // bend: how far each finger is curled, 0 straight to 1 in the palm. touch: the thumb's place next to a fingertip
 const p=[[0,0,0],[-2.4,1.6,-.8]]
 const tips=bend.map((b,i)=>{let a=0,at=KNUCKLE[i],side=(i-1.2)*.09*(1-b);const row=[at]
  ;[80,95,55].forEach((most,k)=>{a+=b*most/57.3;const l=BONE[i][k];at=[at[0]+l*side-(i===3?l*b*.45:0),at[1]+l*Math.cos(a),at[2]-l*Math.sin(a)];row.push(at)});return row})
 const end=touch===undefined?thumb:tips[touch][3].map((v,i)=>v+[-.8,-.5,-.6][i])
 p.push([-4,4,-1.6],[(-4+end[0])/2-.6,(4+end[1])/2,(-1.6+end[2])/2-.6],end);return p.concat(...tips)}
const mix=(a,b,t)=>a.map((v,i)=>v.map((x,k)=>x+(b[i][k]-x)*t))
function camera(w,h,v){ // the phone's wide front camera, with the hand somewhere in the picture
 const f=.72*Math.max(w,h),[cp,sp,cy,sy,cr,sr]=[v.pitch,v.yaw,v.roll].flatMap(a=>[Math.cos(a/57.3),Math.sin(a/57.3)]),bias=Array.from({length:21},()=>gauss())
 return p=>{
  const at=p.map(([x,y,z])=>{y-=6;x*=v.mirror?-1:1;[y,z]=[y*cp-z*sp,y*sp+z*cp];[x,z]=[x*cy+z*sy,z*cy-x*sy];[x,y]=[x*cr-y*sr,x*sr+y*cr];return[x,-y,z+v.far]})
  const wide=f*6/v.far,wild=rnd()<.12 // now and then one picture has the thumb or a fingertip in the wrong place
  const odd=wild?[4,20][rnd()*2|0]:-1
  return at.map(([x,y,z],i)=>{const tip=i&&i%4===0?1:.5,n=.03*wide*tip+(i===odd?.3*wide:0)
   return{x:v.x+(f*x/z+gauss()*n)/w,y:v.y+(f*y/z+gauss()*n)/h,z:(f*(z-at[0][2])/v.far+(bias[i]*.17+gauss()*.06)*wide*tip)/w}})}}
const open={bend:[.05,.05,.08,.1],thumb:[-6.5,8,-1.5]}
const some=()=>span(-.04,.04)
const touch=(b=[.06,.08,.2,.62])=>()=>({bend:b.map(x=>x+some()),touch:3})
const YES={
 'plain':touch(),'quick tap':touch(),'ring folds along':touch([.08,.16,.45,.64]),'middle half bent':touch([.1,.3,.4,.62]),'index a little bent':touch([.24,.14,.3,.62])}
const NO={
 'open hand':()=>open,'relaxed hand':()=>({bend:[.25,.3,.35,.38].map(x=>x+some()),thumb:[-4,7.5,-3]}),
 'curled hand':()=>({bend:[.5,.55,.6,.6].map(x=>x+some()),thumb:[-2.8,7,-3.6]}),
 'fist, thumb across':()=>({bend:[.95,.97,.97,.95],thumb:[.6,6.8,-4.6]}),
 'index pinch':()=>({bend:[.42,.2,.15,.12].map(x=>x+some()),touch:0}),
 'index pinch, others curled':()=>({bend:[.45,.5,.6,.65].map(x=>x+some()),touch:0}),
 'middle pinch':()=>({bend:[.15,.45,.25,.2].map(x=>x+some()),touch:1}),
 'ring pinch':()=>({bend:[.08,.15,.52,.35].map(x=>x+some()),touch:2}),
 'pointing, thumb on middle':()=>({bend:[.05,.75,.85,.88].map(x=>x+some()),touch:1}),
 'raised middle finger':()=>({bend:[.85,.03,.88,.9].map(x=>x+some()),thumb:[-.4,6.6,-4]}),
 'pinky folds, thumb out':()=>({bend:[.06,.08,.2,.62].map(x=>x+some()),thumb:[-6,7.5,-2]})}
const VIEWS={ // the hand below the phone's camera leans away from it, so its fingers look short
 portrait:()=>[720,1280,{pitch:span(-50,20),yaw:span(-30,30),roll:span(-45,45),x:span(.35,.65),y:span(.4,.7)}],
 landscape:()=>[1280,720,{pitch:span(-25,20),yaw:span(-30,30),roll:span(-30,30),x:span(.35,.65),y:span(.45,.55)}]}
function play(view,make,{hold,step,handed=1,slide=0,clap=false,next=false}){
 const [w,h,v]=VIEWS[view]();Object.assign(v,{far:span(32,48),mirror:rnd()<.5})
 const p=page(w,h,handed,next),a=pose(open),b=pose(make()),see=camera(w,h,v),go=span(120,200);let now=1000;p.touched=0
 const other=clap&&camera(w,h,{...v,mirror:!v.mirror,x:1-v.x}),from=v.x
 for(let t=-500;t<go*2+hold+300;t+=step*span(.92,1.12)){
  const k=t<0?0:t<go?t/go:t<go+hold?1:Math.max(0,1-(t-go-hold)/go)
  if(rnd()>.03){const e=k*k*(3-2*k),m=mix(a,b,e),far=clap?.3*(1-e)+.04:0
   const at=(f,x)=>f(m).map(q=>({...q,x:q.x+x})) // a clap brings two hands together, a drag slides one
   p.readHands(clap?[at(see,.5-from-far),at(other,from-.5+far)]:[at(see,slide*Math.max(0,Math.min(1,(t-go)/hold)))],now+t+500)
   p.touched+=p.little}else p.readHands([],now+t+500)}
 return p}
const N=+process.env.N||400,old=!!process.argv[2];let wrong=0
const check=(ok,text)=>{console.log((ok?'ok   ':'FAIL ')+text);if(!ok)wrong++}
// The tips of the ring finger and the pinky are neighbours, so a blurred ring pinch passes now and then. It did more often before.
for(const view in VIEWS){
 for(const name in YES){let n=0;for(let i=0;i<N;i++)n+=play(view,YES[name],{hold:name==='quick tap'?90:span(180,400),step:i%2?50:66}).backs>0
  check(n/N>=(name==='quick tap'?.8:.9),`${view}, ${name}: worked ${(100*n/N).toFixed(1)}%`)}
 {let n=0;for(let i=0;i<N;i++)n+=play(view,YES.plain,{hold:300,step:50,handed:2}).backs>0;check(n/N>=.9,`${view}, in 2h: worked ${(100*n/N).toFixed(1)}%`)}
 // With the switch for the next screen on, going back happens on letting go, and must not turn into a switch.
 if(!old)for(const name of['plain','quick tap']){let n=0,m=0;for(let i=0;i<N;i++){const p=play(view,YES[name],{hold:name==='plain'?300:90,step:i%2?50:66,next:true});n+=p.backs>0;m+=p.out.includes('next')}
  check(n/N>=(name==='plain'?.9:.8)&&m/N<=.01,`${view}, ${name}, next screen on: worked ${(100*n/N).toFixed(1)}%, switched ${(100*m/N).toFixed(1)}%`)}
 // Never taken for a pinky touch on the way, so a drag is not dropped and a clap is still a clap.
 for(const[name,make,more]of[['drag',NO['index pinch'],{slide:.25}],['clap',NO['open hand'],{clap:true,handed:2}]]){
  let n=0;for(let i=0;i<N;i++)n+=play(view,make,{hold:500,step:40,...more}).touched>0
  check(n/N<=.01,`${view}, ${name}: disturbed ${(100*n/N).toFixed(1)}%`)}
 for(const name in NO){let n=0,m=0;for(let i=0;i<N;i++){const p=play(view,NO[name],{hold:600,step:i%2?33:50});n+=p.backs>0;m+=p.toggles>0}
  check(n/N<=(name==='ring pinch'?.05:.01),`${view}, ${name}: false ${(100*n/N).toFixed(1)}%`)}}
// A real screen recording of 28 Dec 2026, upright phone: points read off the drawn hand every 50 ms, in the order below.
// A drawing has no depth. Flat, the first try would have counted on the old page and it did not, so depth kept the tips apart.
const IDS=[0,4,5,8,9,12,13,16,17,20]
const FILM={'first try':[
 [291,690,74,350,192,419,157,235,245,407,220,120,293,415,194,127,334,443,103,343],
 [687,685,479,322,586,411,556,275,648,391,621,83,704,400,595,98,748,434,500,352],
 [1083,717,870,344,984,418,972,146,1048,404,1040,70,1105,420,997,127,1150,462,893,392],
 [1472,726,1243,360,1382,398,1390,117,1450,394,1452,47,1505,413,1402,110,1549,458,1270,377],
 [319,1500,49,1168,230,1180,187,940,288,1172,275,835,338,1190,248,872,368,1227,119,1085]],
'second try':[
 [702,1515,400,1180,607,1190,578,934,665,1184,647,852,712,1198,609,897,752,1237,489,1124],
 [1086,1519,800,1188,967,1197,952,934,1029,1189,1020,853,1080,1203,971,907,1124,1239,852,1150],
 [1470,1524,1223,1166,1336,1216,1311,952,1399,1200,1369,880,1455,1212,1325,930,1505,1247,1243,1201],
 [290,2307,47,1950,158,2008,130,1740,220,1992,190,1668,280,2003,147,1730,327,2037,66,1995],
 [682,2296,420,1971,552,1988,523,1744,615,1976,575,1662,672,1990,535,1718,724,2018,445,1966],
 [1083,2290,791,1996,960,1989,913,1747,1018,1980,967,1672,1072,1990,935,1708,1119,2020,858,1951]],
'third try, other hand':[
 [2170,475,2396,117,2325,178,2488,39,2377,234,2590,80,2402,297,2590,90,2409,370,2456,150],
 [132,990,403,652,275,699,449,557,328,757,540,600,357,823,440,662,363,898,374,727],
 [649,998,913,650,798,713,973,562,853,771,1035,620,880,832,1035,640,888,908,893,713],
 [1170,993,1392,638,1329,702,1514,572,1380,767,1570,640,1403,833,1560,680,1407,917,1424,738],
 [1670,1007,1868,622,1843,726,2020,580,1896,793,2060,690,1914,857,2050,700,1917,935,1955,726]]}
for(const name in FILM)for(const depth of [0,.5]){
 const p=page(720,1280,1);let t=1000;const list=[]
 for(const row of FILM[name]){
  const m=Array.from({length:21},()=>({x:.5,y:.7,z:0})),at=i=>{const k=IDS.indexOf(i)*2;return[row[k]-row[0],row[k+1]-row[1]]}
  const wide=Math.max(.6*Math.hypot(...at(9)),Math.hypot(at(5)[0]-at(17)[0],at(5)[1]-at(17)[1]))
  for(const i of IDS)m[i]={x:.5+at(i)[0]/720,y:.7+at(i)[1]/1280,z:i===20?depth*wide/720:0}
  const d=(a,b)=>Math.hypot(at(a)[0]-at(b)[0],at(a)[1]-at(b)[1])/wide;list.push(d(4,20).toFixed(2))
  p.readHands([m],t+=50)}
 check(p.backs>0,`recording, ${name}, depth apart ${depth}: ${p.backs?'worked':'missed'}; thumb to pinky ${list.join(' ')}`)}
if(wrong&&!old)process.exitCode=1
console.log(wrong,'wrong')
