// A channel for link.js that needs no account: both devices open the same link and meet at public MQTT relays.
// The code in the link is never sent. It gives the topic's name and the key, so a relay only sees sealed bytes.
// Every relay in the list is used at once: one that is down costs nothing, and what arrives twice is dropped.
const RELAYS=['wss://broker.emqx.io:8084/mqtt','wss://broker.hivemq.com:8884/mqtt','wss://test.mosquitto.org:8081/mqtt','wss://mqtt.eclipseprojects.io:443/mqtt']
const GONE=8000, AGAIN=2000, utf=new TextEncoder(), text=new TextDecoder()

export const code=()=>btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(16)))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=/g,'')
export const isCode=s=>/^[\w-]{22}$/.test(s)

const join=parts=>{ const all=new Uint8Array(parts.reduce((n,p)=>n+p.length,0)); let at=0; for (const p of parts) { all.set(p,at); at+=p.length } return all }
const string=s=>{ const b=utf.encode(s); return join([[b.length>>8,b.length&255],b]) }
function packet(head,...parts) {
  const body=join(parts), size=[]
  let n=body.length
  do { size.push(n%128 | (n>127 ? 128 : 0)); n=Math.floor(n/128) } while (n)
  return join([[head],size,body])
}

/** One relay, MQTT 3.1.1 without receipts. Connects again by itself. */
function relay(url,topic,{heard,state}) {
  let ws, up=false, closed=false, wait=1000, retry=0, beat=0, alive=0
  function open() {
    clearTimeout(retry)
    if (closed) return
    let rest=new Uint8Array(0)
    const mine=ws=new WebSocket(url,'mqtt')
    ws.binaryType='arraybuffer'
    alive=Date.now()
    const slow=setTimeout(()=>{ if (!up) mine.close() },10000)
    ws.onopen=()=>mine.send(packet(0x10,string('MQTT'),[4,2,0,60],string('sky'+code().slice(0,18))))
    ws.onmessage=({data})=>{
      alive=Date.now()
      rest=join([rest,new Uint8Array(data)])
      for (;;) {
        let size=0, by=1, at=1, b
        do { if (at>=rest.length) return; b=rest[at++]; size+=(b&127)*by; by*=128 } while (b&128 && at<5)
        if (rest.length<at+size) return
        const kind=rest[0]>>4, body=rest.slice(at,at+size)
        rest=rest.slice(at+size)
        if (kind===2 && body[1]===0) mine.send(packet(0x82,[0,1],string(topic),[0]))
        if (kind===9) { up=true; wait=1000; state() }
        if (kind===3) heard(body.slice(2+(body[0]<<8 | body[1])))
      }
    }
    ws.onclose=()=>{
      clearTimeout(slow)
      if (mine!==ws) return
      up=false
      state()
      retry=setTimeout(open,wait)
      wait=Math.min(wait*2,15000)
    }
  }
  beat=setInterval(()=>{ if (up) { if (Date.now()-alive>45000) ws.close(); else ws.send(packet(0xc0)) } },20000)
  open()
  return {
    get up(){return up},
    send(bytes) { if (up && ws.readyState===1 && ws.bufferedAmount<60000) ws.send(packet(0x30,string(topic),bytes)) },
    wake() { if (!up) { wait=1000; const old=ws; ws=null; old?.close(); open() } },
    close() { closed=true; clearTimeout(retry); clearInterval(beat); ws?.close() }
  }
}

/** channel for link(): {presence, onPeers}, with connected() and close(). changed is called when the connection comes or goes. */
export async function meet(secret,{relays=RELAYS,changed=()=>{}} = {}) {
  const hash=async s=>new Uint8Array(await crypto.subtle.digest('SHA-256',utf.encode(s)))
  const topic='splice-sky/'+[...(await hash('topic '+secret)).slice(0,16)].map(b=>b.toString(16).padStart(2,'0')).join('')
  const key=await crypto.subtle.importKey('raw',await hash('key '+secret),'AES-GCM',false,['encrypt','decrypt'])
  const me=code(), others=new Map(), fns=new Set()
  let mine={}, n=0
  const tell=()=>{ const peers=[...others].map(([peer,o])=>({peer,sameTab:false,presence:o.presence})); fns.forEach(f=>f({peers})) }
  async function send() {
    const iv=crypto.getRandomValues(new Uint8Array(12))
    const sealed=new Uint8Array(await crypto.subtle.encrypt({name:'AES-GCM',iv},key,utf.encode(JSON.stringify({p:me,n:++n,d:mine}))))
    const bytes=join([iv,sealed])
    lines.forEach(l=>l.send(bytes))
  }
  async function heard(bytes) {
    let m
    try { m=JSON.parse(text.decode(await crypto.subtle.decrypt({name:'AES-GCM',iv:bytes.slice(0,12)},key,bytes.slice(12)))) } catch { return }      // not from someone with the link
    if (typeof m?.p!=='string' || m.p===me || !Number.isSafeInteger(m.n) || !m.d || typeof m.d!=='object') return
    const was=others.get(m.p)
    if (was && was.n>=m.n) return
    const same=was && JSON.stringify(was.presence)===JSON.stringify(m.d)
    others.set(m.p,{n:m.n,presence:m.d,at:Date.now()})
    if (!was) send()                           // the newcomer hears about this side at once
    if (!same) tell()
  }
  let was=false
  const state=()=>{ const now=lines.some(l=>l.up); if (now) send(); if (now!==was) { was=now; changed(now) } }
  const lines=[]
  relays.forEach(url=>lines.push(relay(url,topic,{heard,state})))
  const timer=setInterval(()=>{
    send()
    let left=false
    for (const [p,o] of others) if (Date.now()-o.at>GONE) { others.delete(p); left=true }
    if (left) tell()
  },AGAIN)
  const wake=()=>{ if (document.visibilityState==='visible') lines.forEach(l=>l.wake()) }
  document.addEventListener('visibilitychange',wake)
  return {
    presence(patch) { mine={...mine,...patch}; return send() },
    onPeers(f) { fns.add(f); setTimeout(tell); return ()=>fns.delete(f) },
    connected:()=>was,
    close() { clearInterval(timer); document.removeEventListener('visibilitychange',wake); lines.forEach(l=>l.close()) }
  }
}
