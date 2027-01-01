// A game controller paired with this phone, such as the PS5's DualSense. It works this page and, on an opened PC
// screen with control, the PC's pointer. It is not passed on to games on the PC.
{
const CROSS=0,CIRCLE=1,SQUARE=2,TRIANGLE=3,L1=4,R1=5,L2=6,R2=7,OPTIONS=9,UP=12,DOWN=13,LEFT=14,RIGHT=15,FIRST=350,AGAIN=140
document.head.append(Object.assign(document.createElement('style'),{textContent:'.padOn{outline:3px solid #ffd179!important;outline-offset:2px}'}))
let was=[],running=false,last=0,point=null,press=null,wheel=[0,0],wait=0,way='',marked=null,told=0
const stick=(x,y)=>{const d=Math.hypot(x,y);if(d<.14)return[0,0];const k=Math.min(1,(d-.14)/.82)**2/d;return[x*k,y*k]} // slow near the middle
const pads=()=>[...(navigator.getGamepads?.()||[])].filter(p=>p?.connected&&p.mapping==='standard')
const mouse=()=>!session&&solo&&!shade&&!!S[cur].live&&!!window.spliceControl
const slot=()=>S[cur].slot??cur
const mark=e=>{marked?.classList.remove('padOn');marked=e;e?.classList.add('padOn');e?.scrollIntoView({block:'nearest',inline:'nearest'})}
function letGo(){if(press?.held)tell('up',press.at,null,press.slot);press=null}
function show(down){ // the same dot as for a finger
 const b=big.getBoundingClientRect(),r=room.getBoundingClientRect(),[x,y]=local((b.left+b.right-r.left-r.right)/2,(b.top+b.bottom-r.top-r.bottom)/2)
 const q=$('spot');q.hidden=false;q.className=down?'down':'';q.style.transform=`translate(${x+(point.x-.5)*parseFloat(big.style.width)*sz+room.clientWidth/2}px,${y+(point.y-.5)*parseFloat(big.style.height)*sz+room.clientHeight/2}px)`}
function menu(){const d=[...document.querySelectorAll('dialog[open]')].at(-1);return d||(session?tree:null)}
function choices(m){return[...m.querySelectorAll('button,select,input,textarea')].filter(e=>!e.disabled&&e.type!=='file'&&e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden')}
function go(m,dir){ // the nearest choice that way; sideways distance counts double
 const all=choices(m);if(!all.includes(marked))return mark(all.includes(document.activeElement)?document.activeElement:all[0])
 const c=e=>{const b=e.getBoundingClientRect();return local((b.left+b.right)/2,(b.top+b.bottom)/2)},[x,y]=c(marked);let best=null,low=1e9
 for(const e of all){if(e===marked)continue;const[a,b]=c(e),u=dir===LEFT?x-a:dir===RIGHT?a-x:dir===UP?y-b:b-y,v=Math.abs(dir===LEFT||dir===RIGHT?b-y:a-x);if(u>4&&u+v*2<low){low=u+v*2;best=e}}
 if(best)mark(best)}
function use(){
 if(!marked?.isConnected)return
 if(marked.tagName==='SELECT'){if(marked.options.length){marked.selectedIndex=(marked.selectedIndex+1)%marked.options.length;marked.dispatchEvent(new Event('change',{bubbles:true}))}}
 else if(marked.tagName==='BUTTON')marked.click();else marked.focus()}
function next(step){
 const on=S.map((s,i)=>i).filter(i=>!hid(S[i])).sort((a,b)=>S[a].y-S[b].y||S[b].p-S[a].p);if(!on.length)return
 const i=on[(on.indexOf(cur)+step+on.length)%on.length];letGo();point=null;if(solo){closeOne();openOne(i)}else{select(i);aim(S[i])}}
function frame2(now){
 const p=pads()[0];if(!p){running=false;letGo();mark(null);return}
 requestAnimationFrame(frame2)
 const dt=Math.min(.05,(now-last)/1000);last=now
 const before=was,b=was=p.buttons.map(v=>v.pressed),hit=i=>b[i]&&!before[i],up=i=>!b[i]&&before[i],[lx,ly]=stick(p.axes[0]||0,p.axes[1]||0),[rx,ry]=stick(p.axes[2]||0,p.axes[3]||0)
 if(document.hidden||touch||fingers.size||drag||pinch){letGo();return} // a finger goes first
 if(!before.length)return // what was held while it connected does nothing
 if(hit(OPTIONS)){letGo();setShade(!shade);return}
 if(shade)return
 const m=menu()
 if(m){
  letGo()
  const side=Math.abs(lx)>Math.abs(ly),dir=[UP,DOWN,LEFT,RIGHT].find(i=>b[i])??(Math.hypot(lx,ly)<.2?'':side?lx<0?LEFT:RIGHT:ly<0?UP:DOWN)
  if(dir!==way){way=dir;wait=now+FIRST;if(dir!=='')go(m,dir)}else if(dir!==''&&now>wait){wait=now+AGAIN;go(m,dir)}
  if(ry&&m!==tree)m.scrollTop+=ry*900*dt
  if(hit(CROSS)){if(!choices(m).includes(marked))go(m,DOWN);else use()}
  if(hit(CIRCLE)){mark(null);m===tree?dismissApps():m.id==='pointBox'?$('pointNo').click():m.close()}
  if(hit(TRIANGLE)&&m===tree){mark(null);dismissApps()}
  return}
 if(marked)mark(null);way=''
 if(hit(TRIANGLE)){letGo();browseApps();if(session)go(tree,DOWN);return}
 if(hit(CIRCLE)){letGo();point=null;solo?closeOne():seeAll();return}
 if(hit(L1)||hit(R1)){next(hit(R1)?1:-1);return}
 const z=(p.buttons[R2]?.value||0)-(p.buttons[L2]?.value||0)
 if(Math.abs(z)>.08){const k=Math.exp(z*1.5*dt);if(solo){sz=Math.max(1,Math.min(6,sz*k));paint()}else{zoom=Math.max(.15,Math.min(4,zoom*k));fit=false;view()}}
 if(!solo){
  if(lx||ly){fit=false;yaw=Math.max(-75,Math.min(75,yaw+lx*80*dt));pitch=Math.max(-45,Math.min(45,pitch-ly*60*dt));view();const i=under();if(i>=0&&i!==cur)select(i)}
  if(hit(CROSS)){const i=under();openOne(i>=0?i:cur)}
  return}
 if(!mouse()){letGo();if(lx||ly){sx-=lx*600*dt;sy-=ly*600*dt;paint()}return}
 if(!point){point={x:.5,y:.5};show()}
 if(lx||ly){
  const w=parseFloat(big.style.width),h=parseFloat(big.style.height);point={x:held(point.x+lx*.75*dt/Math.sqrt(sz)),y:held(point.y+ly*.75*dt*w/h/Math.sqrt(sz))}
  if(press&&!press.held&&Math.hypot(point.x-press.at.x,point.y-press.at.y)>.012){press.held=true;tell('down',press.at,null,press.slot)}
  if(press)press.at=press.held?point:press.at
  if(!press||press.held)tell('move',point,null,press?press.slot:slot())
  show(press);told=now
 }else if(press?.held&&now-told>500){told=now;tell('move',point,null,press.slot)} // the PC lets go without news
 if(hit(CROSS)){press={at:{...point},held:false,slot:slot()};show(true)}
 if(up(CROSS)&&press){if(press.held)tell('up',press.at,null,press.slot);else tell('click',press.at);press=null;show()}
 if(hit(SQUARE)&&!press)tell('right',point)
 if(rx||ry){wheel[0]+=rx*1800*dt;wheel[1]-=ry*1800*dt;const d=wheel.map(Math.trunc);if(Math.hypot(...d)>=20){wheel=wheel.map((v,i)=>v-d[i]);tell('scroll',point,{dx:d[0],dy:d[1]})}}
}
const begin=()=>{if(running||WATCH||!pads().length)return;running=true;was=[];last=performance.now();hint('Controller connected. Triangle opens the shortcuts.');requestAnimationFrame(frame2)}
addEventListener('gamepadconnected',e=>{if(e.gamepad&&e.gamepad.mapping!=='standard')hint('This controller is not supported here.');begin()})
addEventListener('gamepaddisconnected',()=>{if(!pads().length){letGo();point=null;$('spot').hidden=true;hint('Controller disconnected')}})
document.addEventListener('visibilitychange',()=>{if(document.hidden)letGo()})
setTimeout(begin) // after the rest of the page is ready
}
