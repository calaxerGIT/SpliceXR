// The page's side of POST /halo/v1/<route>. One live connection, no automatic repeats of commands.
// Halo.link.state[topic] is the newest value the PC sent. Without a PC it stays empty and Halo shows its demo.
window.Halo={pages:{},fx:null,link:(()=>{
 const TOPICS=['workspaces','shortcuts','prefs','consent','ai','input','streams','health','devices','windows','media']
 const viewer=Array.from(crypto.getRandomValues(new Uint8Array(8)),n=>n.toString(16).padStart(2,'0')).join('') // so a new stream takes the place of this page's old one
 const listeners=new Map(),state={},offered=!!window.spliceHalo&&!!window.spliceControl&&!window.spliceWatch
 let status=offered?'connecting':'demo',can={},boot=null,running=null,retry=0,timer,ahead=Infinity
 const emit=(topic,value)=>{for(const f of listeners.get(topic)||[])try{f(value)}catch(e){console.error(e)}}
 const on=(topic,f)=>{if(!listeners.has(topic))listeners.set(topic,new Set());listeners.get(topic).add(f);return()=>listeners.get(topic).delete(f)}
 function become(now){if(now===status)return;status=now;emit('status',now)}
 const post=(route,body,signal)=>fetch('/halo/v1/'+route,{method:'POST',redirect:'error',cache:'no-store',signal,
  headers:{'Content-Type':'application/json','X-Splice-Control':window.spliceControl},body:JSON.stringify(body)})
 function trouble(e){const x=Error(e?.message||'The PC did not answer.');x.code=e?.code||'offline';x.retry=!!e?.retry;x.more=e;return x}
 // The PC's clock, in ms. It may differ from this phone's. The message that came quickest says by how much.
 const now=()=>Date.now()-(ahead<Infinity?ahead:0)
 // Resolves to the data, or throws an Error with a code. It never tries twice: a command could then happen twice.
 async function call(route,body={}){
  if(!offered)throw trouble({code:'demo',message:'No PC is connected.'})
  let r,a
  try{r=await post(route,body,AbortSignal.timeout(6000));a=await r.json()}catch{throw trouble()}
  if(!a?.ok)throw trouble(a?.error)
  return a.data
 }
 async function listen(){
  if(!offered||running||document.hidden||status==='refused')return
  const me=running=new AbortController();let dog
  const alive=()=>{clearTimeout(dog);dog=setTimeout(()=>me.abort(),12000)} // the PC sends a beat each 5 s
  try{
   alive()
   const hello=await(await post('hello',{},me.signal)).json()
   if(!hello.ok){if(['forbidden','not_paired'].includes(hello.error?.code))become('refused');throw trouble(hello.error)}
   can=hello.data.can
   const r=await post('events',{topics:TOPICS.filter(t=>hello.data.topics.includes(t)),viewer},me.signal)
   if(!r.ok)throw trouble((await r.json()).error)
   const reader=r.body.getReader(),text=new TextDecoder();let rest=''
   for(;;){
    const {value,done}=await reader.read();if(done)break
    alive();const lines=(rest+text.decode(value,{stream:true})).split('\n');rest=lines.pop()
    for(const line of lines){
     const m=JSON.parse(line)
     if(m.topic==='beat')continue
     if(m.topic==='hello'){ahead=Infinity;if(boot!==m.boot)for(const k in state)delete state[k];boot=m.boot;retry=0;become('live');continue}
     ahead=Math.min(ahead,Date.now()-m.at)
     state[m.topic]=m.data;emit(m.topic,m.data)
    }
   }
  }catch{}
  finally{
   clearTimeout(dog);me.abort();if(running===me)running=null
   if(status!=='refused'){become('connecting');clearTimeout(timer)
    if(!document.hidden)timer=setTimeout(listen,Math.min(15000,1000*2**retry++))}
  }
 }
 document.addEventListener('visibilitychange',()=>{clearTimeout(timer);if(document.hidden)running?.abort();else{retry=0;listen()}})
 setTimeout(listen,0)
 return {on,call,now,state,get status(){return status},get live(){return status==='live'},get demo(){return !offered},
  can:part=>status==='live'&&!!can[part]?.available,why:part=>can[part]?.why||null}
})()}
