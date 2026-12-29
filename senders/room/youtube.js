// Videos for hands: big buttons beside YouTube's own player, which plays straight from YouTube on this phone.
// index.html loads this file when the Videos shortcut is used, and passes it the hands. The player lives in a frame of
// its own (player.html). The PC answers POST /youtube with lists of videos and with how far the sign-in is.
// Everything that comes from YouTube is shown as plain text.

const ID=/^[A-Za-z0-9_-]{11}$/
/** {id, at} of a YouTube video link, or null. at: seconds from the start. */
export function parseLink(text){
 let u;text=String(text).trim();if(text.length>500||/\s/.test(text))return null
 try{u=new URL(/^https?:\/\//i.test(text)?text:'https://'+text)}catch{return null}
 if(u.username||u.password||u.port)return null
 const parts=u.pathname.split('/').filter(Boolean);let id=null
 if(u.hostname==='youtu.be'){if(parts.length===1)id=parts[0]}
 else if(['youtube.com','www.youtube.com','m.youtube.com','music.youtube.com'].includes(u.hostname)){
  if(parts.length===1&&parts[0]==='watch'){const v=u.searchParams.getAll('v');if(v.length===1)id=v[0]}
  else if(parts.length===2&&(parts[0]==='shorts'||parts[0]==='live'))id=parts[1]}
 if(!id||!ID.test(id))return null
 const t=/^(?:(\d{1,2})h)?(?:(\d{1,3})m)?(?:(\d{1,6})s?)?$/.exec(u.searchParams.get('t')||u.searchParams.get('start')||'')
 return{id,at:t?(+t[1]||0)*3600+(+t[2]||0)*60+(+t[3]||0):0}}
export const clock=s=>{s=Math.max(0,Math.floor(s||0));const h=s/3600|0,m=(s/60|0)%60,z=n=>String(n).padStart(2,'0');return h?h+':'+z(m)+':'+z(s%60):m+':'+z(s%60)}
const PICTURE=/^https:\/\/i\d?\.ytimg\.com\//
const DRAW={play:'<path d="M7 4l13 8-13 8z" fill="currentColor" stroke="none"/>',pause:'<path d="M5 4h5v16H5zM14 4h5v16h-5z" fill="currentColor" stroke="none"/>',
 mic:'<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3"/>',keys:'<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M7 10h.01M10.5 10h.01M14 10h.01M17 10h.01M8 14h8"/>'}
const draw=(n,z)=>`<svg viewBox="0 0 24 24" width="${z}" height="${z}" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true">${DRAW[n]}</svg>` // our own drawings only
const el=(tag,cls,...inside)=>{const e=document.createElement(tag);if(cls)e.className=cls;e.append(...inside);return e}
const FINGER='Use a finger for this one. Phones do not count a tracked hand as a tap.'

/** Opens the page. host: {stage, before, player, icon, close}. Returns what index.html needs to work it by hand. */
export async function open(host){
 if(!document.querySelector('link[href="youtube.css"]')){
  const css=el('link');css.rel='stylesheet';css.href='youtube.css'
  await new Promise(f=>{css.onload=css.onerror=f;document.head.append(css)})}
 const life=new AbortController(),root=el('section');root.id='yt';root.setAttribute('aria-label','Videos')
 const holder=el('div');holder.id='ytplay';holder.hidden=true
 const note=el('div','note');note.setAttribute('role','status')
 const body=el('div');body.style.height='100%';root.append(body,note)
 host.stage.insertBefore(root,host.before);host.stage.append(holder)

 let view='',stamp=0,gone=false,sign={state:'unknown'},noting=0,aimed=null
 function say(t){note.textContent=t;clearTimeout(noting);noting=setTimeout(()=>note.textContent='',Math.max(2600,t.length*55))}
 // finger: a tracked hand cannot do it, because the phone only allows it for a real tap.
 const button=(text,act,cls='',finger=false)=>{const b=el('button',cls,text);b.type='button';b.onclick=act;b.finger=finger;return b}
 const link=(text,href,cls='link')=>{const a=el('a',cls,text);a.href=href;a.target='_blank';a.rel='noopener';a.finger=true;return a}
 function show(name,...parts){
  if(view==='watch'&&name!=='watch'&&video)order('pause') // YouTube does not allow a video to go on playing out of sight
  if(name!=='search')hush()
  view=name;stamp++;aimed=null;holder.hidden=name!=='watch'
  body.replaceChildren(el('div','view '+name,...parts));fit()}

 async function ask(what){
  let r;const stop=new AbortController(),end=()=>stop.abort(),timer=setTimeout(end,60000);life.signal.addEventListener('abort',end)
  try{
   try{r=await fetch('/youtube',{method:'POST',redirect:'error',cache:'no-store',signal:stop.signal,
    headers:{'Content-Type':'application/json','X-Splice-Control':window.spliceControl},body:JSON.stringify(what)})}
   catch{throw Error('The PC did not answer.')}
   const a=await r.json().catch(()=>({}))
   if(!r.ok)throw Error(r.status===403?'Reload the page to reconnect.':a.why||'The PC did not accept that.')
   return a}finally{clearTimeout(timer);life.signal.removeEventListener('abort',end)}}

 // ---- the player
 let video=null,frame=null,here=false,late=0,now={state:-1,at:0,length:0,muted:true}
 let loud=false,quiet=false,tried=0,stuck=false,moved=0,scrub=null // loud: sound has worked once. quiet: he chose to mute
 const order=(what,more)=>{if(here)frame.contentWindow.postMessage({do:what,...more},host.player)}
 function play(id,at=0){
  video={id,at};now={state:-1,at,length:0,muted:!loud||quiet};stuck=false;tried=0;say('');watch()
  if(!host.player){trouble('The video player is not running on the PC. Start Splice XR there again.');return}
  if(here){order('load',{id,at,mute:now.muted});return}
  frame?.remove();frame=el('iframe');frame.title='YouTube video player';frame.allow='autoplay; encrypted-media; fullscreen; picture-in-picture'
  frame.src=host.player+'/';holder.append(frame);clearTimeout(late);late=setTimeout(()=>{if(!here)trouble('The video player did not open. Start Splice XR on the PC again.')},12000)}
 addEventListener('message',e=>{
  if(!frame||e.source!==frame.contentWindow||e.origin!==host.player||!e.data)return
  const m=e.data
  if(m.is==='here'){here=true;clearTimeout(late);if(video)order('load',{...video,mute:now.muted})}
  else if(m.is==='missing')trouble('YouTube did not answer. Check the phone\u2019s connection.')
  else if(m.is==='blocked'){if(!now.muted&&!stuck){loud=false;now.muted=true;order('mute');order('play')}else stuck=true;paint()}
  else if(m.is==='error')trouble(m.code===101||m.code===150?'This video may only be watched on YouTube itself.':m.code===153?'YouTube did not accept this page (error 153).':m.code===2||m.code===100?'This video was not found.':'YouTube could not play this video.')
  else if(m.is==='now'&&[m.state,m.at,m.length].every(Number.isFinite)){
   if(view!=='watch'&&m.state===1)order('pause')
   now={state:m.state,at:performance.now()-moved<1200?now.at:m.at,length:m.length,muted:!!m.muted}
   if(m.state===1){stuck=false;if(!m.muted){loud=true;tried=0}}
   if(tried&&performance.now()-tried>1500){tried=0;loud=false
    if(m.state!==1){order('mute');order('play')}
    say('No sound yet. Tap the speaker on the video itself, once.')}
   paint()}},{signal:life.signal})

 // ---- watch
 let ui=null,face=''
 function trouble(t){if(!ui)return;ui.trouble.hidden=!t;ui.bar.hidden=!!t;ui.trouble.firstChild.textContent=t
  if(t)say('')
  if(video)ui.away.href='https://www.youtube.com/watch?v='+video.id;stamp++}
 function watch(){
  const main=button('',e=>{
   if(stuck&&!e.isTrusted){say(FINGER);return}
   if(playing())order('pause');else{order('play');if(e.isTrusted)stuck=false}},'main')
  const sound=button('',e=>{
   if(!now.muted){quiet=true;order('mute');return}
   if(!loud&&!e.isTrusted){say(FINGER);return}
   quiet=false;tried=performance.now();order('unmute')})
  const bar=el('div','bar'),a=el('span'),z=el('span'),track=el('div','track',el('i'),el('b'))
  bar.append(a,track,z);bar.tabIndex=0;bar.setAttribute('role','slider');bar.setAttribute('aria-label','Timeline');bar.setAttribute('aria-valuemin',0)
  bar.onkeydown=e=>{const d={ArrowLeft:-10,ArrowRight:10}[e.key];if(d)step(d)}
  bar.onpointerdown=e=>{bar.setPointerCapture(e.pointerId);scrub={};slide(e.clientX)}
  bar.onpointermove=e=>{if(scrub)slide(e.clientX)}
  bar.onpointerup=()=>drop(true);bar.onpointercancel=()=>drop(false)
  const away=link('Open YouTube','https://www.youtube.com/'),bad=el('div','trouble',el('span'),away);bad.hidden=true
  ui={main,sound,bar,a,z,track,trouble:bad,away};face='';scrub=null
  show('watch',el('div','time',bar,bad,button('Close',()=>host.close())),
   el('div','side',main,button('Back 10 s',()=>step(-10)),button('Skip 10 s',()=>step(10)),sound,button('Videos',()=>browse())))
  paint()}
 const playing=()=>now.state===1||now.state===3
 function seek(t){t=Math.max(0,now.length?Math.min(now.length-.5,t):t);now.at=t;moved=performance.now();order('seek',{to:t});paint()}
 const step=d=>seek(now.at+d)
 const fraction=x=>{const b=ui.track.getBoundingClientRect();return Math.max(0,Math.min(1,(x-b.left)/Math.max(1,b.width)))}
 function slide(x){scrub.to=fraction(x);paint()}
 function drop(use){const s=scrub;scrub=null;if(use&&s?.to>=0&&now.length)seek(s.to*now.length);else paint()}
 function paint(){
  if(view!=='watch')return
  const at=scrub?.to>=0?scrub.to*now.length:now.at,on=playing(),f=stuck?'Tap once to play':on?'Pause':now.state===0?'Play again':'Play'
  if(face!==f){face=f;ui.main.innerHTML=draw(on&&!stuck?'pause':'play',34);ui.main.append(el('span','',f))}
  const s=now.muted?loud?'Unmute':'Tap once for sound':'Mute'
  if(ui.sound.textContent!==s){ui.sound.textContent=s;ui.sound.classList.toggle('loud',now.muted&&!loud)}
  ui.a.textContent=clock(at);ui.z.textContent=now.length?clock(now.length):'';ui.track.style.setProperty('--at',(now.length?Math.min(100,at/now.length*100):0)+'%')
  ui.bar.setAttribute('aria-valuemax',Math.round(now.length));ui.bar.setAttribute('aria-valuenow',Math.round(at));ui.bar.setAttribute('aria-valuetext',clock(at))}

 // ---- browse: six at a time
 let tab='new',items=[],told=null,page=0,job=0,cards=null,foot=null,swipe=null,slid=-1e9,title=''
 const NAMES={new:'From your subscriptions',saved:'Your playlists'}
 const pages=()=>Math.max(1,Math.ceil(items.length/6))
 function browse(){
  const pick=(name,key)=>{const b=button(name,()=>load(key));b.setAttribute('aria-pressed',tab===key);return b}
  const back=video?button('Back to video',()=>{const v=now;watch();if(v.state!==0)order('play')}):button('Play a link',()=>type(true))
  const rail=el('div','rail',pick('New','new'),pick('Saved','saved'),button('Search',()=>search()),back,button('Account',()=>account()),button('Close',()=>host.close()))
  const y=link('YouTube','https://www.youtube.com/','');host.icon().then(src=>{if(src){const i=new Image();i.src=src;i.alt='';y.prepend(i)}})
  foot=el('div','foot',el('span'),y);cards=el('div','list');show('browse',rail,cards)
  if(items.length)fill();else if(told)fill(...told);else load(tab)}
 function fill(message,...buttons){ // the six of this page, or a sentence with something to press
  told=message?[message,...buttons]:null
  if(view!=='browse')return
  stamp++;let inside
  if(message)inside=el('div','panel2',el('h2','',message),el('div','row2',...buttons))
  else{inside=el('div','cards');inside.onpointerdown=e=>{swipe={x:e.clientX,id:e.pointerId}}
   for(const v of items.slice(page*6,page*6+6)){
    let pic=el('span','none');if(typeof v.pic==='string'&&PICTURE.test(v.pic)){pic=new Image();pic.referrerPolicy='no-referrer';pic.alt='';pic.draggable=false;pic.src=v.pic}
    const card=button('',()=>{if(v.list)load('list',v);else if(ID.test(v.id))play(v.id)},'card')
    card.append(pic,el('span','t',v.title),el('span','f',String(v.from||'')));inside.append(card)}}
  cards.replaceChildren(inside,foot)
  foot.firstChild.textContent=message?'':title+(pages()>1?` \u00b7 ${page+1} of ${pages()}, slide`:'')}
 const drift=dx=>{const c=cards?.querySelector('.cards');if(c)c.style.transform=dx?`translateX(${dx*.6}px)`:''}
 function turn(dx){const p=page-Math.sign(dx);drift(0);if(Math.abs(dx)>60&&p>=0&&p<pages()){page=p;fill()}}
 addEventListener('pointermove',e=>{if(swipe?.id===e.pointerId){const dx=e.clientX-swipe.x;if(swipe.on||=Math.abs(dx)>12)drift(dx)}},{signal:life.signal})
 for(const n of['pointerup','pointercancel'])addEventListener(n,e=>{if(swipe?.id!==e.pointerId)return;const s=swipe;swipe=null;if(s.on){slid=performance.now();n==='pointerup'?turn(e.clientX-s.x):drift(0)}},{signal:life.signal})
 root.addEventListener('click',e=>{if(e.isTrusted&&performance.now()-slid<350){e.stopPropagation();e.preventDefault()}},true)
 async function load(what,more){
  const me=++job;tab=what;items=[];page=0;title=what==='list'?more.title:what==='search'?'Results for \u201c'+more+'\u201d':NAMES[what]
  told=['Loading\u2026'];browse()
  try{
   if(sign.state!=='in')sign=await ask({do:'state'})
   if(me!==job||gone)return
   if(sign.state!=='in'){welcome();return}
   const a=await ask(what==='list'?{do:'list',id:more.list}:what==='search'?{do:'search',text:more}:{do:what})
   if(me!==job||gone)return
   items=(Array.isArray(a.items)?a.items:[]).filter(v=>v&&typeof v.title==='string'&&(typeof v.id==='string'||typeof v.list==='string'))
   items.length?fill():fill(what==='search'?'Nothing found.':'Nothing here yet.')
  }catch(e){
   if(me!==job||gone)return
   sign=await ask({do:'state'}).catch(()=>({state:'unknown'}))
   if(me!==job||gone)return
   if(sign.state==='out')welcome() // the sign-in ran out just now
   else fill(e.message,button('Try again',()=>load(what,more)),button('Account',()=>account()))}}
 const welcome=()=>fill(sign.state==='unset'?'Sign-in is not set up yet. You can already play a link.':sign.why||'Sign in to see your subscriptions, your playlists and search.',
  button('Play a link',()=>type(true)),button(sign.state==='unset'?'Set up sign-in':sign.why?'Sign in again':'Sign in',()=>account(),'loud'))

 // ---- search
 const Ear=window.SpeechRecognition||window.webkitSpeechRecognition;let ear=null
 let recent=[];try{recent=JSON.parse(localStorage.getItem('splice-video-searches'))}catch{}
 recent=Array.isArray(recent)?recent.filter(t=>typeof t==='string').slice(0,6):[]
 const keep=()=>{try{localStorage.setItem('splice-video-searches',JSON.stringify(recent))}catch{}}
 function find(text){
  text=[...String(text).replace(/\p{C}/gu,' ').trim().replace(/\s+/g,' ')].slice(0,40).join('').trim();if(!text)return
  recent=[text,...recent.filter(t=>t.toLowerCase()!==text.toLowerCase())].slice(0,6);keep();load('search',text)}
 function hush(){const e=ear;ear=null;try{e?.abort()}catch{}}
 function search(){
  const big=button('',()=>Ear?ear?(hush(),search()):listen(big):type(false),'main')
  big.innerHTML=draw(Ear?'mic':'keys',68);big.append(el('span','',Ear?'Pinch and speak':'Type a search'))
  const list=recent.slice(0,3).map(t=>button(t,()=>find(t),'old'))
  show('search',el('div','',big,el('div','pairs',Ear?button('Keyboard',()=>type(false)):button('Play a link',()=>type(true)),button('Videos',()=>browse()))),
   el('div','',el('h2','','Recent searches'),...(list.length?list:[el('p','','What you search for shows up here, on this phone only.')])))}
 function listen(big){ // not tried on an iPhone yet
  const me=ear=new Ear(),over=t=>{if(ear!==me)return;ear=null;if(view==='search')search();if(t)say(t)}
  me.lang=navigator.language;me.interimResults=false;me.maxAlternatives=1
  me.onresult=e=>{const t=e.results[0]?.[0]?.transcript;if(ear!==me)return;ear=null;t?find(t):search()}
  me.onerror=e=>over(e.error==='not-allowed'||e.error==='service-not-allowed'?'The phone did not allow it. Tap it with a finger, or use the keyboard.':e.error==='no-speech'?'Nothing heard. Try again.':'Voice search does not work here. Use the keyboard.')
  me.onend=()=>over('')
  try{me.start();big.classList.add('on');big.lastChild.textContent='Listening\u2026'}catch{over('Voice search does not work here. Use the keyboard.')}}

 // ---- typing a search or a link
 function type(links){
  const box=el('input');box.type='text';box.enterKeyHint='go';box.autocomplete='off';box.autocapitalize='off';box.spellcheck=false;box.maxLength=500
  box.setAttribute('aria-label',links?'YouTube link':'Search');box.placeholder=links?'youtube.com/watch?v=\u2026 or youtu.be/\u2026':'Search, or a YouTube link'
  const go=()=>{const t=box.value.trim(),v=parseLink(t);if(!t){say('Tap the box to type');return}
   if(v){box.blur();play(v.id,v.at)}else if(links||/^https?:|youtu\.?be.*\//i.test(t))say('That is not a link to a YouTube video.');else{box.blur();find(t)}}
  box.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)go()}
  const paste=button('Paste',async e=>{if(!e.isTrusted){say(FINGER);return}
   try{box.value=(await navigator.clipboard.readText()).slice(0,500)}catch{say('The phone did not share it. Hold a finger on the box to paste.');return}
   if(links)go()},'',true)
  show('type',el('h2','',links?'Play a YouTube link':'Search YouTube'),box,el('div','pairs',button(links?'Play':'Search',go,'loud'),paste,button('Videos',()=>browse())))
  box.focus({preventScroll:true})}

 // ---- account
 let asking=0
 async function account(){const was=JSON.stringify(sign);draws();try{sign=await ask({do:'state'})}catch(e){if(!gone)say(e.message)}
  if(!gone&&view==='account'&&JSON.stringify(sign)!==was)draws()} // not again when nothing changed, so that a pinch goes on
 const act=what=>async()=>{try{sign=await ask({do:what})}catch(e){if(gone)return;sign={state:sign.state,why:e.message}}if(gone)return
  if(what==='signout'&&sign.state!=='in'){items=[];told=null;job++;tab='new';recent=[];keep()}
  if(view==='account')draws()}
 async function claim(){ // the PC looks for it. This page names no file and learns only whether there was one
  let found,why
  try{found=(await ask({do:'claim'})).found===true;if(!found)why='There is no Google file in Downloads on the PC. Its name starts with client_secret.'}catch(e){why=e.message}
  try{sign=await ask({do:'state'})}catch{}
  if(gone)return
  if(why)sign={...sign,why};else told=null
  if(view==='account')draws();if(found)say('Found. Now get a code.')}
 const nap=()=>{clearTimeout(asking);if(!gone&&view==='account'&&sign.state==='pending')asking=setTimeout(async()=>{
  if(document.hidden)return nap()
  const was=sign.code;try{sign=await ask({do:'state'})}catch{}
  if(gone||view!=='account')return
  if(sign.state==='in'){load('new');say('Signed in');return}
  if(sign.state!=='pending'||sign.code!==was)draws();else{const l=body.querySelector('.left');if(l)l.textContent=left();nap()}},3000)}
 const left=()=>{const m=Math.max(1,Math.round((sign.left||0)/60));return`Works for ${m} more minute${m===1?'':'s'}. This page goes on by itself.`}
 function draws(){
  const text=[],acts=[],s=sign.state,p=t=>el('p','',t)
  if(s==='pending'){
   const code=el('p','code',sign.code),l=p(left());l.classList.add('left')
   text.push(el('h2','','Type this code on Google\u2019s page'),code,l)
   acts.push(link('Open google.com/device',sign.url==='https://google.com/device'?sign.url:'https://www.google.com/device','link loud'),
    button('Copy the code',e=>{if(!e.isTrusted){say(FINGER);return}navigator.clipboard?.writeText(sign.code).then(()=>say('Copied'),()=>say('The phone did not allow it'))},'',true),button('Cancel',act('cancel')))
  }else if(s==='in'){
   text.push(el('h2','','You are signed in'),p('This page can only read your subscriptions, playlists and search. Signing out ends that at Google too.'));let sure=false
   const out=button('Sign out',()=>{if(sure){act('signout')();return}sure=true;out.textContent='Press again to sign out';setTimeout(()=>{sure=false;out.textContent='Sign out'},4000)});acts.push(out)
  }else if(s==='unset')text.push(el('h2','','Sign-in is not set up yet'),p(sign.claim?'Your PC needs the small file that you got from Google. If it is still in Downloads on the PC, press the button. You can already play links.':'Your PC needs a small file from Google first. The steps are in docs/youtube-app.md. You can already play links.'))
  else if(s==='out'){text.push(el('h2','',sign.why?'You are signed out':'Sign in with Google'),p('You approve it on Google\u2019s own page with a short code. Never type your password here. Splice XR asks to read only.'));acts.push(button(sign.why?'Sign in again':'Get a code',act('signin'),'loud'))}
  if(s==='unset'&&sign.claim)acts.push(button('Use the file in Downloads',claim,'loud'))
  if(s==='unknown')text.push(el('h2','','One moment\u2026'))
  if(sign.why){const w=p(sign.why);w.classList.add('why');text.splice(1,0,w)}
  text.push(el('p','',link('YouTube terms','https://www.youtube.com/t/terms',''),' \u00b7 ',link('Google privacy','https://policies.google.com/privacy','')))
  acts.push(button('Videos',()=>browse()))
  show('account',el('div','say2',...text),el('div','acts',...acts));nap()}

 // ---- size. The player gets at least 480 by 270 where the phone has room for it beside the buttons.
 function fit(){
  root.classList.toggle('short',root.clientHeight<370)
  const c=getComputedStyle(root),w=root.clientWidth-parseFloat(c.paddingLeft)-parseFloat(c.paddingRight),h=root.clientHeight-parseFloat(c.paddingTop)-parseFloat(c.paddingBottom),g=parseFloat(c.getPropertyValue('--g'))
  const wide=w>h*1.2;root.classList.toggle('wide',wide)
  let pw=w,ph=Math.max(200,w*9/16),th=61
  if(wide){pw=Math.min(w-g-208,(h-g-61)*16/9);if(pw<480)pw=Math.min(480,w-g-190,(h-g-36)*16/9);ph=pw*9/16;th=Math.min(84,h-g-ph)}
  for(const[k,v]of[['--pw',pw],['--ph',ph],['--th',th]])root.style.setProperty(k,v+'px')
  Object.assign(holder.style,{left:c.paddingLeft,top:c.paddingTop,width:pw+'px',height:ph+'px'})}
 const ro=new ResizeObserver(fit);ro.observe(root)

 // ---- hands. The nearest button is always the one that is chosen, and it lights up.
 function nearest(p){
  let best=null,d0=Infinity
  for(const n of root.querySelectorAll('button,.link,.bar')){const b=n.getBoundingClientRect();if(!b.width)continue
   const d=Math.hypot(Math.max(b.left-p.x,0,p.x-b.right),Math.max(b.top-p.y,0,p.y-b.bottom))-(n===aimed?10:0);if(d<d0){d0=d;best=n}}
  return best}
 function light(n){if(n!==aimed){aimed?.classList.remove('aim');n?.classList.add('aim');aimed=n}}
 browse()
 return{
  say,view:()=>'video '+stamp,
  aim(h){if(!h?.video)light(h?nearest(h):null)},
  press(p){const t=nearest(p),v={t,x:p.x,trail:[],card:t?.classList.contains('card')};light(t);if(view==='watch'&&t===ui.bar){v.bar=true;scrub={};slide(p.x)}return v},
  carry(h,t){const v=h.video,dx=h.x-h.x0
   if(v.bar){if(scrub){slide(v.x+dx);v.trail.push({t,to:scrub.to})}}
   else if(v.card&&(v.on||=Math.abs(dx)>36))drift(dx)},
  release(h,v,t){
   if(v.bar){const calm=v.trail.findLast(p=>t-p.t>=100);if(scrub&&calm)scrub.to=calm.to;drop(true)} // the hand shifts a little as it opens
   else if(v.on)turn(h.x-h.x0)
   else if(v.t?.isConnected){if(v.t.finger)say(FINGER);else v.t.click()}},
  drop(v){if(v.bar)drop(false);else if(v.on)drift(0)},
  close(){gone=true;hush();clearTimeout(asking);clearTimeout(noting);clearTimeout(late);life.abort();ro.disconnect();root.remove();holder.remove()}}
}
