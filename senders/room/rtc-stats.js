// How the video plays, from the browser's getStats(), told to the PC every two seconds. Numbers only.
// SpliceRtcStats.start(()=>playing&&{pc,viewer,slot}) returns a function that stops it.
(root=>{
const MOST={jitter_buffer_ms:10000,decode_ms:10000,fps:240,dropped:1e6}
const inbound=report=>{let found=null;report.forEach(x=>{if(x.type==='inbound-rtp'&&(x.kind||x.mediaType)==='video')found=x});return found}
// Between two reports of the same stream. Null while too little is known.
function measures(x,was){
 if(!x||!was||x.id!==was.id||x.ssrc!==was.ssrc)return null
 const d=k=>x[k]-was[k],time=d('timestamp'),out=d('jitterBufferEmittedCount'),frames=d('framesDecoded'),m={}
 if(!(time>0&&out>0&&frames>=0))return null
 m.jitter_buffer_ms=1000*d('jitterBufferDelay')/out
 m.fps=1000*frames/time
 if(frames&&d('totalDecodeTime')>=0)m.decode_ms=1000*d('totalDecodeTime')/frames // not every browser says
 if(d('framesDropped')>=0)m.dropped=d('framesDropped')
 for(const k in m){if(!Number.isFinite(m[k]))return null;m[k]=Math.round(10*Math.min(MOST[k],Math.max(0,m[k])))/10}
 return m}
async function post(body){
 const r=await fetch('/halo/v1/streams/report',{method:'POST',redirect:'error',cache:'no-store',signal:AbortSignal.timeout(4000),
  headers:{'Content-Type':'application/json','X-Splice-Control':root.spliceControl},body:JSON.stringify(body)})
 return r.ok?(await r.json()).data:null}
function start(get,{send=post,told=()=>{},every=2000}={}){
 let pc=null,was=null,busy=false
 const timer=setInterval(async()=>{
  const now=get()
  if(!now){pc=was=null;return}
  if(busy)return
  busy=true
  try{
   const x=inbound(await now.pc.getStats()),m=now.pc===pc?measures(x,was):null
   if(now.pc!==pc||m||!was||x?.ssrc!==was.ssrc)[pc,was]=[now.pc,x]
   if(m){const answer=await send({viewer:now.viewer,slot:now.slot,measures:m});if(answer)told(answer)}
  }catch{}finally{busy=false}},every)
 return()=>clearInterval(timer)}
const api={version:1,measures,inbound,start}
if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.SpliceRtcStats=api
})(typeof globalThis!=='undefined'?globalThis:this)
