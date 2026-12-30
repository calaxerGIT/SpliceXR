// Halo's Music and Spaces pages, drawn from what the PC says. Without a PC they return false, and the room draws its demo.
// Halo.kit holds what halo-agent.js needs too. Names from the room, such as S or action, are used inside functions only:
// this file runs before they exist.
{
const link=Halo.link
const css=(text)=>{const s=document.createElement('style');s.textContent=text;document.body.append(s)}
css(`
#appTree #halo article.hp.hp{display:flex;flex-direction:column;align-items:stretch;justify-content:center;gap:5px;flex-wrap:nowrap;height:auto;min-height:0;width:min(680px,100%);margin:0 auto;padding:2px 0 7px;background:none;perspective:none}
#appTree #halo article.hp.hp:is(:before,:after){display:none}
#appTree #halo .hp.hp button,#floatHalo .hp-music button{display:flex;align-items:center;justify-content:center;gap:6px;transform:none;margin:0;min-height:40px;min-width:42px;width:auto;padding:4px 10px;font:13px/1.2 system-ui}
#appTree #halo .hp.still button{animation:none}
#appTree #halo .hp.hp div,#floatHalo .hp-music div{padding:0;background:none;border-radius:0}
:is(.hp,.hp-music) button svg{width:17px;height:17px;flex:none}
#appTree #halo .hp.hp button[aria-disabled=true],#floatHalo .hp-music button[aria-disabled=true]{color:#7f98a6;border-color:#6fb7da2b;box-shadow:none;cursor:default}
:is(.hp,.hp-music) button[aria-disabled=true] svg{opacity:.4}
#appTree #halo .hp.hp button[aria-busy=true],#floatHalo .hp-music button[aria-busy=true]{border-color:#72e8fa;opacity:.75}
#appTree #halo .hp.hp button.hot:not([aria-disabled=true]){border-color:#ffb373;color:#ffd0a5}
#appTree #halo .hp.hp button.go:not([aria-disabled=true]){border-color:#72e8fa;color:#c9f8ff}
:is(.hp,.hp-music) [hidden]{display:none!important}
.hp-row{display:flex;align-items:center;justify-content:center;gap:5px;flex-wrap:wrap}
.hp-tag{color:#8fc7d3;font-size:11px;letter-spacing:.4px}
.hp :is(.hp-say,.hp-tag):not(:empty){align-self:center;padding:0 10px!important;border-radius:9px!important;background:#040a12d9!important}
.hp-say{min-height:17px;font:12px/17px system-ui;color:#ffb373;overflow-wrap:anywhere}
.hp-list{display:flex;gap:5px;justify-content:center;min-width:0}
#appTree #halo .hp.hp .hp-list button{max-width:148px;flex-direction:column;gap:1px}
#appTree .hp .hp-list span{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hp-list small{max-width:100%;overflow:hidden;text-overflow:ellipsis;font-size:10px;color:#8fc7d3;white-space:nowrap}
#halo .hp input{width:132px;height:40px;padding:0 10px;font:16px system-ui;color:#e4f6ff;background:#050d13;border:1px solid #72e8fa66;border-radius:11px;-webkit-user-select:text;user-select:text;touch-action:auto}
.hp-music{display:flex;flex-direction:column;gap:5px;min-width:0}
.hp-main{display:grid;grid-template-columns:84px minmax(0,1fr) auto;gap:14px;align-items:center;text-align:left;width:min(430px,100%);margin:0 auto}
.hp-art{position:relative;width:84px;height:84px;border-radius:13px!important;overflow:hidden;border:1px solid #72e8fa55;background:radial-gradient(circle,#050b10 9%,#72e8fa66 10% 11%,#0a161d 12% 30%,#12303a 31% 32%,#08131a 33% 52%,#12303a 53% 54%,#060d13 55%)!important}
.hp-art img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}
.hp-words>*{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#appTree .hp-words span,#appTree .hp-tag{max-width:none}
#appTree .hp-words b,.hp-words b{display:block;width:auto;height:auto;font:600 15px/20px system-ui;color:#f1fbff;border-radius:0}
.hp-words span{font-size:12.5px;line-height:17px;color:#a9cfd8}
.hp-bar{height:4px;border-radius:3px!important;background:#72e8fa26!important;margin-top:6px}
.hp-bar i{display:block;height:100%;width:0;border-radius:3px;background:linear-gradient(90deg,#72e8fa,#ffb373)}
#appTree .hp-words .hp-time,.hp-time{font:11px/16px system-ui;font-variant-numeric:tabular-nums;color:#8fc7d3}
.hp-plans{gap:4px}
#appTree #halo .hp.hp .hp-plans button{padding:4px 7px;gap:5px;font-size:12px}
.hp-tag{line-height:13px}
.hp-vol{min-width:38px;font-size:12px;font-variant-numeric:tabular-nums}
#floatHalo .hp-music{width:336px;max-width:100%}
#floatHalo .hp-music button{padding:4px 8px}
#floatHalo .hp-music :is(.hp-row,.hp-vol){gap:4px;min-width:34px}
#floatHalo .hp-say{min-height:0}
#floatHalo:has(.hp-music){padding:6px 12px 10px}
@media(max-width:430px){
 #appTree #halo .hp.hp button{padding:4px 7px}
 #appTree #halo .hp.hp .hp-plans button{padding:4px;font-size:11.5px}
 #appTree .hp :is(.hp-plans svg,.hp-plans+.hp-tag),#appTree .hp>.hp-tag:first-child{display:none}
 #appTree #halo .hp.hp .hp-list:not(.hp-pills) button{max-width:78px}
 #halo .hp input{width:104px}
}
`)
const GLYPH={previous:'M18 6v12l-9-6zM6 6v12',next:'M6 6v12l9-6zM18 6v12',play:'M8 5.5v13l11-6.5z',pause:'M8.5 6v12M15.5 6v12',left:'M14.5 5.5L8 12l6.5 6.5',right:'M9.5 5.5L16 12l-6.5 6.5'}
const glyph=n=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${GLYPH[n]}"/></svg>`

// Small parts. A button that cannot be used now is marked and not disabled, so that it keeps its focus.
const set=(n,t)=>{if(n.textContent!==t)n.textContent=t}
const attr=(n,k,v)=>{if(n.getAttribute(k)!==String(v))n.setAttribute(k,v)}
const off=(b,no)=>attr(b,'aria-disabled',!!no)
const busy=(b,on)=>on?b.setAttribute('aria-busy','true'):b.removeAttribute('aria-busy')
const dead=b=>b.getAttribute('aria-disabled')==='true'||b.getAttribute('aria-busy')==='true'
function button(parent,label,fn,icon,spoken){
 const b=document.createElement('button');b.type='button'
 if(icon)b.innerHTML=GLYPH[icon]?glyph(icon):svg(icon,17)
 const t=document.createElement('span');t.textContent=label;b.append(t);t.hidden=!label
 if(spoken){b.setAttribute('aria-label',spoken);b.title=spoken}
 b.onclick=e=>{if(!dead(b))fn(b,e)}
 parent.append(b);return b
}
const label=(b,t)=>{const n=b.querySelector('span');set(n,t);n.hidden=!t}
function box(parent,name,tag='div'){const n=document.createElement(tag);n.className=name;parent.append(n);return n}
function saying(parent){const n=box(parent,'hp-say');n.setAttribute('role','status');n.setAttribute('aria-live','polite');return n}
const held=n=>!!(n.closest('article,.hp-music')||n).querySelector('.aim,:active') // somebody points at or presses something on that page
const words=e=>e.code==='offline'?'The PC did not answer. It may have happened anyway, so look before you try again.':
 e.code==='forbidden'?'Reload the page to reconnect.':e.code==='bad_request'?'The PC did not accept that.':e.message
// Sends a command once. The answer is {data} or {error}, and an error is said.
async function send(b,route,body,say){
 busy(b,true);Halo.fx?.burst?.(b);if(say)Halo.fx?.trail?.(b,say)
 try{const data=await link.call(route,body);return{data}}
 catch(error){if(say)set(say,words(error));return{error}}
 finally{busy(b,false)}
}
// Runs update now, on these topics and each second if asked, for as long as the node is on the page. What had to wait
// for a hand is done soon after it has left.
function follow(node,topics,update,ticks){
 let timer,again;const stops=['status',...topics].map(t=>link.on(t,run))
 function run(){clearTimeout(again);if(node.isConnected){update();if(held(node))again=setTimeout(run,300);return}for(const f of stops)f();clearInterval(timer)}
 if(ticks)timer=setInterval(()=>{if(!node.isConnected||!document.hidden&&node.getClientRects().length)run()},1000)
 run()
}
// Keeps one child per item, and touches only what changed. Nothing moves under a hand: that waits until it has left.
function keyed(at,items,make,paint){
 const had=new Map([...at.children].map(n=>[n.dataset.k,n])),want=items.map(x=>String(x.id))
 for(const x of items){const n=had.get(String(x.id));if(n)paint(n,x)}
 if(want.join('\n')===[...had.keys()].join('\n'))return
 if(held(at)){
  for(const[k,n]of had)if(!want.includes(k))for(const b of n.matches('button')?[n]:n.querySelectorAll('button'))off(b,true)
  return
 }
 const focus=at.contains(document.activeElement)?document.activeElement:null
 for(const[k,n]of had)if(!want.includes(k))n.remove()
 items.forEach((x,i)=>{
  let n=had.get(want[i]);if(!n){n=make(x);n.dataset.k=want[i];paint(n,x)}
  if(at.children[i]!==n)at.insertBefore(n,at.children[i]||null)
 })
 if(focus&&document.activeElement!==focus)(focus.isConnected?focus:at.querySelector('button')||at.closest('#halo')?.querySelector('nav button'))?.focus({preventScroll:true})
}
// A row of choices with arrows, because a pinch cannot scroll well.
function pager(parent,name,size,make,paint){
 const row=box(parent,'hp-row');row.setAttribute('role','group');row.setAttribute('aria-label',name)
 let first=0,items=[]
 const turn=d=>{first+=d*size;draw()}
 const back=button(row,'',()=>turn(-1),'left','Earlier: '+name),list=box(row,'hp-list'),on=button(row,'',()=>turn(1),'right','More: '+name)
 function draw(){
  first=Math.max(0,Math.min(first,Math.ceil(items.length/size-1)*size));const many=items.length>size
  if(!held(row))back.hidden=on.hidden=!many
  off(back,!first);off(on,first+size>=items.length);keyed(list,items.slice(first,first+size),make,paint)
 }
 return{row,list,set(all){items=all;draw()}}
}
const begin=row=>{row.classList.add('hp');setTimeout(()=>row.classList.add('still'),700)}
const away=()=>link.status==='refused'?'Reload the page to reconnect.':link.live?'':'Reconnecting to your PC…'
Halo.kit={css,set,attr,off,busy,button,label,box,saying,held,words,send,follow,keyed,pager,begin,away}

// Music
const arts=new Map() // cover id -> its picture, or null
function cover(id){
 if(!arts.has(id)){
  if(arts.size>=24)arts.delete(arts.keys().next().value)
  arts.set(id,link.call('media/art',{id}).then(d=>String(d.url).startsWith('data:image/')?d.url:null)
   .catch(e=>{if(e.code!=='not_found')arts.delete(id);return null}))
 }
 return arts.get(id)
}
let player=null // the one chosen here. Without a choice it is the one Windows puts first
const clock=t=>{t=Math.floor(t);const m=Math.floor(t/60)%60,s=String(t%60).padStart(2,'0');return t>=3600?Math.floor(t/3600)+':'+String(m).padStart(2,'0')+':'+s:m+':'+s}
// Draws the PC's player into parent, and keeps it up to date while it is there. Gives false without a PC.
Halo.music=(parent,more)=>{
 if(link.demo)return false
 const root=parent.classList.contains('hp')?parent:box(parent,'hp-music')
 let s=null,shown,volume=null,sending=false
 const players=pager(root,'Players',3,x=>button(document.createDocumentFragment(),x.app,()=>{player=x.id;update()}),
  (b,x)=>{label(b,x.app);attr(b,'aria-pressed',x.id===s?.id)})
 const main=box(root,'hp-main'),art=box(main,'hp-art'),text=box(main,'hp-words')
 const title=box(text,'','b'),artist=box(text,'','span'),app=box(text,'','span'),bar=box(text,'hp-bar'),fill=box(bar,'','i'),time=box(text,'hp-time')
 bar.setAttribute('role','progressbar');bar.setAttribute('aria-label','Position');bar.setAttribute('aria-valuemin',0)
 const keys=box(root,'hp-row'),say=saying(root)
 const order=(action,value)=>b=>{const id=s?.id;if(id){set(say,'');return send(b,'media/command',value===undefined?{session:id,action}:{session:id,action,value},say)}}
 const playAct=()=>s?.state==='playing'?s.can.pause?'pause':s.can.toggle?'toggle':null:s?.can.play?'play':s?.can.toggle?'toggle':null
 const prev=button(keys,'',order('previous'),'previous','Previous')
 const play=button(keys,'',b=>order(playAct())(b),'play','Play'),next=button(keys,'',order('next'),'next','Next')
 const loud=box(keys,'hp-row'),mute=button(loud,'',b=>order('mute',!s.volume.muted)(b),'sound','Mute')
 const quieter=button(loud,'',()=>louder(-.1),'less','Quieter'),level=box(loud,'hp-vol','output'),lift=button(loud,'',()=>louder(.1),'more','Louder')
 if(more)more(main)
 // Taps while one is on its way only move the target. Each value goes out once.
 async function louder(d){
  const id=s.id;volume={id,at:Math.round(Math.max(0,Math.min(1,(volume?.id===id?volume.at:s.volume.volume)+d))*100)/100};update()
  if(sending)return
  sending=true;set(say,'')
  for(let sent;volume&&volume.at!==sent;){
   const now=volume;sent=now.at
   try{await link.call('media/command',{session:now.id,action:'volume',value:sent})}catch(e){set(say,words(e));break}
  }
  sending=false;volume=null;update()
 }
 function update(){
  const m=link.state.media,list=m?.sessions||[],was=list.find(x=>x.id===s?.id)
  s=held(root)&&was||list.find(x=>x.id===player)||list[0]||null
  const lost=away(),sound=link.live&&!link.can('media')
  const why=sound?link.why('media')||'Sound was not allowed on this PC.':m?.error?m.error.message||'The PC could not read its players.':''
  if(sound)s=null
  const works=!!s&&!lost
  if(!held(players.row))players.row.hidden=list.length<2||!s
  players.set(s?list:[])
  set(title,s?s.title||'Unknown title':lost||(why?'No player to show':m?'Nothing is playing':'Asking your PC…'))
  set(artist,s?[s.artist,s.album].filter(Boolean).join(' · '):why||(lost||!m?'':'Start something on your PC and it shows up here.'))
  artist.style.whiteSpace=s?'':'normal'
  set(app,s?lost||s.app+(s.state==='playing'?'':s.state==='paused'?' · Paused':' · Stopped'):'')
  const at=s?Math.max(0,Math.min(s.duration||0,s.position+(s.state==='playing'&&works?(link.now()-s.at)/1000*s.rate:0))):0
  bar.style.visibility=time.style.visibility=s?.duration?'':'hidden'
  if(s?.duration){fill.style.width=at/s.duration*100+'%';set(time,clock(at)+' / '+clock(s.duration));attr(bar,'aria-valuemax',Math.round(s.duration));attr(bar,'aria-valuenow',Math.round(at));attr(bar,'aria-valuetext',time.textContent)}
  off(prev,!works||!s.can.previous);off(next,!works||!s.can.next);off(play,!works||!playAct())
  const face=s?.state==='playing'?'pause':'play'
  if(play.dataset.face!==face){play.dataset.face=face;play.querySelector('svg').outerHTML=glyph(face);attr(play,'aria-label',face==='pause'?'Pause':'Play');play.title=face==='pause'?'Pause':'Play'}
  const v=s?.volume;if(!held(loud))loud.hidden=!v
  for(const b of[mute,quieter,lift])off(b,!works||!v)
  if(v){const at=volume?.id===s.id?volume.at:v.volume
   set(level,v.muted?'Muted':Math.round(at*100)+'%');attr(mute,'aria-pressed',v.muted);attr(mute,'aria-label',v.muted?'Unmute':'Mute')
   if(mute.dataset.face!==String(v.muted)){mute.dataset.face=v.muted;mute.querySelector('svg').outerHTML=svg(v.muted?'mute':'sound',17)}
   if(works){off(quieter,at<=0);off(lift,at>=1)}}
  const pic=s?.art||null
  if(pic!==shown&&(pic===null||link.live)){
   shown=pic;const drop=()=>art.replaceChildren()
   if(!pic)drop();else cover(pic).then(url=>{if(shown!==pic)return;if(!url)return drop();const i=new Image();i.alt='';i.draggable=false;i.src=url;art.replaceChildren(i)})
  }
 }
 follow(root,['media'],update,true);return true
}
Halo.pages.Music=({row,exit})=>{
 if(link.demo)return false
 begin(row)
 Halo.music(row,at=>button(at,'',exit(()=>{
  detach('Music');if(widget.querySelector('.hp-music'))return // the room drew the real one itself
  const close=widget.lastChild,grip=widget.firstChild;grip.textContent='⠿ Music'
  widget.replaceChildren(grip);Halo.music(widget);widget.append(close)
 }),'open','Float the player over the room'))
 return true
}

// Spaces. A saved place is in metres around the viewer: x to the right, y up, z to the back, so the room's middle is at -z.
// The room itself uses degrees on a sphere of R pixels. 350 of them are a metre, so a monitor is 1.6 by 0.9.
const METRE=350,PLACED=['monitor','stream','window']
const plain=s=>[s.w||(s.tall?190:560),s.h||(s.tall?372:315)]
const slotOf=s=>s.pop?s.slot:s.side?5:S.indexOf(s)
function panelOf(s){
 const[y,p,k]=spotOf(s.wide||[s.y,s.p,s.k||1]),far=R/METRE,base=plain(s),slot=slotOf(s)
 const card=s.pop&&link.state.windows?.windows?.find(w=>w.out===slot)
 return{id:'p'+slot,
  source:s.pop?{kind:'window',ref:card?.id||null,device:'pc'}:{kind:slot<3?'monitor':'stream',ref:String(slot),device:slot===3?'linux':slot===4?'phone':'pc'},
  position:[far*Math.sin(y*rad)*Math.cos(p*rad),far*Math.sin(p*rad),-far*Math.cos(y*rad)*Math.cos(p*rad)],rotation:[p,-y,0],
  size:base.map(n=>n*k/METRE),visible:!hid(s),ext:{name:s.n,base,...(card?.group?{group:card.group}:{})}}
}
// What is saved: the layout now, and from the older version whatever this page has no picture of.
function snapshot(old){
 const panels=S.filter(s=>!s.none).map(panelOf),kin=p=>old?.panels.find(o=>PLACED.includes(o.source.kind)&&o.source.kind===p.source.kind&&(p.source.kind==='window'?o.ext.name===p.ext.name:o.source.ref===p.source.ref))
 for(const p of panels){const o=kin(p);if(o)Object.assign(p,{curve:o.curve,opacity:o.opacity,locked:o.locked,group:o.group,ext:{...o.ext,...p.ext}})}
 const mine=new Set(panels.map(p=>p.id)),tall={};for(const s of S)if(spotsTall[s.n])tall[s.n]=spotsTall[s.n]
 return{panels:[...panels,...(old?.panels.filter(p=>!PLACED.includes(p.source.kind)).map(p=>mine.has(p.id)?{...p,id:'other-'+p.id.slice(0,50)}:p)||[])],
  groups:old?.groups||[],prefs:{...old?.prefs,page:{light,main:S[cur]?.n||null,tall}}}
}
const between=(v,low,high)=>Math.max(low,Math.min(high,v))
// The other way: a layout as usePlan() knows it, and how many panels have no place in this room.
function planOf(w){
 const L={on:[],out:[],at:{},tall:{},light:!!w.prefs?.page?.light,main:null};let skipped=0
 for(const p of w.panels){
  const{kind,ref}=p.source,pop=kind==='window',n=Number(ref)
  const name=pop?p.ext?.name:kind==='monitor'&&n<3||kind==='stream'&&(n===3||n===4)?S[n]?.n:kind==='stream'&&n===5?window.spliceSide:null
  if(typeof name!=='string'||!name||!PLACED.includes(kind)){skipped++;continue}
  const[x,up,z]=p.position,far=Math.hypot(x,up,z),b=p.ext?.base,a=p.size[0]/p.size[1]
  const base=Array.isArray(b)&&b[0]>0?b[0]:Math.min(560,(n===4||n===5?372:315)*a)
  L.at[name]=spotOf(far?[between(Math.atan2(x,-z)/rad,-75,75),between(Math.asin(up/far)/rad,-32,32),between(p.size[0]*METRE/base*(R/METRE/far),.4,3)]:[0,0,1])
  if(p.visible){const short=name.replace(/ \d+$/,'');if(!pop)L.on.push(name);else if(!L.out.includes(short))L.out.push(short)}
 }
 const page=w.prefs?.page||{},tall=page.tall&&typeof page.tall==='object'?page.tall:{}
 for(const[k,v]of Object.entries(tall))if(Array.isArray(v)&&v.length===3&&v.every(Number.isFinite))L.tall[k]=v
 if(L.on.includes(page.main)||L.at[page.main]&&L.out.includes(String(page.main).replace(/ \d+$/,'')))L.main=page.main
 return{L,skipped}
}
function arrangeNow(){
 if(lite)return
 stage.classList.add('arranging');clearTimeout(arrangeTimer);arrangeTimer=setTimeout(()=>stage.classList.remove('arranging'),700)
}
// usePlan() looks its layout up by name, and does so at once, so this one is lent to it for that moment.
function useSpace(w){
 const{L,skipped}=planOf(w),had=Object.getOwnPropertyDescriptor(kept,w.name)
 Object.defineProperty(kept,w.name,{value:L,configurable:true,enumerable:true,writable:true})
 let done;try{done=usePlan(w.name)}finally{had?Object.defineProperty(kept,w.name,had):delete kept[w.name]}
 return done.then(()=>{if(skipped)hint(w.name+'. '+skipped+(skipped===1?' item has':' items have')+' no place in this room, and stay saved.')})
}
Halo.spaces={snapshot,planOf} // for the check
// Which version of each space this phone last used or saved, so that a newer one is noticed.
let seenRev={};try{seenRev=JSON.parse(localStorage.getItem('splice-space-revs'))||{}}catch{}
const saw=w=>{seenRev[w.id]=w.rev;try{localStorage.setItem('splice-space-revs',JSON.stringify(seenRev))}catch{}}
Halo.pages.Spaces=({row,exit})=>{
 if(link.demo)return false
 begin(row)
 set(box(row,'hp-tag'),'On this phone');const plans=box(row,'hp-row hp-plans');plans.setAttribute('role','group');plans.setAttribute('aria-label','Layouts on this phone')
 for(const n of PLANS)button(plans,n,exit(()=>{arrangeNow();usePlan(n)}),n)
 set(box(row,'hp-tag'),'On your PC')
 let picked=null,changing=false,told=''
 const spaces=pager(row,'Spaces on your PC',3,x=>{
  const b=button(document.createDocumentFragment(),x.name,()=>{const w=find(x.id);if(w)changing?pick(w):open(b,w)});box(b,'','small');return b
 },(b,x)=>{const on=link.state.workspaces?.active===x.id;label(b,x.name);set(b.querySelector('small'),(on?'In use · ':'')+x.panels+(x.panels===1?' screen':' screens'))
  attr(b,'aria-pressed',changing?x.id===picked?.id:on);off(b,!link.live)})
 const tools=box(row,'hp-row'),say=saying(row)
 const items=()=>link.state.workspaces?.items||[],find=id=>items().find(x=>x.id===id)
 async function open(b,w){
  const{data,error}=await send(b,'workspaces/activate',{id:w.id},say)
  if(error||!row.isConnected)return
  saw(data);const{L}=planOf(data);if(!Object.keys(L.at).length){set(say,'“'+data.name+'” has no screens in it, so nothing was moved.');return}
  exit(()=>{arrangeNow();useSpace(data)})()
 }
 // The tools below the list change only after a tap on one of them.
 function mode(draw){
  const inside=tools.contains(document.activeElement);tools.replaceChildren();draw()
  update();if(inside)tools.querySelector('button:not([hidden])')?.focus({preventScroll:true})
 }
 const field=value=>{const i=box(tools,'','input');i.type='text';i.maxLength=40;i.value=value;i.autocomplete='off';i.spellcheck=false;i.setAttribute('aria-label','Name of the space');return i}
 const need=b=>{b.dataset.live='1';return b}
 const name=i=>{const n=i.value.replace(/\s+/g,' ').trim();if(!n)set(say,'Give it a name first.');return n}
 const fresh=n=>{const all=new Set(items().map(x=>x.name));if(!all.has(n))return n;let k=2;while(all.has(n+' '+k))k++;return n+' '+k}
 const start=()=>{picked=null;changing=false;mode(()=>{
  need(button(tools,'Save this layout',saveNew,'save'))
  need(button(tools,'Change a space',()=>{changing=true;set(say,'Choose the space to change.');mode(()=>button(tools,'Done',start,'back'))},'layouts')).dataset.some='1'
 })}
 function saveNew(){
  set(say,'');mode(()=>{
   const i=field(fresh('Space '+(items().length+1)))
   need(button(tools,'Save on PC',async b=>{const n=name(i);if(!n)return
    const{data}=await send(b,'workspaces/save',{name:n,...snapshot()},say);if(data)kept2(data)},'save')).classList.add('go')
   button(tools,'Cancel',()=>{set(say,'');start()},'back')
  })}
 function kept2(w){saw(w);if(!row.isConnected)return;start();set(say,'Saved “'+w.name+'” on your PC.')}
 function pick(w){
  picked={...w,rev:seenRev[w.id]??w.rev};set(say,'');let armed=0,timer
  mode(()=>{
   const i=field(w.name)
   need(button(tools,'Save layout here',async b=>{const n=name(i);if(!n)return
    const{data}=await send(b,'workspaces/get',{id:w.id},say) // what this page does not show has to stay in it
    if(data)data.rev===picked?.rev?write(b,data,n):clash(data,n)},'save'))
   need(button(tools,'Delete',async b=>{
    const now=performance.now()
    if(!armed||now-armed<350){armed||=now;label(b,'Tap again to delete');b.classList.add('hot');clearTimeout(timer);timer=setTimeout(()=>{armed=0;label(b,'Delete');b.classList.remove('hot')},4000);return}
    clearTimeout(timer);const{error}=await send(b,'workspaces/delete',{id:w.id},say)
    if(error){armed=0;label(b,'Delete');b.classList.remove('hot')}else{start();set(say,'Deleted “'+w.name+'”.')}}))
   button(tools,'Done',()=>{set(say,'');start()},'back')
  })}
 async function write(b,old,n){
  const{data,error}=await send(b,'workspaces/save',{id:old.id,rev:old.rev,name:n,...snapshot(old)},say)
  if(data)kept2(data);else if(error.code==='conflict'&&error.more.current)clash(error.more.current,n)
 }
 function clash(theirs,n){ // nothing is overwritten until one of these is chosen
  set(say,'“'+theirs.name+'” was changed on another device. Nothing is saved yet.')
  mode(()=>{
   need(button(tools,'Use theirs',b=>open(b,theirs)))
   need(button(tools,'Keep both',async b=>{const{data}=await send(b,'workspaces/save',{name:fresh(n),...snapshot()},say);if(data)kept2(data)})).classList.add('go')
   need(button(tools,'Replace theirs',b=>write(b,theirs,n))).classList.add('hot')
   button(tools,'Cancel',()=>{set(say,'');start()},'back')
  })}
 function update(){
  const all=items(),lost=away()
  if(changing&&picked&&link.live&&link.state.workspaces&&!find(picked.id)&&!tools.querySelector('[aria-busy]')&&!held(tools)){const n=picked.name;start();set(say,'“'+n+'” is not on the PC any more.');return}
  const used=link.state.workspaces?.active;spaces.set([...all].sort((a,b)=>(b.id===used)-(a.id===used))) // the one in use comes first
  for(const b of tools.querySelectorAll('[data-live]'))off(b,!link.live||b.dataset.some&&!all.length)
  const now=lost||(all.length||!link.state.workspaces?'':'No spaces on your PC yet. Save this layout to make one.')
  if(now!==told){if(now||say.textContent===told)set(say,now);told=now}
 }
 start();follow(row,['workspaces'],update);return true
}

// How a device or one screen is doing, for a label. id: 'pc', 'linux', 'phone' or a screen's slot. Null without a PC.
Halo.deviceState=id=>{
 if(link.demo)return null
 if(!link.live)return{state:'connecting',text:link.status==='refused'?'Reload to reconnect':'Reconnecting'}
 const list=link.state.devices?.devices||[],streams=link.state.streams?.streams||[],health=link.state.health||{}
 if(typeof id==='number'){
  const s=streams.find(x=>x.slot===id),rate=health.streams?.[id],seen=Object.values(health.viewers||{}).find(v=>v.slot===id)
  if(!s)return{state:'offline',text:'Not shared'}
  if(!s.live)return{state:'waiting',text:'Waiting'}
  const fps=rate?Math.round(rate.sent_fps):0,poor=['poor','bad'].includes(seen?.link)
  return{state:poor?'weak':'live',text:(poor?'Weak link':'Live')+(fps?' · '+fps+' fps':''),fps,link:seen?.link||null,selected:!!s.selected}
 }
 const d=list.find(x=>x.id===id)
 if(!d)return{state:'waiting',text:'Asking'}
 if(!d.online)return{state:'offline',text:'Not connected'}
 const power=id==='pc'&&health.pc?.battery!=null&&!health.pc.charging?' · battery '+Math.round(health.pc.battery*100)+'%':''
 const live=streams.filter(x=>d.slots.includes(x.slot)&&x.live).length
 return{state:'live',text:'Online'+(live>1?' · '+live+' screens':'')+power,screens:live}
}
}
