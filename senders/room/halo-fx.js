// Halo's light. The still art is drawn once per layout. Rings turn and flares fade in CSS alone.
// Only a trail or loose dust uses frames, in moveDust, and that loop ends by itself.
{
 const TAU=2*Math.PI
 const ICE='#a9ecff',CYAN='#4fd2ee',TEAL='#27b3a6',BLUE='#2f7fe0',DEEP='#1b4590',AMBER='#ff9a42',RUST='#a8420f',PALE='#ffdcae'
 let rotors,lit,flash,wave,spark,shown,drawn='',pressed,hero=[0,0],trails=[],moves=[],woven=[],loom=0
 const calm=()=>lite||reducedHalo.matches||document.hidden
 const open=()=>!tree.hidden&&tree.classList.contains('halo')

 // A drawing surface of its own size, with the origin in its middle.
 function sheet(w,h,ratio,paint){
  const c=document.createElement('canvas'),g=c.getContext('2d')
  c.width=Math.ceil(w*ratio);c.height=Math.ceil(h*ratio)
  c.style.cssText=`width:${w}px;height:${h}px;margin:${-h/2}px 0 0 ${-w/2}px`
  g.setTransform(ratio,0,0,ratio,c.width/2,c.height/2);paint(g);return c
 }
 function arc(g,r,from,to,color,alpha,width=1,dash=[],flat=1){
  g.strokeStyle=color;g.globalAlpha=alpha;g.lineWidth=width;g.setLineDash(dash)
  g.beginPath();g.ellipse(0,0,r,r*flat,0,from,to);g.stroke();g.setLineDash([])
 }
 // n ticks around a ring, as one dashed line. Every tenth can be longer.
 function ticks(g,r,n,long,color,alpha,from=0,to=TAU,wide=.8){
  const step=r*TAU/n
  arc(g,r,from,to,color,alpha,long,[wide,step-wide])
 }
 // A segment of glass on a ring, with a lit outer edge.
 function plate(g,r,depth,from,to,color,alpha){
  g.beginPath();g.arc(0,0,r,from,to);g.arc(0,0,r-depth,to,from,true);g.closePath()
  g.globalAlpha=alpha*.3;g.fillStyle=color;g.fill()
  g.globalAlpha=alpha*.6;g.strokeStyle=color;g.lineWidth=.7;g.stroke()
  arc(g,r,from+.02,to-.02,ICE,alpha,1.1)
 }
 function curve(g,text,r,angle,size,color,alpha){
  g.save();g.font=`600 ${size}px ui-monospace,Menlo,monospace`;g.fillStyle=color;g.globalAlpha=alpha
  g.textAlign='center';g.textBaseline='middle'
  const low=Math.sin(angle)>0,step=(low?-1:1)*size*.95/r
  ;[...text].forEach((c,i)=>{
   const a=angle+(i-(text.length-1)/2)*step
   g.save();g.rotate(a+Math.PI/2);g.translate(0,-r);if(low)g.rotate(Math.PI);g.fillText(c,0,0);g.restore()
  })
  g.restore()
 }
 function glow(g,x,y,r,stops,alpha=1){
  const c=g.createRadialGradient(x,y,0,x,y,r)
  stops.forEach(([at,color])=>c.addColorStop(at,color))
  g.globalAlpha=alpha;g.fillStyle=c;g.fillRect(x-r,y-r,2*r,2*r)
 }
 // A white core and a hair-thin horizontal streak.
 function star(g,x,y,size,warm=false){
  const tint=warm?'255,176,96':'120,200,255'
  g.save();g.translate(x,y);g.globalCompositeOperation='lighter'
  glow(g,0,0,size,[[0,`rgba(${tint},.75)`],[.25,`rgba(${tint},.22)`],[1,`rgba(${tint},0)`]])
  glow(g,0,0,size*.3,[[0,'#fff'],[.35,'#fffc'],[1,'#fff0']])
  for(const [long,thin,power] of [[size*3.4,.014,.95],[size*2,.045,.4]]){
   g.save();g.scale(1,thin);glow(g,0,0,long,[[0,'#fff'],[.3,`rgba(${tint},.7)`],[1,`rgba(${tint},0)`]],power);g.restore()
  }
  g.save();g.scale(.03,1);glow(g,0,0,size*.95,[[0,'#fff'],[1,`rgba(${tint},0)`]],.8);g.restore()
  g.restore()
 }
 // Silk made of points: rows of one folded sheet. Where folds lie over each other the light adds up.
 // weave() draws the rows over the next few frames, so a tap or a video frame never waits for them.
 function silk(g,{x,y,w,h,peak=.12,seed=0,alpha=1}){
  if(lite)alpha*=1.6
  const rows=lite?20:56,cols=lite?130:Math.round(Math.min(380,w*.56)),line=[]
  const thread=g.createLinearGradient(x-w/2,0,x+w/2,0)
  for(const [at,color] of [[0,RUST+'00'],[.16,RUST],[.84,RUST],[1,RUST+'00']])thread.addColorStop(at,color)
  for(let i=0;i<=cols;i++){
   const u=2*i/cols-1
   line.push([u,1-u**6,Math.min(1,(1-Math.abs(u))*4),Math.exp(-((u-peak)**2)*9)+.42*Math.exp(-((u-peak+.48)**2)*22)+.3*Math.exp(-((u-peak-.46)**2)*26)])
  }
  for(let j=0;j<=rows;j++)woven.push(()=>{
   const v=j/rows,heaps=new Map()
   g.save();g.globalCompositeOperation='lighter';g.beginPath()
   line.forEach(([u,edge,fade,top],i)=>{
    const fold=u*13-v*8+seed*2+2*Math.sin(v*4+u*2),sweep=Math.sin(u*5.2+v*5.4+seed)
    const px=x+w/2*(u+.07*Math.sin(v*6+u*4+seed)*(1-Math.abs(u)))
    const py=y-h*edge*(top*(1-v)**1.25+(.05+.17*top)*sweep*(.35+v)+.05*Math.sin(fold)*(.4+top))+h*.2*v
    g.lineTo(px,py)
    // Light catches the crests of the folds. The far side of the ridge lies in blue shade.
    const crest=Math.max(0,.5+.5*Math.cos(fold+.9))**3,grain=(Math.sin(i*127.1+j*311.7)*43758.5453%1+1)%1
    if(grain>fade*1.6)return
    const power=edge*(.16+.6*crest+.3*Math.max(0,sweep)*v)*(.35+.65*top+.2*v)
    const blue=crest<.16&&u>peak-.04&&u<peak+.75&&grain<.75
    const level=Math.min(4,power*6*(.55+grain*.7)|0),key=(blue?'b':grain>.985&&power>.3?'w':'a')+level
    let heap=heaps.get(key);if(!heap)heaps.set(key,heap=new Path2D())
    const size=key[0]==='w'?1.5:.55+level*.13
    heap.rect(px,py,size,size)
   })
   g.strokeStyle=thread;g.lineWidth=.5;g.globalAlpha=alpha*.2;g.stroke()
   for(const [key,heap] of heaps){
    const level=+key[1]
    g.fillStyle=key[0]==='b'?(level>1?CYAN:BLUE):key[0]==='w'?'#fff3dc':level>3?PALE:level>1?AMBER:'#d9621c'
    g.globalAlpha=Math.min(1,alpha*(.2+level*.2));g.fill(heap)
   }
   g.restore()
  })
  return [x+w/2*(peak+.02),y-h*.98]
 }
 function weave(){
  const until=performance.now()+4
  do woven.shift()?.();while(woven.length&&performance.now()<until)
  loom=woven.length?requestAnimationFrame(weave):0
 }
 // A bundle of threads from one point to another.
 function strands(g,a,b,n,spread,from,to,alpha){
  const [ax,ay]=a,[bx,by]=b,c=g.createLinearGradient(ax,ay,bx,by)
  c.addColorStop(0,from);c.addColorStop(1,to)
  g.save();g.globalCompositeOperation='lighter';g.strokeStyle=c
  for(let i=0;i<n;i++){
   const k=n>1?i/(n-1)*2-1:0
   g.globalAlpha=alpha*(1-.6*Math.abs(k));g.lineWidth=i%4?.5:1
   g.beginPath();g.moveTo(ax,ay)
   g.bezierCurveTo(ax+(bx-ax)*.12+k*spread*.3,ay+(by-ay)*.7+k*spread*.5,ax+(bx-ax)*.6+k*spread*.5,by+k*spread,bx,by+k*spread*.34);g.stroke()
  }
  g.restore()
 }
 // The wide table the controls lie on, seen from a low angle.
 function table(g,w,h){
  g.save();g.translate(w/2,h+w*.045)
  const flat=.2
  for(let i=0;i<9;i++){
   const r=w*(.3+i*.052),edge=1-i/11
   arc(g,r,Math.PI,TAU,i%3?DEEP:BLUE,.75*edge,i%3?.7:1.1,[],flat)
   if(i%2)arc(g,r+w*.018,Math.PI,TAU,i===3?CYAN:BLUE,.5*edge,w*.012,[1.1,i===3?5:3.4],flat)
   if(i%3===1)for(const [a,b] of [[3.3,3.75],[4.05,4.4],[5.15,5.72]])arc(g,r+w*.03,a+i*.06,b+i*.06,i===4?TEAL:CYAN,.8*edge,1.6,[],flat)
  }
  arc(g,w*.52,3.5,3.62,AMBER,.95,2,[],flat);arc(g,w*.62,5.52,5.6,AMBER,.95,2.4,[],flat)
  g.restore()
 }
 // The still part of a dial of radius r around the origin.
 function dial(g,r,name,strong=1){
  const s=strong
  glow(g,0,0,r*1.1,[[0,'#0d2c4c'],[.55,'#07182c'],[1,'#02060c00']],.85*s)
  arc(g,r*.56,0,TAU,BLUE,.55*s,r*.012+.6)
  arc(g,r*.535,-2.5,-.75,ICE,.95*s,1.5);arc(g,r*.535,.7,1.5,ICE,.65*s,1.2)
  ticks(g,r*.62,120,r*.055,CYAN,.55*s);ticks(g,r*.625,24,r*.075,ICE,.85*s,0,TAU,1.1)
  arc(g,r*.67,0,TAU,DEEP,.9*s,.8)
  for(const [a,b] of [[-.42,.42],[Math.PI-.42,Math.PI+.42]]){
   plate(g,r*.86,r*.13,a,b,BLUE,.8*s)
   ticks(g,r*.795,170,r*.06,CYAN,.55*s,a+.05,b-.05)
  }
  for(const a of [-2.55,-1,.6,2.14])plate(g,r*.85,r*.1,a,a+.4,a===.6?AMBER:TEAL,.7*s)
  arc(g,r*.98,0,TAU,DEEP,.8*s,.8);ticks(g,r*1.015,180,r*.03,BLUE,.7*s);ticks(g,r*1.02,36,r*.055,ICE,.6*s)
  arc(g,r*1.09,-1.05,.98,AMBER,.75*s,.9);ticks(g,r*1.12,150,r*.03,AMBER,.6*s,-1,.95)
  const size=Math.max(6,r*.07)
  if(name)curve(g,name.toUpperCase(),r*.8,-Math.PI/2,size,ICE,.95*s)
  curve(g,'HALO',r*.8,Math.PI/2,size,AMBER,.9*s)
  for(let i=0;i<4;i++){
   const a=-1+i*.65;g.font=`${Math.max(5.5,size*.72)}px ui-monospace,Menlo,monospace`
   g.fillStyle=i%2?AMBER:CYAN;g.globalAlpha=.75*s;g.textAlign='center'
   g.fillText(90-i*30,Math.cos(a)*r*1.19,Math.sin(a)*r*1.19+2)
  }
 }
 // The two moving rings of that dial.
 function turning(r){
  return [sheet(r*2.7,r*2.7,2,g=>{
   for(const [a,b,c] of [[.1,1.1,CYAN],[1.5,1.75,AMBER],[2.3,3.6,BLUE],[4.1,4.35,ICE],[4.6,5.9,TEAL]])arc(g,r*1.23,a,b,c,.75,1.3)
   ticks(g,r*1.28,130,r*.035,BLUE,.6);arc(g,r*1.31,0,TAU,DEEP,.7,.6)
   star(g,Math.cos(5.9)*r*1.23,Math.sin(5.9)*r*1.23,Math.min(9,r*.09),true)
   for(const a of [.6,2.9,4.9]){g.globalAlpha=.9;g.fillStyle=ICE;g.beginPath();g.arc(Math.cos(a)*r*1.31,Math.sin(a)*r*1.31,1.4,0,TAU);g.fill()}
  }),sheet(r*1.5,r*1.5,2,g=>{
   arc(g,r*.71,0,TAU,BLUE,.4,.6);ticks(g,r*.7,72,r*.03,CYAN,.75)
   for(let i=0;i<3;i++)arc(g,r*.715,i*2.1,i*2.1+.9,i===1?AMBER:ICE,.85,1.5)
  })]
 }
 // A ruled sheet that a wave runs through, with its two traces.
 function wavefield(g,x,y,w,h){
  const at=(u,v)=>[x+u*w+v*16,y-h*(.42*Math.sin(u*9+.6)*Math.sin(Math.PI*u)**1.3*(1-v*.55)+.1*Math.sin(u*17))-v*h*.42]
  g.save();g.globalCompositeOperation='lighter';g.lineWidth=.6
  for(let j=0;j<=(lite?6:16);j++){const v=j/(lite?6:16);g.beginPath();for(let i=0;i<=90;i++)g.lineTo(...at(i/90,v));g.strokeStyle=TEAL;g.globalAlpha=.5*(1-v*.65);g.stroke()}
  for(let i=0;i<=70;i++){g.beginPath();for(let j=0;j<=8;j++)g.lineTo(...at(i/70,j/8));g.strokeStyle=i%7?TEAL:CYAN;g.globalAlpha=.34;g.stroke()}
  for(const [shift,color,width] of [[.035,AMBER,1.1],[0,'#e6fbff',1.5]]){
   g.beginPath();for(let i=0;i<=120;i++)g.lineTo(...at(Math.max(0,i/120-shift),0).map((n,k)=>k?n:n+shift*w));g.strokeStyle=color;g.globalAlpha=.9;g.lineWidth=width;g.stroke()
  }
  g.restore()
 }

 // The middle of something in the panel, whatever animation it is in just now.
 function spot(node){
  let x=node.offsetWidth/2,y=node.offsetHeight/2
  for(;node&&node!==tree;node=node.offsetParent){x+=node.offsetLeft;y+=node.offsetTop}
  return [x,y]
 }
 function layers(){
  if(rotors)return
  rotors=element(tree,'div');lit=element(tree,'div')
  for(const box of [rotors,lit]){box.className='instrument';box.setAttribute('aria-hidden','true')}
  rotors.classList.add('rotors');lit.classList.add('lit')
  flash=[false,true].map(warm=>sheet(260,72,2,g=>star(g,0,0,36,warm)))
  wave=sheet(120,120,2,g=>{arc(g,52,0,TAU,ICE,.9,1.4);arc(g,46,0,TAU,BLUE,.6,.8);ticks(g,56,90,4,CYAN,.7)})
  spark=sheet(60,24,2,g=>star(g,0,0,12))
  lit.append(...flash,wave)
 }
 function field(){
  if(!open())return
  layers()
  const all=[contours,dust,rotors,lit],page=halo.dataset.page
  for(const layer of all)layer.style.height='0px'
  const w=tree.clientWidth,h=tree.scrollHeight
  for(const layer of all)layer.style.height=h+'px'
  if(!w||!h)return
  const row=halo.querySelector('article'),orbit=row.querySelector('.orbit,.hp-art')
  const [mx,my]=spot(row),middle=orbit?spot(orbit):[mx,my]
  const live=row.classList.contains('hp'),sign=[page,w,h,middle,my,live,lite,devicePixelRatio].join()
  if(sign!==drawn){
   drawn=sign;fieldWidth=w;fieldHeight=h
   const ratio=Math.min(lite?1:2,devicePixelRatio||1,Math.sqrt(1300000/(w*h)))
   for(const layer of [contours,dust]){
    layer.width=Math.ceil(w*ratio);layer.height=Math.ceil(h*ratio)
    layer.getContext('2d').setTransform(ratio,0,0,ratio,0,0)
   }
   woven=[];cancelAnimationFrame(loom)
   paint(contours.getContext('2d'),page,w,h,middle,my,orbit,row)
   loom=requestAnimationFrame(weave)
  }
  rotors.classList.toggle('turning',!calm())
  const now=performance.now(),from=pressed&&now-pressed.at<700&&pressed.spot;pressed=null
  if(shown!==session){shown=session;boot()}
  else if(from)trail(from,hero,page==='Assistant')
 }
 function paint(g,page,w,h,[cx,cy],my,orbit,row){
  let r=Math.min(w*.4,h*1.02)
  hero=[cx,cy]
  if(page==='Wrist'){
   // Nothing but the dial, whole, on a dark disc of its own that fades out before the edge.
   r=Math.min(cy,h-cy,w/2)/1.37
   g.save();g.translate(cx,cy)
   glow(g,0,0,r*1.36,[[0,'#050d18'],[.72,'#050d18f0'],[1,'#050d1800']]);dial(g,r,page);g.restore()
   return rings(r)
  }
  table(g,w,h)
  if(page==='Assistant'&&!row.classList.contains('hp')){
   // The ridge, with a handle of light on its top.
   const base=Math.max(h*.5,my+row.offsetHeight*.16)
   const top=[w*.5+w*.44*.1,base-h*.27];hero=top;r=h*.2
   for(let i=0;i<4;i++){g.save();g.translate(w*.52,base+h*.06);arc(g,w*(.36+i*.035),0,TAU,i===1?AMBER:DEEP,i===1?.5:.7,i===1?1:.7,i===2?[1,4]:[],.17);g.restore()}
   strands(g,top,[-12,h*.12],11,46,ICE,DEEP,.5);strands(g,top,[w+12,h*.16],13,54,PALE,RUST,.6)
   g.save();g.translate(...top);dial(g,r,'',.85);g.restore()
   silk(g,{x:w*.5,y:base+h*.09,w:w*.88,h:h*.37,peak:.1,seed:1.2})
   star(g,...top,30)
  }else if(orbit){
   // The dial stands around the clock or the record.
   r=Math.min(orbit.offsetWidth*1.32,h*.52)
   if(page==='Music'&&!row.classList.contains('hp'))wavefield(g,cx+r*.7,cy+h*.1,w-cx-r*.7-26,h*.42)
   silk(g,{x:w*.5,y:h*.8,w:w*1.04,h:h*.36,peak:page==='Music'?.55:-.62,seed:3,alpha:.8})
   if(page!=='Music')silk(g,{x:w*.5,y:h*.8,w:w*1.04,h:h*.3,peak:.66,seed:.4,alpha:.7})
   g.save();g.translate(cx,cy);dial(g,r,page==='Music'?'':page);g.restore()
  }else{
   // Behind a row of tiles: a wide disc whose rings show beside them, and silk below.
   g.save();g.translate(cx,cy);dial(g,r,'',.8)
   for(const side of [0,Math.PI]){
    g.save();g.rotate(side)
    arc(g,r*1.36,-.3,.3,CYAN,.7,1.2);ticks(g,r*1.4,260,r*.03,BLUE,.8,-.34,.34);g.restore()
   }
   g.restore()
   const top=silk(g,{x:w*.5,y:h*.83,w:w*1.06,h:h*({Devices:.42,Spaces:.5}[page]||.46),peak:{Devices:.72,Spaces:-.7}[page]??.74,seed:{Devices:.4,Spaces:2.1}[page]??4})
   silk(g,{x:w*.5,y:h*.86,w:w*1.06,h:h*.26,peak:{Spaces:.7}[page]??-.72,seed:5,alpha:.75})
   star(g,top[0],top[1],15,true)
  }
  // A few loose points keep the empty glass alive.
  for(let i=1;i<90;i++){
   g.globalAlpha=i%7?.25:.7;g.fillStyle=i%4?CYAN:AMBER
   g.fillRect((i*.618034%1)*w,(i*i*.41421%1)*h,i%7?.8:1.4,i%7?.8:1.4)
  }
  g.globalAlpha=1
  rings(r)
 }
 function rings(r){
  rotors.replaceChildren(...turning(r))
  for(const c of rotors.children){c.style.left=hero[0]+'px';c.style.top=hero[1]+'px'}
 }

 function move(node,frames,options){
  if(!node.animate)return
  const m=node.animate(frames,options);moves.push(m)
  m.onfinish=m.oncancel=()=>{moves=moves.filter(n=>n!==m)}
 }
 function flare([x,y],warm,big,time){
  const a=flash[+warm]
  for(const n of [a,wave]){n.style.left=x+'px';n.style.top=y+'px'}
  move(a,[{opacity:0,transform:'scale(.2,.5)'},{opacity:1,transform:`scale(${big})`,offset:.22},{opacity:0,transform:`scale(${big*1.5},.15)`}],{duration:time,easing:'ease-out'})
  move(wave,[{opacity:.9,transform:'scale(.1)'},{opacity:0,transform:`scale(${big})`}],{duration:time,easing:'cubic-bezier(.1,.7,.3,1)'})
 }
 // Opening: the core lights, the rings run out from it, the panel settles. It takes 640 ms and catches no taps.
 function boot(){
  if(calm()||!open())return
  layers()
  flare(hero,false,2,640)
  for(const [i,c] of [...rotors.children].entries())move(c,[{opacity:0,scale:.2},{opacity:1,scale:1}],{duration:540,delay:i*70,easing:'cubic-bezier(.12,.8,.25,1)',fill:'backwards'})
  move(contours,[{opacity:0},{opacity:1}],{duration:460,delay:60,easing:'ease-out',fill:'backwards'})
  move(tree,[{translate:'0 12px',scale:.965},{translate:'0 0',scale:1}],{duration:440,easing:'cubic-bezier(.16,1.1,.3,1)'})
  emitDust(...hero,true)
 }
 const point=p=>Array.isArray(p)?p:fieldPoint(p)
 // A light on a button or a point [x,y] of the panel. hot: it is pressed, not only pointed at.
 function burst(at,hot=true){
  if(!at||!open())return
  const p=point(at),now=performance.now()
  if(hot){
   const again=pressed&&now-pressed.at<400&&Math.hypot(p[0]-pressed.spot[0],p[1]-pressed.spot[1])<30
   pressed={spot:p,at:now};if(again)return
  }
  if(calm())return
  layers();flare(p,!hot,hot?1:.6,hot?420:340)
  emitDust(p[0],p[1])
 }
 // Light that runs from one element or point to another, behind the buttons.
 function trail(from,to,warm=true){
  if(calm()||!from||!to||!open())return
  layers();trails=[...trails.slice(-2),{a:point(from),b:point(to),warm,born:performance.now()}]
  if(!dustFrame)dustFrame=requestAnimationFrame(moveDust)
 }
 // One frame of the trails for moveDust. True while there is more to draw.
 function frame(g,now){
  trails=trails.filter(t=>now-t.born<680)
  if(!trails.length)return false
  g.save();g.globalCompositeOperation='lighter';g.lineCap='round'
  for(const {a,b,warm,born} of trails){
   const t=Math.max(0,(now-born)/680),head=1-(1-Math.min(1,t/.62))**3,tail=Math.max(0,(t-.22)/.78)**1.6
   const dx=b[0]-a[0],dy=b[1]-a[1],far=Math.hypot(dx,dy)||1,bow=Math.min(70,far*.32)*(dx<0?-1:1)
   const along=(u,k)=>{const s=Math.sin(Math.PI*u)*(bow+k*9);return [a[0]+dx*u+dy/far*s,a[1]+dy*u-dx/far*s]}
   for(let k=-3;k<=3;k++){
    g.strokeStyle=k%2?(warm?AMBER:CYAN):k?(warm?PALE:BLUE):'#fff';g.lineWidth=k?.8:1.5
    g.globalAlpha=(k?.55:.9)*(1-t**4);g.beginPath()
    for(let i=0;i<=16;i++)g.lineTo(...along(tail+(head-tail)*i/16,k))
    g.stroke()
   }
   const [x,y]=along(head,0),size=1.5-t*.7
   g.globalAlpha=1-t**3;g.drawImage(spark,x-30*size,y-12*size,60*size,24*size)
  }
  g.restore();return true
 }
 function stop(){
  trails=[];rotors?.classList.remove('turning')
  if(woven.length){cancelAnimationFrame(loom);woven=[];drawn=''} // unfinished, so draw it again next time
  for(const m of moves.splice(0))m.cancel()
 }
 document.addEventListener('visibilitychange',()=>{if(!document.hidden&&rotors&&open())rotors.classList.toggle('turning',!calm())})
 Halo.fx={field,burst,trail,boot,stop,frame}
}
