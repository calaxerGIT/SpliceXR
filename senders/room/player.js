;(() => {
 const enable=$('wristEnable'), card=document.createElement('aside'), ring=document.createElement('div')
 enable.hidden=false
 card.hidden=ring.hidden=true
 card.id='wristCard'
 ring.id='wristRing'
 ring.setAttribute('aria-hidden','true')
 card.setAttribute('aria-label','Wrist music player')
 card.innerHTML=`<style>
 #wristCard{position:fixed;z-index:9999;width:min(280px,90vw);box-sizing:border-box;overflow:hidden;color:white;font:14px system-ui;touch-action:pan-y;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none}
 #wristCard [hidden],#wristCard[hidden],#wristRing[hidden]{display:none}
 #wristCard .pane{box-sizing:border-box;max-height:min(420px,86vh);max-height:min(420px,86svh);padding:14px;overflow:hidden auto;overscroll-behavior:contain;overflow-anchor:none;scrollbar-width:none;touch-action:pan-y}
 /* no card behind them: each thing floats on its own dark glass */
 #wristCard :is(header,.seek,.row,h3,.note:not(:empty)){background:#071220f7;box-shadow:0 0 0 5px #071220f7;border-radius:14px}
 #wristCard .pane::-webkit-scrollbar{display:none}
 #wristCard .pane.more{-webkit-mask:linear-gradient(#000 calc(100% - 40px),#0003);mask:linear-gradient(#000 calc(100% - 40px),#0003)}
 #wristCard header{padding:0;display:flex;gap:12px;align-items:center}
 #wristCard header div{min-width:0}
 #wristCard b,#wristCard small{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
 #wristCard small{color:#b9dcea;margin-top:4px}
 #wristCard i{display:grid;place-items:center;flex:none;width:68px;height:68px;border-radius:16px;background:linear-gradient(35deg,#17507c,#ff9a42) center/cover;font-size:32px}
 #wristCard .slide{display:grid;grid-template-columns:1fr auto;align-content:center;gap:0 8px;min-width:0;min-height:46px;border-radius:12px;touch-action:pan-y}
 #wristCard .slide input{grid-column:1/-1;width:100%;accent-color:#7fdcf7;margin:0;height:24px;pointer-events:none}
 #wristCard .slide span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
 #wristCard .slide output{font-size:12px;line-height:18px;color:#c0d9e8;font-variant-numeric:tabular-nums}
 #wristCard .quiet output{color:#ffb4b4}
 #wristCard .seek{margin-top:15px}
 #wristCard .seek input{grid-row:1}
 #wristCard .seek output{grid-column:1/-1}
 #wristCard footer{display:flex;justify-content:space-evenly;align-items:center;margin:12px 0}
 #wristCard button{color:white;background:#0d2238f0;border:0;border-radius:50%;width:48px;height:48px;font-size:20px;flex:none}
 #wristCard [data-act=toggle]{background:#c9f1ff;color:#07182c}
 #wristCard .row{display:grid;grid-template-columns:minmax(0,1fr) 44px;gap:10px;align-items:center;min-height:50px;flex:none}
 #wristCard .row button{display:grid;place-items:center;width:44px;height:44px;padding:0}
 #wristCard .quiet button{background:#8c3448}
 #wristCard .aim{outline:3px solid #fbbe85;outline-offset:1px}
 #wristCard .held{background:#fbbe8526}
 #wristCard .row+.row{margin-top:12px}
 #wristCard h3{margin:16px 0 12px;font:600 12px system-ui;color:#b9dcea}
 #wristCard .note{white-space:normal}
 #wristRing{position:fixed;z-index:10000;left:0;top:0;width:34px;height:34px;margin:-17px 0 0 -17px;box-sizing:border-box;border:3px solid #fff;border-radius:50%;background:#ffffff1f;box-shadow:0 0 0 2px #0c1420,inset 0 0 0 1px #0c1420;pointer-events:none}
 #wristRing.shut{width:24px;height:24px;margin:-12px 0 0 -12px;border-color:#0c1420;background:#66e3cb;box-shadow:0 0 0 2px #fff}
 </style><div class="pane"><header><i>♫</i><div><b>Windows media</b><small></small></div></header>
 <div class="slide seek"><input type="range" aria-label="Seek" disabled><output class="status"></output></div>
 <footer><button data-act="previous" aria-label="Previous">◀◀</button><button data-act="toggle" aria-label="Play or pause">▶</button><button data-act="next" aria-label="Next">▶▶</button></footer>
 <div class="row phone"><div class="slide"><span>Phone volume</span><output></output><input type="range" aria-label="Phone volume" max="150"></div></div>
 <section aria-label="PC volume" hidden><div class="list"></div><small class="note" role="status"></small></section></div>`
 document.body.append(card,ring)
 const get=q=>card.querySelector(q), pane=get('.pane'), seek=get('.seek input'), vol=get('.phone input'), status=get('.status')
 const mixer=get('section'), list=get('.list'), note=get('.note')
 let on=false,last=0,timeout,request=null,until=0
 let captured=false,anchor=null
 const apart=(m,a,b)=>Math.hypot(m[a].x-m[b].x,m[a].y-m[b].y)
 const pinchRatio=m=>apart(m,4,8)/Math.max(.01,apart(m,5,17))
 const shut=list=>list.some(m=>pinchRatio(m)<Math.min(.5,HAND.open+.02))
 const time=n=>Math.floor(n/60)+':'+String(Math.floor(n%60)).padStart(2,'0')

 // Every slider is changed here: by finger, by the other hand, and by VoiceOver or keys through the input itself.
 // set(value) while it moves. done(kept) at the end, where kept is false when the hand or the finger was lost.
 const slides=new Map()
 function slider(el,set,done){
  const input=el.querySelector('input'),c={input,set,done}
  slides.set(el,c)
  input.oninput=()=>set(Number(input.value))
  input.onchange=()=>done(true)
 }
 function percent(input,muted){
  input.closest('.slide').querySelector('output').textContent=input.value+'%'
  input.setAttribute('aria-valuetext',input.value+' percent'+(muted?', muted':''))
 }
 slider(get('.seek'),v=>{status.textContent=time(v)+' / '+time(seek.max)},kept=>kept?send('seek',Number(seek.value)):send('state'))
 slider(get('.phone .slide'),v=>{$('mine').value=v;$('mine').oninput?.();percent(vol)},()=>{})
 get('.phone').hidden=!window.spliceSound

 // One hold at a time, by a finger on a slider or by the free hand anywhere on the card. Only movement counts,
 // so a slider never jumps to where a pinch lands. Moving up or down scrolls instead.
 let hold=null,fingersOn=0
 function begin(by,el,p,slop){
  end(false)
  hold={by,el,slop,kind:'',from:p}
 }
 function follow(p){
  const s=hold
  if(!s.kind){
   const dx=Math.abs(p.x-s.from.x),dy=Math.abs(p.y-s.from.y)
   if(Math.hypot(dx,dy)<=s.slop)return
   s.kind=slides.has(s.el)&&dx>=dy?'slide':s.by==='hand'?'scroll':'none' // a finger scrolls by itself
   s.from=p
   if(s.kind==='slide'){s.value=Number(slides.get(s.el).input.value);s.el.classList.add('held')}
   return
  }
  if(s.kind==='slide'){
   const {input,set}=slides.get(s.el),low=Number(input.min||0),high=Number(input.max||100)
   s.value=Math.max(low,Math.min(high,s.value+(p.x-s.from.x)/Math.max(60,input.offsetWidth)*(high-low)))
   const was=input.value
   input.value=s.value
   if(input.value!==was)set(Number(input.value))
  }else if(s.kind==='scroll')pane.scrollTop-=p.y-s.from.y
  s.from=p
 }
 function end(kept){
  const s=hold
  hold=null
  if(!s)return
  s.el?.classList.remove('held')
  if(s.kind==='slide')slides.get(s.el)?.done(kept)
  else if(!s.kind&&kept&&s.el?.matches('button')&&s.el.isConnected&&!s.el.disabled)s.el.click()
 }
 const usable=n=>n?.matches('button')?!n.disabled:slides.has(n)&&!slides.get(n).input.disabled
 const control=n=>{const c=n?.closest('#wristCard button,#wristCard .slide');return usable(c)?c:null}
 const at=e=>({x:e.clientX,y:e.clientY})
 card.addEventListener('pointerdown',e=>{
  const el=control(e.target)
  if(!e.isPrimary||e.button||!slides.has(el))return
  begin('touch',el,at(e),8)
  hold.id=e.pointerId
  el.setPointerCapture?.(e.pointerId)
 })
 card.addEventListener('pointermove',e=>{if(hold?.by==='touch'&&hold.id===e.pointerId)follow(at(e))})
 for(const n of ['pointerup','pointercancel','lostpointercapture'])card.addEventListener(n,e=>{if(hold?.by==='touch'&&hold.id===e.pointerId)end(n==='pointerup')})
 for(const n of ['touchstart','touchend','touchcancel'])card.addEventListener(n,e=>{fingersOn=e.targetTouches.length},{passive:true})
 const fade=()=>pane.classList.toggle('more',pane.scrollHeight-pane.clientHeight-pane.scrollTop>6)
 pane.addEventListener('scroll',fade,{passive:true})

 // The PC's own volume mixer: the whole PC, the programs with an open window, then other sound.
 const rows=new Map(),heads={}
 let looking=null,refused=false,failed=0,kept=0
 const post=async(body,signal)=>{
  const r=await fetch('/mixer',{method:'POST',cache:'no-store',redirect:'error',signal,keepalive:!body.get,
   headers:{'Content-Type':'application/json','X-Splice-Control':window.spliceControl},body:JSON.stringify(body)})
  const a=await r.json().catch(()=>({}))
  if(!r.ok){const x=Error(a.why||'The PC did not answer');x.refused=r.status===403;throw x}
  return a
 }
 function row(id,name){
  const e=document.createElement('div'),w={e,id,next:null,busy:false,since:-1e9,muted:false}
  e.className='row'
  e.innerHTML='<div class="slide"><span></span><output></output><input type="range" min="0" max="100"></div><button></button>'
  w.input=e.querySelector('input');w.button=e.querySelector('button');w.label=e.querySelector('span')
  w.name=name
  w.input.setAttribute('aria-label',name+' volume')
  slider(e.firstChild,v=>{percent(w.input,w.muted);change(w,{volume:v/100})},()=>{})
  w.button.onclick=()=>{paint(w,w.muted=!w.muted);change(w,{muted:w.muted})}
  rows.set(id,w)
  return w
 }
 function paint(w){
  w.e.classList.toggle('quiet',w.muted)
  face(w.button,w.muted?'mute':'sound')
  w.button.setAttribute('aria-label',(w.muted?'Unmute ':'Mute ')+w.name)
  percent(w.input,w.muted)
 }
 // One request at a time for each program, at most about ten a second, always the newest value and always the last one.
 async function change(w,what){
  w.next={...w.next,...what};w.asked=performance.now()
  if(w.busy)return
  w.busy=true
  while(w.next){
   const body={id:w.id,...w.next}
   w.next=null
   if(performance.now()-w.asked>2500)break // the PC was away. Do not surprise anybody later
   try{await post(body,AbortSignal.timeout(4000));note.textContent=''}
   catch(x){note.textContent=x.name==='TimeoutError'||x.name==='TypeError'?'The PC did not answer.':x.message}
   if(!card.hidden)await new Promise(f=>setTimeout(f,90))
  }
  w.busy=false;w.since=performance.now()
 }
 function forget(){
  if(!card.hidden&&!mixer.hidden)kept=pane.scrollTop
  looking?.abort();looking=null;mixer.hidden=true;fade()
 }
 async function look(){
  if(card.hidden||looking||refused||!window.spliceSound)return
  const mine=looking=new AbortController(),began=performance.now(),timer=setTimeout(()=>mine.abort(),4000)
  try{
   const a=await post({get:true},mine.signal)
   if(looking!==mine)return
   if(typeof a.pc?.volume!=='number'||!Array.isArray(a.apps))throw Error('No mixer')
   failed=0
   if(!hold&&!fingersOn)arrange(a,began) // nothing moves under a finger or a pinch
  }catch(x){
   if(looking!==mine)return
   refused=!!x.refused
   if(refused||++failed>1||mixer.hidden)forget()
  }finally{clearTimeout(timer);if(looking===mine)looking=null}
 }
 function head(name){
  if(!heads[name]){heads[name]=document.createElement('h3');heads[name].textContent=name}
  return heads[name]
 }
 function arrange(a,began){
  // Older senders and a PC that cannot tell do not say which programs have a window.
  const known=a.apps.some(x=>'windows' in x),open=a.apps.filter(x=>x.windows>0),rest=a.apps.filter(x=>!(x.windows>0))
  const place=x=>{
   const w=rows.get(x.id)||row(x.id,x.name)
   w.label.textContent=x.name+(x.windows>1?' · '+x.windows+' windows':'')
   if(!w.busy&&began>w.since){w.input.value=Math.round(x.volume*100);w.muted=!!x.muted;paint(w)}
   return w.e
  }
  const want=[head('PC volume'),place({...a.pc,id:'pc',name:'Whole PC'}),...open.map(place)]
  if(rest.length)want.push(head(known?'Other sound':'Programs'),...rest.map(place))
  // Keep the row under the ring, or else the first one on view, where it is when a row above it comes or goes.
  const top=pane.getBoundingClientRect().top,aimed=free?.over?.parentNode
  const first=mixer.hidden?null:want.includes(aimed)?aimed:[...list.children].find(e=>want.includes(e)&&e.getBoundingClientRect().bottom>top)
  const was=first?.getBoundingClientRect().top
  for(const e of [...list.children])if(!want.includes(e))e.remove()
  want.forEach((e,i)=>{if(list.children[i]!==e)list.insertBefore(e,list.children[i]||null)})
  for(const [id,w] of rows)if(!w.e.isConnected&&!w.busy){rows.delete(id);slides.delete(w.e.firstChild)}
  if(mixer.hidden){mixer.hidden=false;note.textContent='';if(!pane.scrollTop)pane.scrollTop=kept}
  else if(first&&pane.scrollTop>0)pane.scrollTop+=first.getBoundingClientRect().top-was
  fade()
 }

 async function send(action,position){
  if(card.hidden||!on||locked||shade||document.hidden)return
  if(request){if(action==='state'||request.command)return;request.abort()}
  const ctrl=new AbortController()
  request=ctrl;ctrl.command=action!=='state'
  const timer=setTimeout(()=>ctrl.abort(),5000)
  try{
   const r=await fetch('/music',{method:'POST',cache:'no-store',redirect:'error',signal:ctrl.signal,
    headers:{'Content-Type':'application/json','X-Splice-Control':window.spliceControl},body:JSON.stringify({action,position})})
   const d=await r.json()
   if(request!==ctrl)return
   if(!r.ok||d.error)throw Error(d.error||'Reconnect to the PC')
   get('b').textContent=d.title||'Windows media'
   get('small').textContent=d.artist||d.source
   const art=get('i')
   art.style.backgroundImage=d.art?'url("'+d.art+'")':''
   art.textContent=d.art?'':'♫'
   get('[data-act=toggle]').textContent=d.playing?'Ⅱ':'▶'
   if(hold?.el!==seek.parentNode){
    seek.disabled=!d.canSeek;seek.max=d.duration||1;seek.value=d.position
    status.textContent=d.duration?time(d.position)+' / '+time(d.duration):'Live'
    seek.setAttribute('aria-valuetext',status.textContent)
   }
  }catch(e){if(request===ctrl){status.textContent=ctrl.signal.aborted?'PC timed out':e.message;seek.disabled=true}}
  finally{clearTimeout(timer);if(request===ctrl)request=null}
 }
 card.querySelectorAll('[data-act]').forEach(b=>b.onclick=()=>send(b.dataset.act))

 // The free hand. Its ring uses the same filter and reach as the other hand pointers, but only the movement counts,
 // as on a trackpad. So the ring stays on the card while the hand is wherever the wrist does not cover it.
 let free=null,mode=0,spot=null // spot: the ring's place on the card, kept for a hand that is covered for a moment
 const shape=()=>$('cam').videoWidth/$('cam').videoHeight||1
 const palm=m=>{const k=shape();return {x:(m[0].x+m[9].x)/2*k,y:(m[0].y+m[9].y)/2}}
 const between=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y)
 let wristAt=null
 const flat=m=>{const k=shape();return m.map(p=>({x:p.x*k,y:p.y,z:(p.z||0)*k}))}
 const gapOf=q=>far(q[4],q[8])/Math.max(far(q[0],q[9])*.6,far(q[5],q[17]),.01) // as readHands measures it
 // Moves the ring by what the hand moved. h.go is the same without the card's edges, so a drag may go on past them.
 function steer(h,p,slip){
  const b=card.getBoundingClientRect(),keep=(v,size)=>Math.max(4,Math.min(size-4,v)),over=p.x>b.left&&p.x<b.right&&p.y>b.top&&p.y<b.bottom
  const step=h.last&&!slip?{x:p.x-h.last.x,y:p.y-h.last.y}:{x:0,y:0}
  if(!h.last&&!(spot&&h.at-spot.at<1500))spot=over?{x:p.x-b.left,y:p.y-b.top}:{x:b.width/2,y:b.height/2}
  h.last=p
  spot={x:keep(spot.x+step.x,b.width),y:keep(spot.y+step.y,b.height),at:h.at}
  const q={x:b.left+spot.x,y:b.top+spot.y}
  h.go=h.pin?{x:h.go.x+step.x,y:h.go.y+step.y}:q
  return q
 }
 function lose(){
  if(hold?.by==='hand')end(false)
  free=null;ring.hidden=true
  get('.aim')?.classList.remove('aim')
 }
 // While the card is open, a hand keeps its part by where it was, whatever order the tracker lists them in.
 // Returns the free hand, or null. The wrist can then never be picked from it.
 function other(list,now){
  if(!wristAt||!list.length)return null
  const near=free&&now-free.at<=HAND.lost,cost=(w,f)=>between(palm(w),wristAt)+(near?between(palm(f),free.palm):0)
  if(list.length>1)return cost(list[0],list[1])<=cost(list[1],list[0])?list[1]:list[0]
  return near&&between(palm(list[0]),free.palm)<between(palm(list[0]),wristAt)?list[0]:null
 }
 function pointer(m,now){
  if(free&&now-free.at>HAND.lost)lose()
  if(!m)return
  const q=flat(m),gap=gapOf(q)
  // In 1h the hand that holds the phone often shows at the edge, and must not count.
  if(!free&&handed===1&&Math.min(m[9].x,1-m[9].x,m[9].y,1-m[9].y)<.08)return
  const mid={x:(m[4].x+m[8].x)/2,y:(m[4].y+m[8].y)/2},tip=toPage(mid),h=free||={pin:false,ready:false,at:now,tip}
  const dt=now-h.at
  // Out of the picture the tracker only guesses, and a leap is a slip of the tracker. Go on from there without the leap.
  const slip=dt>120||between(tip,h.tip)>(h.pin?1.8:4)*Math.max(16,dt)||Math.min(mid.x,mid.y)<-.01||Math.max(mid.x,mid.y)>1.01
  if(slip)h.fx=h.fy=null
  h.fx=euro(h.fx,tip.x,now);h.fy=euro(h.fy,tip.y,now)
  h.tip=tip;h.at=now;h.palm=palm(m);h.physical={x:h.fx.pos,y:h.fy.pos}
  const p=steer(h,handCursor(h.physical),slip)
  Object.assign(h,p)
  const fake=hidden(h,q,m,gap,now)
  if(gap>HAND.clear)h.ready=true
  if(!h.pin&&(gap>HAND.clear||!h.aimed||between(p,h.aimed)>14)){ // what was lit when the fingers began to close is what they press
   h.aimed=p
   h.over=control(document.elementFromPoint(p.x,p.y))
  }
  const mine=()=>hold?.by==='hand'
  if(!h.pin&&gap<HAND.close&&!fake&&h.ready){
   h.pin=true;h.ready=false;h.t0=now;h.before=null
   if(!hold&&!fingersOn)begin('hand',h.over,p,14)
  }else if(h.pin&&gap>HAND.open){
   h.pin=false
   if(mine())end(!slip&&now-h.t0>=HAND.glimpse)
  }else if(mine()){
   if(slip&&!hold.kind)hold.kind='none'
   if(slip||gap>HAND.open-.08){hold.from=h.go;h.before=null} // letting go moves the fingers too
   else{
    // A move counts once two pictures agree, so a last wrong one before the hand is lost changes nothing.
    const o=hold.from,g=h.go,b=h.before||o,agree=(a,b,o)=>(a-o)*(b-o)<=0?o:Math.abs(a-o)<Math.abs(b-o)?a:b
    follow({x:agree(g.x,b.x,o.x),y:agree(g.y,b.y,o.y)});h.before=g
   }
  }
  ring.hidden=false
  ring.classList.toggle('shut',h.pin)
  ring.style.transform=`translate(${p.x}px,${p.y}px)`
  const lit=h.pin?mine()&&hold.kind!=='scroll'&&hold.kind!=='none'?hold.el:null:h.over
  get('.aim')?.classList.remove('aim')
  if(lit?.isConnected)lit.classList.add('aim')
 }

 function close(){
  clearTimeout(timeout);lose();end(false);forget()
  request?.abort();request=null;card.hidden=true;fingersOn=0;wristAt=spot=null
  wristTarget([],0,false)
 }
 enable.onclick=()=>{on=!on;enable.setAttribute('aria-pressed',on);close()
  if(on)hint('Hold a sideways fist in the middle of the camera view.')}
 document.addEventListener('visibilitychange',close)
 window.hideWrist=close
 // A pinch held for a while can look like a fist for a moment. It keeps what it holds until the player really opens.
 // A pinch that closed just before is the fist itself closing, and opening the fingers must not click, so both still stop at once.
 const holding=list=>list.filter(wristPose).every(m=>{
  const root=toPage(m[9]),h=seen.find(h=>h.pin&&between(h.root,root)<160)
  return h&&h.at-h.t0>=400&&gapOf(flat(m))<HAND.open
 })
 window.watchFrame=(list,now)=>{
  if(!on||!active||locked||firm||shade||session||WATCH||document.hidden||!wanted){
   if(!card.hidden||on)close()
   // Switched off in the middle of a pinch: that hand has to open first here too.
   if(!on&&captured&&active&&!locked&&!firm&&!shade&&!session&&shut(list))return true
   if(!on)captured=false
   return false
  }
  if(mode!==handed){mode=handed;lose()}
  // The tracker sometimes finds the same hand two times. The second one is no cursor.
  const double=list.length>1&&twice(list[0],list[1],shape())
  let spare=card.hidden||double?null:other(list,now)
  const index=wristTarget(spare?list.map(m=>m===spare?[]:m):list,now,true)
  const pose=list.some(wristPose)
  if(index===null&&card.hidden&&!pose&&now>=until){
   if(captured&&shut(list))return true
   captured=false
   return false
  }
  if(index===null&&card.hidden&&!captured&&pose&&holding(list))return false
  captured=true
  if(seen.length){seen.forEach(dropMouse);seen=[];two=null;busy=false;show()}
  if(index===null){
   if(!card.hidden&&now-last>260)close()
   if(pose)until=now+220
   return true
  }
  until=now+460
  clearTimeout(timeout);timeout=setTimeout(close,650)
  const m=list[index],p=toPage(m[0]),first=card.hidden
  if(first&&!double)spare=list[1-index]
  wristAt=palm(m)
  card.hidden=false
  if(first){vol.value=$('mine').value;percent(vol);refused=false;failed=0;send('state');look()}
  // Ignore small tremors and catch up quickly on larger wrist movements. Hold still while something is held.
  if(first)anchor=p
  const distance=between(p,anchor)
  const gain=1-Math.exp(-Math.max(0,now-last)/(distance>36?32:115))
  if(first||!hold&&!fingersOn){
   if(distance>(free?18:3)){ // calmer while the other hand aims at it
    anchor.x+=(p.x-anchor.x)*gain
    anchor.y+=(p.y-anchor.y)*gain
   }
   const clamp=(n,max)=>Math.max(4,Math.min(max-4,n))
   card.style.left=clamp(anchor.x-card.offsetWidth/2,innerWidth-card.offsetWidth)+'px'
   card.style.top=clamp(anchor.y-card.offsetHeight*.75,innerHeight-card.offsetHeight)+'px'
  }
  last=now
  pointer(spare,now)
  return true
 }
 setInterval(()=>{if(!card.hidden){send('state');look()}},1800)
})()
