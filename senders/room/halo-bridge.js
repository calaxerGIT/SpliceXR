// Between the Halo page and the PC: live state in as DOM events on window, commands out as promises. It draws nothing.
//  splice:media       {title,artist,playing,artUrl,revision, session,app,can,sessions}
//  splice:devices     [{id,name,slots,online}]
//  splice:gaze        {x,y} in CSS pixels of the viewport, or null
//  splice:<topic>     every other topic of /halo/v1/events, with its data as it came
//  splice:connection  {state,why,status}: connecting, live, waiting (it tries again), paused (hidden page), stopped, off (this PC has no Halo)
// A listener that comes late reads SpliceHalo.get(topic). Commands are sent once and never again by themselves.
// Works as a plain script (window.SpliceHalo) and in Node, where create(window) takes a stand-in.
(root=>{
'use strict'
const VERSION=1,FIRST=500,MOST=30000,SILENT=15000,LINGER=3000,ANSWER=10000,ALIVE=5000,STALE=500,LONGEST=4e6
const NAMES={windows:'PC',linux:'Linux',phone:'Phone'}

function create(w,options={}){
 const now=()=>w.Date.now() /* counts on while a phone sleeps */,values=new Map(),said=new Map(),art=new Map(),fetching=new Set()
 let on=false,run=null,timer=0,tries=0,boot=null,wanted=options.topics||null,raw=null,link={state:'off',why:'Not started.',status:null}
 const tell=(name,detail)=>w.dispatchEvent(new w.CustomEvent('splice:'+name,{detail}))
 function keep(topic,detail){ // the same value again, for example after a reconnect, is no news
  const text=JSON.stringify(detail);if(said.get(topic)===text)return
  said.set(topic,text);values.set(topic,detail);tell(topic,detail)}
 function state(name,why=null,status=null){
  if(link.state===name&&link.why===why&&link.status===status)return
  link={state:name,why,status};tell('connection',link)}

 // Requests
 class HaloError extends Error{constructor(e){super(e.message);this.name='HaloError';this.status=null;Object.assign(this,e,{retry:!!e.retry})}}
 const post=(route,body,signal)=>w.fetch('/halo/v1/'+route,{method:'POST',redirect:'error',cache:'no-store',signal,
  headers:{'Content-Type':'application/json','X-Splice-Control':w.spliceControl},body:JSON.stringify(body)})
 async function refusal(res){const a=await res.json().catch(()=>null)
  return new HaloError({code:'failed',message:'The PC answered '+res.status+'.',...a?.error,status:res.status})}
 async function ask(route,body){
  if(!w.spliceHalo||!w.spliceControl)throw new HaloError({code:'unavailable',message:'Halo is not on for this page.'})
  const c=new w.AbortController(),t=w.setTimeout(()=>c.abort(),ANSWER)
  try{
   const res=await post(route,body,c.signal);if(!res.ok)throw await refusal(res)
   return(await res.json()).data
  }catch(e){
   if(e instanceof HaloError)throw e
   throw new HaloError({code:'no_answer',message:'No answer from the PC. It may have been done all the same.'})
  }finally{w.clearTimeout(t)}}
 const barred=e=>e.status===401||e.status===403&&(e.code==='forbidden'||e.code==='failed')
 async function call(route,body={}){
  if(typeof route!=='string'||!/^[a-z]+(\/[a-z]+)*$/.test(route)||route==='events')throw new HaloError({code:'bad_request',message:'There is no such route.'})
  try{return await ask(route,body)}
  catch(e){ // 'forbidden' may be about this one command or the whole page. A harmless question tells which.
   if(on&&barred(e)){const mine=run;ask('hello',{}).catch(x=>{if(on&&run===mine&&barred(x))end('stopped',x.message,x.status)})}
   throw e}}

 // The stream
 function drop(){w.clearTimeout(timer);timer=0;const r=run;run=null;if(r){w.clearTimeout(r.watch);r.stop.abort()}}
 function end(name,why,status=null){on=false;drop();state(name,why,status)}
 function later(why,status=null){
  drop();if(!on)return
  if(w.document.hidden)return state('paused')
  const wait=Math.min(MOST,FIRST*2**Math.min(tries++,10))*(.5+w.Math.random()/2)
  state('waiting',why,status);timer=w.setTimeout(connect,wait)}
 async function connect(){
  drop();if(!on)return
  if(w.document.hidden)return state('paused')
  const me=run={stop:new w.AbortController(),began:0,heard:now()},alive=()=>run===me
  const hear=()=>{me.heard=now();w.clearTimeout(me.watch);me.watch=w.setTimeout(()=>alive()&&later('The PC went silent.'),SILENT)}
  if(link.state!=='waiting')state('connecting')
  hear()
  try{
   let res=await post('hello',{},me.stop.signal);if(!alive())return
   if(!res.ok)throw await refusal(res)
   const hello=(await res.json()).data;if(!alive())return
   if(hello.version!==VERSION)return end('stopped','This page and the PC have different versions. Reload it.')
   const topics=hello.topics.filter(t=>!wanted||wanted.includes(t))
   if(!topics.length)return end('off','The PC offers none of these topics.')
   values.set('hello',hello)
   res=await post('events',{topics,viewer},me.stop.signal);if(!alive())return
   if(!res.ok)throw await refusal(res)
   const reader=res.body.getReader(),text=new w.TextDecoder();let rest=''
   for(;;){
    const{done,value}=await reader.read();if(!alive())return
    if(done)throw Error('The PC closed the connection.')
    hear();rest+=text.decode(value,{stream:true})
    if(rest.length>LONGEST)throw Error('Not understood.')
    const lines=rest.split('\n');rest=lines.pop()
    for(const line of lines)if(line){take(JSON.parse(line),me);if(!alive())return}
    if(me.began&&now()-me.began>ALIVE)tries=0} // one that ends right away does not count as a success
  }catch(e){
   if(!alive())return
   if(barred(e))return end('stopped',e.message,e.status)
   if(e.status===404)return end('off','This PC has no Halo interface.',404)
   later(e instanceof HaloError?e.message:'The PC cannot be reached.',e.status||null)}}
 function take(item,me){
  if(item.topic==='beat')return
  if(item.topic==='hello'){
   if(item.boot!==boot){boot=item.boot;said.clear()} // the PC started afresh: tell everything again
   me.began=now();return state('live')}
  const d=item.data
  if(item.topic==='media'){raw=d;return media()}
  if(item.topic==='devices'){if(Array.isArray(d?.devices))keep('devices',d.devices.map(v=>({id:v.id,name:v.name||NAMES[v.kind]||v.id,slots:v.slots,online:!!v.online})));return}
  keep(item.topic,d)}

 // Music: the player Windows puts first, or else one that plays
 const mark=s=>{ // the same as long as the same thing plays or rests in the same player
  let h=5381;for(const c of JSON.stringify([s.id,s.title,s.artist,s.album,s.state]))h=(h*33^c.charCodeAt(0))>>>0
  return s.id+'-'+h.toString(36)}
 function media(){
  const sessions=Array.isArray(raw?.sessions)?raw.sessions:[],s=sessions.find(s=>s.current)||sessions.find(s=>s.state==='playing')||sessions[0]
  if(!s)return keep('media',{title:'',artist:'',playing:false,artUrl:null,revision:'none',session:null,app:null,can:{},sessions,...(raw?.error?{error:raw.error}:{})})
  if(s.art&&!art.has(s.art))picture(s.art)
  keep('media',{title:s.title,artist:s.artist,playing:s.state==='playing',artUrl:art.get(s.art)||null,revision:mark(s),session:s.id,app:s.app,can:s.can,sessions})}
 async function picture(id){
  if(fetching.has(id))return
  fetching.add(id)
  try{
   const{url}=await ask('media/art',{id})
   if(!/^data:image\/(png|jpeg);base64,/.test(url))return
   art.set(id,url);if(art.size>24)art.delete(art.keys().next().value)
   if(raw?.sessions?.some(s=>s.art===id))media()
  }catch{}finally{fetching.delete(id)}} // the next media event tries again
 async function command(action,{value,session,revision}={}){
  const m=values.get('media')
  if(revision!==undefined&&revision!==m?.revision)throw new HaloError({code:'conflict',message:'Something else plays now.',current:m})
  session??=m?.session
  if(!session)throw new HaloError({code:'not_found',message:'Nothing plays on the PC.'})
  await call('media/command',{session,action,...(value===undefined?{}:{value})})}

 // Gaze stays in this page: nothing here reaches a request
 let look=null,blink=0
 function gaze(g){
  w.clearTimeout(blink)
  const ok=g&&!w.document.hidden&&Number.isFinite(g.x)&&Number.isFinite(g.y)&&(g.confidence??1)>=.3
  const at=ok?{x:g.x*w.innerWidth,y:g.y*w.innerHeight}:null
  if(at)blink=w.setTimeout(()=>gaze(null),STALE)
  if(at?look&&look.x===at.x&&look.y===at.y:!look)return
  look=at;values.set('gaze',at);tell('gaze',at)}

 // The page comes and goes
 let linger=0
 w.document.addEventListener('visibilitychange',()=>{
  w.clearTimeout(linger)
  if(w.document.hidden){gaze(null);linger=w.setTimeout(()=>{if(on&&w.document.hidden){drop();state('paused')}},LINGER)}
  else if(on&&(!run||now()-run.heard>SILENT/2)){tries=0;connect()}}) // a phone that slept may hold a dead connection
 w.addEventListener('pagehide',()=>{gaze(null);if(on){drop();state('paused')}})
 w.addEventListener('pageshow',()=>{if(on&&!run&&!w.document.hidden){tries=0;connect()}})
 w.addEventListener('online',()=>{if(on&&!w.document.hidden){tries=0;connect()}})

 const viewer=Array.from({length:12},()=>Math.floor(w.Math.random()*36).toString(36)).join('')
 const api={version:VERSION,viewer,call,
  get connection(){return link},get:topic=>values.get(topic)??null,
  start({topics}={}){ // topics: only these. Fewer means less work for the PC
   if(topics)wanted=topics
   if(!w.spliceHalo||!w.spliceControl){state('off','Halo is not on for this page.');return api}
   on=true;tries=0;connect();return api},
  stop(){if(on)end('stopped','The page stopped it.')},
  media:command,gaze,
  apps:refresh=>call('apps',refresh?{refresh:true}:{}),icon:id=>call('apps/icon',{id}),
  approve:id=>call('apps/approve',{id}),revoke:id=>call('apps/revoke',{id}),launch:id=>call('apps/launch',{id}),
  focus:id=>call('windows/focus',{id}),stream:id=>call('windows/stream',{id}),unstream:slot=>call('windows/unstream',{slot}),
  // Input goes to this panel only, for whoever sends /mouse with X-Splice-Viewer: SpliceHalo.viewer. slot null lets go.
  select:(slot,hand)=>call('input/select',{viewer,slot,...(hand?{hand}:{})}),
  workspaces:{list:()=>call('workspaces'),get:id=>call('workspaces/get',{id}),save:w=>call('workspaces/save',w),
   delete:id=>call('workspaces/delete',{id}),activate:id=>call('workspaces/activate',{id})},
  shortcuts:set=>call('shortcuts',set?{set}:{}),prefs:set=>call('prefs',set?{set}:{})}
 return api}

if(typeof module!=='undefined'&&module.exports)module.exports={create}
else if(!root.SpliceHalo){root.SpliceHalo=create(root);root.setTimeout(()=>root.SpliceHalo.connection.why==='Not started.'&&root.SpliceHalo.start())}
})(typeof globalThis!=='undefined'?globalThis:this)
