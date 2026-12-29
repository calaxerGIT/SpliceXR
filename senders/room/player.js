;(() => {
 const enable=$('wristEnable'), card=document.createElement('aside')
 enable.hidden=false
 card.hidden=true
 card.id='wristCard'
 card.setAttribute('aria-label','Wrist music player')
 card.innerHTML=`<style>
 #wristCard{position:fixed;z-index:9999;width:min(266px,90vw);box-sizing:border-box;padding:14px;border:1px solid #ffffff42;border-radius:26px;background:linear-gradient(145deg,#474052ec,#151624ef);backdrop-filter:blur(26px);box-shadow:0 14px 48px #0007;color:white;font:14px system-ui;touch-action:manipulation}
 #wristCard[hidden]{display:none}
 #wristCard header{display:flex;gap:12px;align-items:center}
 #wristCard header div{min-width:0}
 #wristCard b,#wristCard small{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
 #wristCard small{color:#d6cde3;margin-top:4px}
 #wristCard i{display:grid;place-items:center;flex:none;width:68px;height:68px;border-radius:16px;background:linear-gradient(35deg,#946fcb,#ecab93) center/cover;font-size:32px}
 #wristCard input{width:100%;accent-color:#edccff;margin:0;height:26px}
 #wristCard footer{display:flex;justify-content:space-evenly;align-items:center}
 #wristCard button{color:white;background:#ffffff12;border:0;border-radius:50%;width:48px;height:48px;font-size:20px}
 #wristCard [data-act=toggle]{background:#f3e3ff;color:#281839}
 #wristCard button.aim{outline:3px solid #fbbe85}
 #wristCard output{display:block;font-size:12px;color:#e4d7ea;margin-bottom:5px}
 </style><header><i>♫</i><div><b>Windows media</b><small></small></div></header>
 <input type="range" aria-label="Seek" disabled><output></output>
 <footer><button data-act="previous" aria-label="Previous">◀◀</button><button data-act="toggle" aria-label="Play or pause">▶</button><button data-act="next" aria-label="Next">▶▶</button></footer>
 <small>Phone volume</small><input type="range" aria-label="Phone volume" max="150">`
 document.body.append(card)
 const get=q=>card.querySelector(q), seek=get('input'), vol=get('input:last-child'), status=get('output')
 let on=false,last=0,timeout,request=null,held=true,until=0,drag=false
 let captured=false,anchor=null
 const pinchRatio=m=>{
  const dist=(a,b)=>Math.hypot(m[a].x-m[b].x,m[a].y-m[b].y)
  return dist(4,8)/Math.max(.01,dist(5,17))
 }
 const time=n=>Math.floor(n/60)+':'+String(Math.floor(n%60)).padStart(2,'0')
 vol.oninput=()=>{$('mine').value=vol.value;$('mine').oninput?.()}
 vol.hidden=!window.spliceSound
 vol.previousElementSibling.hidden=vol.hidden
 seek.onpointerdown=()=>drag=true
 seek.onpointercancel=()=>drag=false
 seek.onchange=()=>{drag=false;send('seek',Number(seek.value))}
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
   if(!drag){seek.disabled=!d.canSeek;seek.max=d.duration||1;seek.value=d.position}
   status.textContent=d.duration?time(d.position)+' / '+time(d.duration):'Live'
  }catch(e){if(request===ctrl){status.textContent=ctrl.signal.aborted?'PC timed out':e.message;seek.disabled=true}}
  finally{clearTimeout(timer);if(request===ctrl)request=null}
 }
 card.querySelectorAll('button').forEach(b=>b.onclick=()=>send(b.dataset.act))
 function close(){
  clearTimeout(timeout);request?.abort();request=null;card.hidden=true;held=true;drag=false
  wristTarget([],0,false)
 }
 enable.onclick=()=>{on=!on;enable.setAttribute('aria-pressed',on);close()
  if(on)hint('Hold a sideways fist in the middle of the camera view.')}
 document.addEventListener('visibilitychange',close)
 window.hideWrist=close
 window.watchFrame=(list,now)=>{
  if(!on||!active||locked||firm||shade||session||WATCH||document.hidden||!wanted){
   if(!card.hidden||on)close()
   return false
  }
  const index=wristTarget(list,now,true)
  const pose=list.some(wristPose)
  if(index===null&&card.hidden&&!pose&&now>=until){
   if(captured&&list.some(m=>pinchRatio(m)<.5))return true
   captured=false
   return false
  }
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
  card.hidden=false
  const clamp=(n,max)=>Math.max(4,Math.min(max-4,n))
  // Ignore small tremors and catch up quickly on larger wrist movements.
  if(first)anchor=p
  const distance=Math.hypot(p.x-anchor.x,p.y-anchor.y)
  const gain=1-Math.exp(-Math.max(0,now-last)/(distance>36?32:115))
  if(distance>3&&!drag){
   anchor.x+=(p.x-anchor.x)*gain
   anchor.y+=(p.y-anchor.y)*gain
  }
  card.style.left=clamp(anchor.x-card.offsetWidth/2,innerWidth-card.offsetWidth)+'px'
  card.style.top=clamp(anchor.y-card.offsetHeight*.75,innerHeight-card.offsetHeight)+'px'
  if(first){vol.value=$('mine').value;send('state')}
  last=now
  const other=list[1-index]
  get('.aim')?.classList.remove('aim')
  if(handed!==2||!other){held=true;return true}
  const gap=pinchRatio(other)
  const q=handCursor(toPage({x:(other[4].x+other[8].x)/2,y:(other[4].y+other[8].y)/2}))
  const button=document.elementFromPoint(q.x,q.y)?.closest('#wristCard button')
  button?.classList.add('aim')
  if(gap>.55)held=false
  if(gap<.32&&!held){held=true;button?.click()}
  return true
 }
 setInterval(()=>{if(!card.hidden)send('state')},1800)
})()
