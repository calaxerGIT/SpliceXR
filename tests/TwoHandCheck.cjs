// Run node tests/TwoHandCheck.cjs. Synthetic landmarks, no camera, network or native mouse.
const fs=require('node:fs'),assert=require('node:assert/strict')
const html=fs.readFileSync(require('node:path').join(__dirname,'../senders/room/index.html'),'utf8')
function section(a,b){
 const start=html.indexOf(a),end=html.indexOf(b,start)
 assert(start>=0&&end>start,a)
 return html.slice(start,end)
}
const source=section('const HAND=', 'function readHands')+
 section('function readHands','// The button under a hand')+
 section('function press(h,now)','const BONES')+
 section('function dropTab(h)','function pointing()')+
 section('function tell(kind','async function pump()')
function setup(){
 return Function(`
 let enabled=true,seen=[],two=null,busy=false,handRuns=0,sky=null,shade=false,firm=false,active=true,session=null,
 solo=true,handed=2,yaw=0,pitch=0,sx=0,sy=0,cur=0,sending=true,recovering=false,lostAt=-1e9
 // In a browser window always exists, and the wrist player hangs its watchFrame on it only when it is served with the page.
 const window={}
 const line=[],S=[{e:{classList:{remove(){}}}}],document={elementsFromPoint:()=>[]}
 const $=()=>({videoWidth:1000,videoHeight:1000}),handMouse=()=>enabled,inside=()=>true,
 aimed=(h,p=h)=>({clientX:p.x,clientY:p.y}),where=e=>({x:e.clientX/1000,y:e.clientY/1000}),
 handCursor=p=>p,held=v=>v,local=(x,y)=>[x,y],grab=m=>({...m}),apply=()=>line.push({kind:'zoom'}),
 far=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y),toPage=p=>({x:p.x*1000,y:p.y*1000}),
 middleUp=()=>false,flipped=()=>false,clapped=()=>false,meeting=()=>false,pointing=()=>{},show=()=>{},
 xNear=()=>null,cornerAt=()=>null
 const wake=()=>{},chirp=()=>{},filling=()=>{} // pinch sounds have their own check
 ${source}
 hidden=()=>false
 return {readHands,line,window,disable:()=>enabled=false,switchScreen:()=>S[0]={e:{classList:{remove(){}}}}}
 `)()
}
function hand(x,closed,y=500){
 const m=Array.from({length:21},()=>({x:x/1000,y:y/1000,z:0}))
 m[5].x-=.05;m[17].x+=.05;m[20].y+=.15
 const gap=closed ? .005 : .04
 m[4].x-=gap;m[8].x+=gap
 return m
}
function run(rows){
 const {readHands,line,disable,switchScreen}=setup()
 readHands([hand(250,false),hand(750,false)],1000)
 for(const [t,a,b,x=250,z=750,y=500,reverse=false] of rows){
  if(a==='disable'){disable();continue}
  if(a==='switch'){switchScreen();continue}
  const pair=[a===null?null:hand(x,a,y),b===null?null:hand(z,b,y)].filter(Boolean)
  readHands(reverse?pair.reverse():pair,1000+t)
 }
 return line.map(e=>e.kind==='click'?Math.round(e.x*1000):e.kind)
}
const close=[50,true,true],open=[200,false,false]
const cases=[
 ['left only',[[50,true,false],open],[250]],
 ['right only',[[50,false,true],open],[750]],
 ['simultaneous',[close,[100,true,true],open],[250,750]],
 ['left first',[[50,true,false],[100,true,true],[150,false,true],open],[250,750]],
 ['right first',[[50,false,true],[100,true,true],[150,true,false],open],[750,250]],
 ['reordered detections',[close,[100,true,true,250,750,500,true],[150,false,true,250,750,500,true],open],[250,750]],
 ['jitter',[close,[100,true,true,254,747,504],open],[250,750]],
 ['duplicate detection',[[50,true,true,250,250],open],[250]],
 ['scroll',[close,[150,true,true,250,750,600],open],['scroll']],
 ['zoom',[close,[150,true,true,125,875],open],['zoom']],
 ['lost hand',[close,[100,true,null],open],[]],
 ['both lost',[close,[100,null,null],open],[]],
 ['lost after release',[close,[100,false,true],[150,false,null],open],[]],
 ['screen changed',[close,[100,'switch'],open],[]],
 ['screen changed before overlap',[[50,true,false],[80,'switch'],[100,true,true],open],[]],
 ['control disabled',[close,[100,'disable'],open],[]],
 ['pinch restarted',[close,[100,false,true],[150,true,true],open],[]],
 ['drag interrupted',[[50,true,false],[350,true,false,320],[400,true,true,320],[450,false,false,320]],['down','move','up']],
 ['motion on release',[close,[150,false,false,250,750,600]],[]],
 ['reverse release',[close,[100,true,false],open],[750,250]],
 ['reverse same frame',[close,[150,false,false,250,750,500,true]],[250,750]],
 ['repeat',[close,open,[300,true,true],[400,false,false]],[250,750,250,750]],
 ['long hold',[close,[900,true,true],[950,false,false]],[]],
]
for(const [name,rows,want] of cases){
 const actual=run(rows)
 console.log(name,actual,'expected',want)
 if(JSON.stringify(actual)!==JSON.stringify(want))process.exitCode=1
}

// The wrist player gets every picture first. What it keeps must not reach the PC, and what it hands back must work as before.
{
 const {readHands,line,window}=setup()
 let kept=true
 const asked=[]
 window.watchFrame=(list,now)=>{asked.push([list.length,now]);return kept}
 const tap=t=>{for(const [d,a] of [[0,false],[50,true],[200,false]])readHands([hand(250,a),hand(750,false)],t+d)}
 tap(1000)
 assert.deepEqual(line.map(e=>e.kind),[])
 kept=false
 tap(2000)
 assert.deepEqual(line.map(e=>e.kind),['click'])
 assert.deepEqual(asked,[1000,1050,1200,2000,2050,2200].map(t=>[2,t]))
 console.log('wrist player goes first: passed')
}
