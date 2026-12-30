import * as T from './three.module.min.js'
import {controls} from '../input/pull.js'
import {createGame,command,preview,step,stray} from '../rules/index.js'
import {gun,near,ready,stationOf} from '../rules/stations.js'
import {reach,rise,strength} from '../rules/shots.js'
import {wrist} from './map.js'
import {PACKED,atHome,barred,kept} from '../rules/research.js'
import {BASE,TECH,WEAPONS,spec} from '../rules/settings.js'
import {terrain} from './terrain.js'
import {simpler} from './shapes.js'
import {BEGIN,STEPS,effects,governor} from './effects.js'
import {armory} from './armory.js'
import {sound} from './sound.js'

// Every colour, word, model, effect and sound comes from the skin. Only the chosen one is loaded.
const skins={warfare:()=>import('./skins/warfare/skin.js')}
const share={low:.4,medium:.75,high:1}, looks=['auto','low','medium','high']
let reached=BEGIN                                 // the step automatic quality settled on, kept until the page reloads
const modes=['easy','normal','hard','friend'], modeNames={easy:'Easy',normal:'Normal',hard:'Hard',friend:'2 players'}

export async function mount(root, room) {
  const skin=(await (Object.hasOwn(skins,room.skin) ? skins[room.skin] : skins.warfare)()).default
  if (!root.isConnected) return null
  const {words}=skin
  let first=0, level=room.test ? 'friend' : 'easy', fresh=true, banked=false
  const armoury=armory(root,skin,{
    start(){
      if (fresh && level+JSON.stringify(armoury.loadout())===packed) fresh=false      // the islands behind the armory are still unplayed
      else renew()
      armoury.hide()
    },
    back:()=>armoury.hide(),
    rival(){difficulty.click();return rivalName()}
  })
  let packed
  const create=()=>{
    const loadout=armoury.loadout()
    packed=level+JSON.stringify(loadout)
    return createGame({size:4,test:!!room.test,seed:crypto.getRandomValues(new Uint32Array(1))[0],first,
    teams:[{name:words.teams[0],loadout},level==='friend' ? {name:words.teams[1],loadout} : {name:words.teams[1],computer:true,level}]})
  }
  let state=create()
  const unit=()=>state.units.find(u=>u.id===state.active) || state.units[0]
  const playable=()=>!armoury.open && state.phase==='aim' && !state.teams[unit().team].computer
  const fire=aim=>({type:'fire',id:state.active,...aim})
  const send=cmd=>playable() && command(state,{id:state.active,...cmd})
  const reduced = matchMedia('(prefers-reduced-motion: reduce)')
  const renderer = new T.WebGLRenderer({antialias:true})
  const canvas = renderer.domElement
  root.prepend(canvas)
  const scene = new T.Scene(), camera = new T.PerspectiveCamera(52,1,.1,170)
  const backdrop=skin.backdrop(scene,renderer), ground=skin.ground()
  let tier='high'
  // Nearest first, so that ground hidden behind other ground is not worked out in vain.
  const apart=o=>o.userData.middle ? o.userData.middle.distanceToSquared(camera.position) : 0
  renderer.setOpaqueSort((a,b)=>a.renderOrder-b.renderOrder || apart(a.object)-apart(b.object) || a.material.id-b.material.id || a.z-b.z || a.id-b.id)
  let land=terrain(scene,state.terrain,ground.level(tier))
  const style=document.createElement('style')
  style.textContent=skin.css
  root.append(style)
  const element=(name,parent=root,tag='span')=>{
    const e=document.createElement(tag)
    e.className=name
    parent.append(e)
    return e
  }
  let fort=skin.base?.(scene,land.solid,state.terrain.plan,state.wood)
  const shade=new T.CircleGeometry(.46,20).rotateX(-Math.PI/2)
  const shadeMaterial=new T.MeshBasicMaterial({color:0,transparent:true,opacity:.2,depthWrite:false})
  const actors=state.units.map(u=>{
    const model=skin.operator(u.team), plain=simpler(()=>skin.operator(u.team)), shadow=new T.Mesh(shade,shadeMaterial), mark=element('mark',root,'div')
    mark.style.setProperty('--team',skin.teams[u.team].css)
    const name=element('',mark), bar=element('',mark,'u'), hurt=element('',mark,'em')
    name.textContent=u.id.toUpperCase()
    shadow.position.y=.05
    model.root.add(shadow)
    scene.add(model.root,plain.root)
    plain.root.traverse(o=>{o.castShadow=false})       // a soft round shadow is enough that far away
    plain.root.add(shadow.clone())
    return {...model,plain,shadow,mark,name,bar,hurt,stride:0,hurtFor:0}
  })
  const guns=state.stations.map(s=>{          // every map has the same big weapons, in the same order
    const model=skin.station(s.weapon), plain=simpler(()=>skin.station(s.weapon)), tag=element('tag',root,'div')
    scene.add(model.root,plain.root)
    return {...model,plain,id:s.id,tag}
  })
  const posts=state.bases.map(b=>{            // the two bases stand in much the same place on every map
    const model=skin.hq(b.team), mark=element('mark base',root,'div')
    model.castShadow=model.receiveShadow=true
    mark.style.setProperty('--team',skin.teams[b.team].css)
    const name=element('',mark), bar=element('',mark,'u'), hurt=element('',mark,'em')
    name.textContent=words.baseName
    scene.add(model)
    return {model,mark,name,bar,hurt,hurtFor:0,walls:0}
  })
  const big=()=>!!WEAPONS[unit().weapon].station
  const ring=new T.Mesh(new T.TorusGeometry(.72,.045,6,32),new T.MeshBasicMaterial({color:skin.aim.active,toneMapped:false}))
  ring.rotation.x=Math.PI/2
  // The same ring once more where something stands in front of it. It is painted after the ground and before the operators,
  // so it shows through walls but not over the operator's own legs.
  const through=new T.Mesh(ring.geometry,new T.MeshBasicMaterial({color:skin.aim.active,toneMapped:false,depthFunc:T.GreaterDepth,depthWrite:false}))
  through.renderOrder=.3
  through.userData.middle=new T.Vector3()
  ring.add(through)
  for (const a of actors) a.root.traverse(o=>{o.renderOrder=.5})
  const shots=skin.shots()
  for (const [name,model] of Object.entries(shots)) {
    model.visible=false
    model.castShadow=true
    shots[name]=Array.from({length:spec(name,3).fan?.length||1},(_,i)=>i ? model.clone() : model)
    scene.add(...shots[name])
  }
  const fx=effects(scene,skin.effects,()=>reduced.matches), audio=sound(skin.sounds)
  const wake=()=>audio.wake()     // iPhones allow sound only from inside a finished tap
  root.addEventListener('pointerup',wake)
  root.addEventListener('click',wake)
  // The rules cap flight at 1800 steps and sample the preview every third step.
  // Reuse one GPU buffer while dragging instead of reallocating every hand frame.
  const path=new T.BufferGeometry()
  const points=new T.BufferAttribute(new Float32Array(3*604),3).setUsage(T.DynamicDrawUsage)
  path.setAttribute('position',points)
  const line=new T.Points(path,new T.PointsMaterial({color:skin.aim.line,size:5*Math.min(2,devicePixelRatio),sizeAttenuation:false,toneMapped:false}))
  const goal=new T.Mesh(new T.RingGeometry(.5,.62,32).rotateX(-Math.PI/2),new T.MeshBasicMaterial({color:skin.aim.line,side:T.DoubleSide,depthTest:false,toneMapped:false}))
  goal.visible=line.visible=false
  line.frustumCulled=false
  let range=0, guide=null
  const way=new T.Mesh(new T.RingGeometry(.2,.42,4).rotateX(-Math.PI/2),new T.MeshBasicMaterial({color:0xffd23c,side:T.DoubleSide,depthTest:false,toneMapped:false}))
  way.visible=false                            // where the operator is walking to
  scene.add(line,ring,goal,way)
  let yaw=0, desired=0, tilt=.31, aim, lastTurn='', puff=0, boom=1
  const focus=new T.Vector3(), offset=new T.Vector3(), target=new T.Vector3()
  const ray=new T.Raycaster(), point=new T.Vector3()
  const get=s=>root.querySelector(s)
  const drop=element('drop',root,'div')          // shown in the corner while aiming: let go here and nothing is fired
  drop.hidden=true
  drop.textContent=words.cancel
  // A window on the place where the shot will land, only while aiming. A second camera draws it into a picture, which is laid over the canvas.
  const peek=element('peek',root,'div'), peekText=element('',peek,'b'), eye=new T.PerspectiveCamera(50,1.5,.1,200), shotAt=new T.Vector3()
  peek.hidden=true
  const film=new T.WebGLRenderTarget(8,8,{type:T.HalfFloatType}), sheet=new T.Scene(), flat=new T.OrthographicCamera(-1,1,1,-1,0,1)
  sheet.add(new T.Mesh(new T.PlaneGeometry(2,2),new T.MeshBasicMaterial({map:film.texture,depthTest:false,fog:false})))
  const zone=new T.Mesh(new T.RingGeometry(.96,1,48).rotateX(-Math.PI/2),new T.MeshBasicMaterial({color:skin.aim.line,side:T.DoubleSide,depthTest:false,toneMapped:false}))
  zone.visible=false
  zone.renderOrder=3
  scene.add(zone)
  let beat=0
  function glimpse() {
    const on=!!aim && !!guide
    if (peek.hidden===on) { peek.hidden=!on; root.classList.toggle('aiming',on); beat=0 }
    if (!on) return
    const lands=guide.lands, {from,to}=guide, blast=strength(state,unit(),unit().weapon).blast
    peek.classList.toggle('off',!lands)
    if (!lands) { label(peekText,words.peek.off); beat=0; return }
    const hit=[...state.units.filter(u=>u.alive && reach(u,to.x,to.y,to.z)<blast).map(u=>u.id.toUpperCase()+(u.team===unit().team ? words.peek.own : '')),
      ...state.bases.filter(b=>b.alive && Math.hypot(Math.max(0,Math.abs(to.x-b.x)-BASE.x),Math.max(0,Math.abs(to.z-b.z)-BASE.z),Math.max(0,b.y-to.y,to.y-b.y-BASE.height))<blast).map(b=>words.peek.base+(b.team===unit().team ? words.peek.own : ''))]
    label(peekText,hit.length ? words.peek.hits(hit.join(', ')) : words.peek.clear)
    const r=peek.getBoundingClientRect(), c=canvas.getBoundingClientRect(), w=peek.clientWidth, h=peek.clientHeight
    if (beat++%3===0) {                       // every third frame is enough, and spares the battery
      const pw=Math.round(w*renderer.getPixelRatio()), ph=Math.round(h*renderer.getPixelRatio())
      if (film.width!==pw || film.height!==ph) { film.setSize(pw,ph); eye.aspect=w/h; eye.updateProjectionMatrix() }
      const dx=from.x-to.x, dz=from.z-to.z, d=Math.hypot(dx,dz) || 1, back=blast+3.5, up=blast+2
      let free=1                               // nearer when rock is in the way
      for (let s=.15;s<=1;s+=.05) if (land.solid(to.x+dx/d*back*s,to.y+.6+up*s,to.z+dz/d*back*s)) { free=Math.max(.25,s-.12); break }
      eye.position.set(to.x+dx/d*back*free,to.y+.6+up*free,to.z+dz/d*back*free)
      eye.lookAt(shotAt.set(to.x,to.y+.4,to.z))
      zone.position.copy(to).y+=.1
      zone.scale.setScalar(blast)
      zone.visible=true
      line.visible=false                       // the arc would hide the target
      renderer.setRenderTarget(film)
      renderer.render(scene,eye)
      renderer.setRenderTarget(null)
      zone.visible=false
      line.visible=true
    }
    const x=r.left-c.left+peek.clientLeft, y=c.bottom-r.bottom+peek.clientTop
    renderer.autoClear=false
    renderer.setScissorTest(true)
    renderer.setViewport(x,y,w,h)
    renderer.setScissor(x,y,w,h)
    renderer.render(sheet,flat)
    renderer.setScissorTest(false)
    renderer.setViewport(0,0,c.width,c.height)
    renderer.autoClear=true
  }
  // The joystick: push it and the operator walks that way as seen from the camera, which turns along. Let go and they stop.
  const stick=element('stick',root,'div'), knob=element('',stick,'b')
  stick.setAttribute('aria-hidden','true')       // tapping the ground or the wrist map does the same
  let push=null, thumb=null, asked=0, driven=null
  function steer(x,y) {
    if (x===null) push=null
    else {
      const r=stick.getBoundingClientRect(), half=r.width/2, dx=(x-r.left-half)/half, dy=(y-r.top-half)/half, far=Math.hypot(dx,dy)
      push=far<.22 ? null : {x:dx/far,y:dy/far}
      knob.style.transform=`translate(${dx/Math.max(1,far)*half*.55}px,${dy/Math.max(1,far)*half*.55}px)`
    }
    if (x===null) knob.style.transform=''
  }
  stick.onpointerdown=e=>{ if (thumb!==null || input.frozen()) return; thumb=e.pointerId; stick.setPointerCapture(thumb); steer(e.clientX,e.clientY) }
  stick.onpointermove=e=>{ if (e.pointerId===thumb) steer(e.clientX,e.clientY) }
  stick.onpointerup=stick.onpointercancel=stick.onlostpointercapture=e=>{ if (e.pointerId===thumb) { thumb=null; steer(null) } }
  function drive(now,dt) {
    stick.classList.toggle('off',!playable() || input.frozen())
    if (driven && (!push || driven!==state.active)) {         // stop where they stand
      if (driven===state.active) send({type:'walk',x:unit().x,z:unit().z})
      driven=null
    }
    if (!push || !playable() || input.frozen()) return
    desired-=push.x*dt*1.1
    if (now-asked<90) return
    asked=now
    const ahead=2, s=Math.sin(yaw), c=Math.cos(yaw)
    const result=send({type:'walk',x:unit().x+(push.x*c+push.y*s)*ahead,z:unit().z+(push.y*c-push.x*s)*ahead})
    if (result?.ok) driven=state.active
    else if (result?.reason==='no-walk-left') { room.message(words.refused['no-walk-left']); asked=now+2500 }
  }
  const cursor=get('i'), status=get('output'), action=get('strong')
  const health=element('',status), windName=element('',status), arrow=element('dial',status), clock=element('',status)
  arrow.textContent='→'
  windName.textContent=words.wind
  const timer=element('clock')
  function announce(team) {
    root.querySelector('.scan')?.remove()
    const scan=element('scan',root,'div')
    scan.style.setProperty('--team',skin.teams[team].css)
    element('',scan,'b').textContent=state.teams[team].name
    scan.lastChild.onanimationend=()=>scan.remove()
  }
  const weapons=Object.keys(WEAPONS).map(name=>{
    const b=document.createElement('button')
    b.dataset.weapon=name
    b.innerHTML=skin.icons[name]
    b.append(words.weapons[name])
    if (WEAPONS[name].station) b.dataset.big=''
    b.onclick=()=>{
      const reason=!input.frozen() && send({type:'weapon',name})?.reason
      if (reason) room.message(words.refused[reason]||'')
    }
    get('footer').append(b)
    return b
  })
  // One button for each operator of the team whose turn it is, with their health. A tap gives them the turn.
  const squad=element('squad',root,'div'), picks=[0,1,2,3].map(n=>{
    const b=element('',squad,'button'), name=element('',b), bar=element('',b,'u')
    b.onclick=()=>{
      if (input.frozen() || b.dataset.id===state.active) return
      const reason=send({type:'select',to:b.dataset.id})?.reason
      if (reason) room.message(words.refused[reason]||'')
    }
    return {b,name,bar}
  })
  function muster() {
    const team=state.teams[0].computer ? 1 : state.teams[1].computer ? 0 : unit().team, mine=state.units.filter(u=>u.team===team), busy=state.teams[team].lab?.id
    squad.style.setProperty('--team',skin.teams[team].css)
    picks.forEach(({b,name,bar},n)=>{
      const u=mine[n], id=u?.id ?? ''
      if (b.hidden!==!u) b.hidden=!u
      if (!u) return
      if (b.dataset.id!==id) { b.dataset.id=id; name.textContent=id.toUpperCase(); b.setAttribute('aria-label',words.pick(id.toUpperCase())) }
      const off=!u.alive || busy===id || !playable(), on=String(id===state.active)
      if (b.disabled!==off) b.disabled=off
      if (b.getAttribute('aria-pressed')!==on) b.setAttribute('aria-pressed',on)
      const health=(u.alive ? Math.ceil(u.health) : 0)+'%'
      if (bar.style.width!==health) bar.style.width=health
    })
  }
  const grab=element('grab',root,'button')      // take, pick up or put down a big weapon
  grab.hidden=true
  grab.onclick=()=>{
    if (input.frozen()) return
    const reason=send({type:grab.dataset.act})?.reason
    if (reason) room.message(words.refused[reason]||'')
  }
  // Research: a button beside the own base, and a small panel with the three subjects.
  const labOpen=element('labopen',root,'button'), lab=element('lab',root,'section'), subjects={}
  labOpen.textContent=words.lab.open
  labOpen.hidden=lab.hidden=true
  labOpen.onclick=()=>{ if (!input.frozen()) lab.hidden=!lab.hidden }
  const labTop=element('top',lab,'div'), labTitle=element('',labTop,'b'), labCall=element('',labTop,'button'), labBack=element('',labTop,'button')
  labTitle.textContent=words.lab.title
  const labHint=element('',labTitle,'small')
  labCall.textContent=words.lab.recall
  labCall.onclick=()=>{ if (send({type:'recall'})?.ok) lab.hidden=true }
  labBack.textContent=words.lab.back
  labBack.onclick=()=>{lab.hidden=true}
  for (const name of Object.keys(TECH)) {
    const card=element('card',lab,'div'), title=element('',card,'b'), about=element('',card,'p'), go=element('',card,'button')
    about.textContent=words.lab.about[name]
    go.dataset.research=name
    go.onclick=()=>{
      const reason=send({type:'research',name})?.reason
      if (reason) room.message(words.refused[reason]||'')
      else lab.hidden=true
    }
    const drops=PACKED.includes(name) && element('drops',card,'div'), sends=[]
    if (drops) {
      element('',drops,'small').textContent=words.lab.drop
      for (let n=0;n<state.units.length/2;n++) {
        const b=element('',drops,'button')
        b.dataset.drop=name
        b.onclick=()=>{
          const reason=send({type:'package',name,to:'ab'[unit().team]+(n+1)})?.reason
          if (reason) room.message(words.refused[reason]||'')
        }
        sends.push(b)
      }
    }
    subjects[name]={title,go,drops,sends}
  }
  const menu=document.createElement('nav')
  root.append(menu)
  function option(title,run) {
    const button=document.createElement('button')
    button.textContent=title
    button.onclick=run
    menu.append(button)
    return button
  }
  let armed=false
  const jet=option(words.jet,()=>{
    if (input.frozen() || !playable()) return
    armed=!armed && unit().jets>0
    room.message(armed ? words.jetReady : words.refused[unit().jets>0 ? '' : 'no-fuel'] || '')
  })
  function go({x,y,z}) {                   // a tapped place: walk there, or fly when the jet pack is armed
    const result=send({type:armed ? 'jet' : 'walk',x,y,z})
    if (result?.ok) armed=false
    else if (words.refused[result?.reason]) room.message(words.refused[result.reason])
  }
  // The map on the wrist: a tap is a place to go to. Under a roof there are several, so the first that can be reached counts.
  const map=wrist(root,{colours:skin.map,css:skin.teams.map(t=>t.css),label:words.map,go(spots) {
    if (input.frozen() || !playable()) return
    let reason='no-route'
    for (const p of spots) {
      const result=send({type:armed ? 'jet' : 'walk',...p})
      if (result?.ok) { armed=false; return }
      reason=result?.reason ?? reason
    }
    room.message(words.refused[reason]||'')
  }})
  map.draw(state.terrain)
  const difficulty=option('Easy',()=>{
    if (input.frozen()) return
    level=modes[(modes.indexOf(level)+1)%modes.length]
    difficulty.textContent=modeNames[level]
    if (!armoury.open) room.message('Next game · '+difficulty.textContent)
  })
  const rivalName=()=>words.armory.rival(difficulty.textContent)
  root.classList.toggle('testing',!!room.test)
  difficulty.hidden=!!room.test
  if (!room.test) armoury.show(false,rivalName())
  else { armoury.hide(); fresh=false }
  const endTurn=option(words.dig,()=>{
    if (input.frozen()) return
    input.cancel()
    send({type:'endTurn'})
  })
  option('New game',()=>{
    if (input.frozen()) return
    input.cancel()
    if (room.test) return renew()
    armoury.show(!fresh && state.phase!=='over',rivalName())
  })
  function renew() {
    land.dispose()
    fort?.dispose()
    if (!fresh) first=1-first
    fresh=banked=false
    state=create()
    land=terrain(scene,state.terrain,ground.level(tier))
    map.draw(state.terrain)
    fort=skin.base?.(scene,land.solid,state.terrain.plan,state.wood)
    backdrop.level(tier)
    lastTurn=''
    accumulator=0
    impact=null
    fx.clear()
    ;[...crates].forEach(uncrate)
    warden.rest()
    for (const a of [...actors,...posts]) a.hurtFor=0
    tilt=.31
    smooth=null
    room.message(difficulty.textContent+" · "+state.teams[first].name+" starts")
  }
  const speaker=option('Sound on',()=>{
    audio.set(!audio.on)
    speaker.textContent=audio.on ? 'Sound on' : 'Sound off'
  })
  const lookButton=option('Graphics',()=>{
    setLook(looks[(looks.indexOf(choice)+1)%looks.length])
    try { localStorage.setItem('splice-sky-quality',choice) } catch {}
  })
  const actor=()=>actors[state.units.indexOf(state.phase==='over' && state.units.find(u=>u.alive) || unit())]
  const place=new T.Vector3()
  const handle=()=>place.copy(playable() && big() ? stationOf(state,unit()) : actor().root.position)      // what is pulled to aim
  function project() {
    point.copy(handle())
    point.y+=.8
    point.project(camera)
    return {x:(point.x+1)*canvas.clientWidth/2,y:(1-point.y)*canvas.clientHeight/2}
  }
  function ringed(x,y) {                         // anywhere on or inside the ring as it looks on the screen, walls or not
    if (!ring.visible) return false
    let inside=false, last
    for (let i=0;i<=24;i++) {
      const a=i/24*Math.PI*2
      point.set(ring.position.x+Math.cos(a)*.8*ring.scale.x,ring.position.y,ring.position.z+Math.sin(a)*.8*ring.scale.x).project(camera)
      if (point.z>1) return false
      const now=[(point.x+1)*canvas.clientWidth/2,(1-point.y)*canvas.clientHeight/2]
      if (last && now[1]>y!==last[1]>y && x<(last[0]-now[0])*(y-now[1])/(last[1]-now[1])+now[0]) inside=!inside
      last=now
    }
    return inside
  }
  const input=controls({
    hit(x,y) {
      const under=document.elementFromPoint(x,y), b=under?.closest('button')
      if (map.el.contains(under)) return ()=>map.tapped(x,y)
      if (b && root.contains(b)) return ()=>b.click()
      if (!playable()) return null
      if (stick.contains(under)) return 'stick'
      const p=project()
      if (Math.hypot(x-p.x,y-p.y)<36 || ringed(x,y)) return 'actor'
      ray.setFromCamera({x:x/canvas.clientWidth*2-1,y:1-y/canvas.clientHeight*2},camera)
      return ray.intersectObjects([...land.meshes.values()],false)[0]?.point
    },
    cursor(h) {
      cursor.hidden=!h
      if (h) cursor.style.transform=`translate(${h.x}px,${h.y}px)`
    },
    preview(value) {
      aim=value && {...value,pitch:rise(unit().weapon,value.pitch)}
      goal.visible=line.visible=!!aim
      if (!aim) return
      const arc=preview(state,fire(aim))
      const count=Math.min(points.count,arc.length)
      const last=arc.at(-1)
      goal.visible=!!last && last.y>0
      if (last) goal.position.copy(last).y+=.08
      goal.scale.setScalar(1+stray(state,unit())*Math.hypot(last?.x-unit().x || 0,last?.z-unit().z || 0)*1.6)     // how far it may stray
      const from=gun(state,unit())
      guide=last && {from,to:last,lands:last.y>0,colour:'#'+line.material.color.getHexString()}
      range=last ? Math.hypot(last.x-from.x,last.z-from.z) : 0
      for (let i=0;i<count;i++) points.setXYZ(i,arc[i].x,arc[i].y,arc[i].z)
      path.setDrawRange(0,count)
      points.needsUpdate=true
    },
    steer:(x,y)=>{ if (x!==null || thumb===null) steer(x,y) },
    away(x,y) {
      const r=drop.getBoundingClientRect(), over=!drop.hidden && x>r.left-8 && x<r.right+8 && y>r.top-8 && y<r.bottom+8
      drop.classList.toggle('over',over)
      return over
    },
    heading:()=>yaw+Math.PI,
    look(dx,dy) {
      desired+=dx
      tilt=T.MathUtils.clamp(tilt+dy,.16,1.25)
    },
    fire:aim=>send(fire(aim)),
    walk:go
  })
  canvas.onpointerdown=e=>{
    if (input.frozen()) return input.cancel()     // a second finger drops the shot as well
    canvas.setPointerCapture(e.pointerId)
    input.begin(e.pointerId,e.clientX,e.clientY,e.timeStamp)
  }
  canvas.onpointermove=e=>input.move(e.pointerId,e.clientX,e.clientY,e.timeStamp)
  canvas.onpointerup=e=>input.end(e.pointerId,e.timeStamp)
  canvas.onpointercancel=input.cancel
  let previous, smooth, impact, cast
  function turn(h,v,t) {
    if (smooth && t<=smooth.h.time) return
    const next=room.filter(smooth,h,v,t)
    if (smooth && !input.frozen()) {
      desired-=(next.h.pos-smooth.h.pos)*Math.PI/180
      tilt=T.MathUtils.clamp(tilt-(next.v.pos-smooth.v.pos)*Math.PI/180,.16,1.25)
    }
    smooth=next
  }
  let shake=0, warden=governor(reached), choice='auto', ratio=1
  let flame=0, flicker=0
  const crates=[]
  function uncrate(c) {
    crates.splice(crates.indexOf(c),1)
    scene.remove(c.model)
    c.model.geometry.dispose()
    c.model.material.dispose()
  }
  const seen=new T.Vector3()                  // where the camera was a frame ago
  let pace=0
  let accumulator=0, frame, width, height, frames=0, start=performance.now(), fps=0
  function setTier(name) {
    tier=name
    land.wear(ground.level(name))
    backdrop.level(name)
    fx.share=share[name]
  }
  function setLook(name) {                     // auto, or one level that then stays
    choice=name
    const [level,most]=name==='auto' ? STEPS[warden.step] : [name,1.25]
    ratio=Math.min(most,devicePixelRatio)
    width=0
    if (level!==tier || !settled) setTier(level)
    settled=true
    lookButton.textContent='Graphics '+name
  }
  let settled=false
  try { if (looks.includes(localStorage.getItem('splice-sky-quality'))) choice=localStorage.getItem('splice-sky-quality') } catch {}
  setLook(choice)
  const earned=()=>state.teams.filter(t=>!t.computer).reduce((most,t)=>Math.max(most,t.points),0)
  function happened(event) {
    const {type}=event, i=state.units.findIndex(u=>u.id===event.id), u=state.units[i]
    if (type==='exploded') {
      impact=new T.Vector3().copy(event)
      const look=skin.effects[event.weapon+'Blast'] ? event.weapon+'Blast' : type
      skin.effects[look].ring.to=event.radius
      fx.play(look,event)
      if (look!==type) audio.play(look)
      if (!reduced.matches) shake=.32
    }
    if (type==='fired') {
      const speed=Math.hypot(event.vx,event.vy,event.vz)||1
      fx.play(type,{x:event.x+event.vx/speed*.7,y:event.y+event.vy/speed*.7,z:event.z+event.vz/speed*.7})
    }
    if (event.fell) {
      for (const at of event.fell) fx.play('fell',at)
      audio.play('fell')
    }
    if (type==='wood') {
      fort?.change(event)
      if (event.state==='gone') fx.play('fell',event)
    }
    if (type==='station') {
      if (event.what==='lost') fx.play('broken',event)
      if (event.what==='taken') room.message(words.taken(state.teams[u.team].name,words.weapons[event.weapon]))
    }
    if (event.carve && state.shots.some(s=>s.bore)) {
      fx.play('dig',event.carve)
      audio.play('dig')
    }
    if (type==='lab' && event.name) room.message(words.lab.began(state.teams[event.team].name,words.lab.names[event.name]))
    if (type==='package') {
      const team=state.units.find(u=>u.id===event.id).team, model=skin.crate(team)
      model.castShadow=model.receiveShadow=true
      model.position.set(event.x+.8,event.y+14,event.z)
      scene.add(model)
      crates.push({model,ground:event.y,wait:2.5})
      room.message(words.lab.dropped(event.id.toUpperCase(),words.lab.names[event.name]))
    }
    if (type==='researched') {
      room.message(words.lab.told(state.teams[event.team].name,words.lab.names[event.name],event.step,event.of))
      if (event.name==='nuke' && event.step===event.of) {
        const b=state.bases[1-event.team]
        impact=new T.Vector3().copy(b)
        fx.play('nuke',{x:b.x,y:b.y+2,z:b.z})
        audio.play('nuke')
        if (!reduced.matches) shake=1
      }
    }
    if (type==='baseHit') {
      const p=posts[event.team]
      p.hurt.textContent='−'+event.amount
      p.hurtFor=1.4
      if (!event.health) {
        for (const up of [.5,1.6,2.6]) fx.play('broken',{x:event.x,y:event.y+up,z:event.z})
        fx.play('exploded',{x:event.x,y:event.y+1.5,z:event.z})
        audio.play('exploded')
        room.message(words.baseLost(state.teams[event.team].name))
      }
    }
    if (type==='damaged') {
      actors[i].hurt.textContent='−'+Math.round(event.amount)
      actors[i].hurtFor=1.4
      fx.play(type,{x:u.x,y:u.y+1,z:u.z})
    }
    if (type==='died') {
      fx.play(type,{x:u.x,y:u.y+.8,z:u.z})
      room.message(event.id.toUpperCase()+' · '+words.causes[event.cause])
    }
    if (type==='gameOver' && !banked) {
      banked=true
      if (!room.test) armoury.earn(earned())
    }
    if (type==='selected') fx.play('turnStarted',{x:u.x,y:u.y+.1,z:u.z})
    if (type==='turnStarted') {
      fx.play(type,{x:u.x,y:u.y+.1,z:u.z})
      announce(event.team)
      if (event.turn>1 && !state.teams.some(t=>t.computer)) room.message(words.pass(state.teams[event.team].name))
    }
    if (type!=='wood' || event.state==='burning') audio.play(type)
  }
  const label=(el,text)=>{if(el.textContent!==text)el.textContent=text}
  function render(now) {
    const dt=Math.min(.1,(now-(previous??now))/1000)
    previous=now
    input.tick(now)
    drive(now,dt)
    if (drop.hidden===input.frozen()) { drop.hidden=!input.frozen(); drop.classList.remove('over') }
    accumulator=armoury.open ? 0 : Math.min(5/60,accumulator+dt)       // the game waits while the armory is open
    const changed=new Set()
    while (accumulator>=1/60) {
      accumulator-=1/60
      let blast=false
      for (const event of step(state)) {
        if (event.type==='terrainChanged') for (const id of event.chunks) changed.add(id)
        if (event.type==='exploded') blast=true
        if (event.carve && blast) land.burn(event.carve)      // a tunnel is dug, not burnt
        happened(event)
      }
    }
    if (changed.size) {
      changed.forEach(id=>land.rebuild(id))
      land.relight(changed)
      map.draw(state.terrain)
      for (const {at} of fort?.settle()||[]) fx.play('broken',at)
    }
    land.tick(2)
    if (width!==root.clientWidth || height!==root.clientHeight) {
      width=root.clientWidth
      height=root.clientHeight
      renderer.setPixelRatio(ratio)
      renderer.setSize(width,height)
      camera.aspect=width/height
      camera.updateProjectionMatrix()
    }
    state.units.forEach((u,i)=>{
      const a=actors[i], p=a.root.position, mine=aim && u.id===state.active
      const moved=Math.hypot(u.x-p.x,u.z-p.z)
      a.root.visible=u.alive
      p.copy(u)
      a.shadow.visible=!u.falling
      const up=u.id===state.active && state.climb ? 1 : 0       // hand over hand
      a.stride=up ? now*.007 : u.falling ? 1 : moved>.0005 && moved<1 ? (a.stride+moved*4.5)%(Math.PI*2) : moved<.0005 && !reduced.matches ? a.stride*Math.exp(-12*dt) : a.stride
      a.root.rotation.y=mine ? aim.yaw : u.yaw
      a.pose(a.stride,mine ? aim.pitch : 0,up)
      const far=p.distanceTo(camera.position)>(a.plain.root.visible ? 11 : 13) && !mine     // two distances, so it cannot flicker
      a.plain.root.visible=u.alive && far
      if (far) {
        a.root.visible=false
        a.plain.root.position.copy(p)
        a.plain.root.rotation.y=a.root.rotation.y
        a.plain.pose(a.stride,0,up)
      }
    })
    state.bases.forEach((b,i)=>{
      const p=posts[i]
      const {walls}=state.teams[b.team].tech
      if (p.walls!==walls) {                   // stronger walls look different
        scene.remove(p.model)
        p.model.geometry.dispose()
        p.model.material.dispose()
        p.model=skin.hq(b.team,p.walls=walls)
        p.model.castShadow=p.model.receiveShadow=true
        scene.add(p.model)
      }
      p.model.visible=b.alive
      p.model.position.copy(b)
      if (b.alive && b.health<150 && puff>.03 && Math.random()<.2) fx.play('burning',{x:b.x,y:b.y+2.6,z:b.z+1})
    })
    guns.forEach(g=>{
      const s=state.stations.find(s=>s.id===g.id), u=s && state.units.find(u=>u.id===s.owner), mine=s && aim && big() && s.owner===state.active
      const far=!!s && !mine && camera.position.distanceTo(s)>(g.plain.root.visible ? 13 : 15), show=far ? g.plain : g
      g.root.visible=!!s && !far
      g.plain.root.visible=far
      g.tag.hidden=true
      if (!s) return
      show.root.position.copy(s)
      show.root.scale.setScalar(s.carried ? .5 : 1)
      if (s.carried) show.root.position.set(u.x-Math.sin(u.yaw)*.55,u.y+.55,u.z-Math.cos(u.yaw)*.55)
      show.root.rotation.y=mine ? aim.yaw : s.carried ? u.yaw : s.yaw
      show.pose(mine ? aim.pitch : s.carried ? 1.2 : s.pitch)
      const text=words.weapons[s.weapon]+' '+s.rounds
      if (g.tag.textContent!==text) g.tag.textContent=text
      g.tag.style.setProperty('--team',u ? skin.teams[u.team].css : '#fff')
    })
    const shot=state.shots[0]
    const initial=lastTurn==='', whose=state.turn+state.active      // a new turn, or another operator in it
    if (lastTurn!==whose) {
      input.cancel()
      armed=false
      impact=null
      lastTurn=whose
      const enemy=state.units.find(u=>u.alive && u.team!==unit().team)
      if (enemy) desired=Math.atan2(unit().x-enemy.x,unit().z-enemy.z)
      if (initial) yaw=desired
    }
    muster()
    const disabled=!playable()
    if (endTurn.disabled!==disabled) endTurn.disabled=disabled
    if (jet.disabled!==disabled) jet.disabled=disabled
    if (jet.hidden===!!unit().kit.jet) jet.hidden=!jet.hidden      // only with a delivered jet pack
    const jets=words.jet+' '+unit().jets
    if (jet.textContent!==jets) jet.textContent=jets
    if (jet.getAttribute('aria-pressed')!==String(armed)) jet.setAttribute('aria-pressed',armed)
    ring.visible=playable()
    const end=state.phase==='aim' && (state.route?.at(-1) ?? state.target)
    way.visible=!!end && end.y!==undefined
    if (way.visible) { way.position.copy(end).y+=.1; way.rotation.y=now*.002 }
    map.tick(state,now,yaw,aim && guide)
    ring.position.copy(handle()).y+=.08
    for (const [name,models] of Object.entries(shots)) for (const [i,model] of models.entries()) {
      const s=state.shots[i]
      model.visible=s?.weapon===name
      if (!model.visible) continue
      model.position.copy(s)
      if (Math.hypot(s.vx,s.vy,s.vz)>.5) model.lookAt(s.x+s.vx,s.y+s.vy,s.z+s.vz)
      if (name==='grenade') model.rotateX(now*.012)
      if (name==='digger') model.rotateZ(now*.01)
    }
    puff+=dt
    if (state.jet && puff>.03) {
      puff=0
      fx.play('jet',{x:unit().x-Math.sin(unit().yaw)*.3,y:unit().y+.8,z:unit().z-Math.cos(unit().yaw)*.3})
    }
    if (shot && puff>.03) { puff=0; for (const s of state.shots) fx.play(s.weapon,s) }
    flame+=dt
    if (flame>.05) {                           // one burning tree or bush at a time, in turn
      const alight=state.wood.filter(w=>w.state==='burning'), w=alight[flicker++%alight.length]
      flame=0
      if (w) fx.play('burning',{x:w.x+(Math.random()-.5)*.6*w.size,y:w.y+(w.kind==='tree' ? .5+Math.random()*1.3 : .2)*w.size,z:w.z+(Math.random()-.5)*.6*w.size})
    }
    if (input.frozen()) desired=yaw
    if (!input.frozen()) {
      const blend=initial || reduced.matches ? 1 : 1-Math.exp(-6*dt)
      yaw+=Math.atan2(Math.sin(desired-yaw),Math.cos(desired-yaw))*blend
      target.copy(handle()).y+=.8
      let ahead=3                              // look past the operator, but never into the ground beside them
      while (ahead>0 && land.solid(target.x-Math.sin(yaw)*ahead,target.y,target.z-Math.cos(yaw)*ahead)) ahead-=.5
      target.x-=Math.sin(yaw)*Math.max(0,ahead-.5)
      target.z-=Math.cos(yaw)*Math.max(0,ahead-.5)
      if (!reduced.matches && (shot || impact && state.phase!=='over')) target.copy(shot || impact)
      focus.lerp(target,blend)
      offset.setFromSphericalCoords(10,Math.PI/2-tilt,yaw)
      // Come closer when a roof or a wall is between the camera and what it follows.
      let free=1
      for (let s=.12;s<=1;s+=.04) if (land.solid(focus.x+offset.x*s,focus.y+offset.y*s,focus.z+offset.z*s)) { free=Math.max(.2,s-.17); break }
      boom=free<boom ? free : boom+(free-boom)*blend
      camera.position.copy(focus).addScaledVector(offset,boom)
      camera.lookAt(focus)
      shake=Math.max(0,shake-dt)
      if (shake) {
        camera.position.x+=Math.sin(now*.071)*shake*.45
        camera.position.y+=Math.sin(now*.093)*shake*.45
      }
    }
    for (const c of [...crates]) {             // care packages come down, stand a moment and are gone
      const {y}=c.model.position
      if (y>c.ground) c.model.position.y=Math.max(c.ground,y-dt*9)
      else if ((c.wait-=dt)<0) uncrate(c)
    }
    backdrop.move(camera,reduced.matches ? 0 : dt)
    // Draw shadows again only when something that casts one has moved or changed.
    let casting=changed.size
    for (const a of actors) casting+=a.root.position.x+a.root.position.y*3+a.root.position.z*7+a.root.rotation.y*11+a.stride*13+a.root.visible*17
    for (const s of state.shots) casting+=s.x*19+s.y*23+s.z*29
    for (const g of guns) casting+=g.root.position.x*37+g.root.position.y*41+g.root.position.z*43+g.root.rotation.y*47+(g.root.visible ? 53 : 0)+g.plain.root.position.x*31+g.plain.root.position.y*29+g.plain.root.visible*59
    for (const {model} of crates) casting+=model.position.y*67+1
    for (const {model} of posts) casting+=model.position.y*59+model.visible*61
    casting+=aim ? aim.pitch*31 : 0
    const idle=casting===cast && !aim && !shot && !shake && camera.position.distanceTo(seen)<.0005
    seen.copy(camera.position)
    pace++
    if (casting!==cast && (tier==='high' || pace%2)) { cast=casting; renderer.shadowMap.needsUpdate=true }
    fx.tick(dt,shot)
    state.units.forEach((u,i)=>{
      const a=actors[i]
      point.copy(a.root.position)
      point.y+=1.85
      point.project(camera)
      const hidden=!u.alive || Math.abs(point.z)>1
      if (a.mark.hidden!==hidden) a.mark.hidden=hidden
      if (!hidden) a.mark.style.transform=`translate(${((point.x+1)*width/2).toFixed(1)}px,${((1-point.y)*height/2).toFixed(1)}px)`
      if (a.shown!==u.health) a.bar.style.setProperty('--health',(a.shown=u.health)+'%')
      label(a.name,u.id.toUpperCase()+(state.teams[u.team].lab?.id===u.id ? ' '+words.lab.tag : u.dug ? ' ▲' : u.ablaze ? ' ♨' : ''))
      a.mark.classList.toggle('now',u.id===state.active)
      if (a.hurtFor>0 && (a.hurtFor-=dt)<=0) a.hurt.textContent=''
    })
    state.bases.forEach((b,i)=>{
      const p=posts[i]
      point.copy(b).y+=3.4
      point.project(camera)
      const hidden=!b.alive || Math.abs(point.z)>1
      if (p.mark.hidden!==hidden) p.mark.hidden=hidden
      if (!hidden) p.mark.style.transform=`translate(${((point.x+1)*width/2).toFixed(1)}px,${((1-point.y)*height/2).toFixed(1)}px)`
      if (p.shown!==b.health) p.bar.style.setProperty('--health',(p.shown=b.health)/(BASE.health+TECH.walls.health*state.teams[b.team].tech.walls)*100+'%')
      const {nuke}=state.teams[b.team].tech
      label(p.name,nuke ? words.lab.progress(nuke,TECH.nuke.steps) : words.baseName)
      if (p.hurtFor>0 && (p.hurtFor-=dt)<=0) p.hurt.textContent=''
    })
    for (const g of guns) {
      if (!g.root.visible && !g.plain.root.visible) continue
      point.copy((g.root.visible ? g : g.plain).root.position)
      const close=point.distanceTo(camera.position)<28
      point.y+=2
      point.project(camera)
      g.tag.hidden=!close || Math.abs(point.z)>1
      if (!g.tag.hidden) g.tag.style.transform=`translate(${((point.x+1)*width/2).toFixed(1)}px,${((1-point.y)*height/2).toFixed(1)}px)`
    }
    if (!idle || pace%2) renderer.render(scene,camera)      // half as often while nothing moves: cooler, and easier on the battery
    glimpse()
    frames++
    if (now-start>=1000) {
      fps=Math.round(frames*1000/(now-start))
      if (now-start>1500) warden.rest()        // the page was hidden or stalled
      else if (choice==='auto' && warden.feed(fps)!==null) { reached=warden.step; setLook('auto') }
      frames=0
      start=now
    }
    const wind=Math.hypot(state.wind.x,state.wind.z)
    const angle=Math.atan2(state.wind.z,state.wind.x)+yaw
    arrow.style.transform='rotate('+angle+'rad)'
    const hp=team=>state.units.filter(u=>u.team===team).reduce((sum,u)=>sum+Math.ceil(u.health),0)
    label(health,`${hp(0)} : ${hp(1)}`)
    label(clock,`${wind.toFixed(1)} · ${fps} fps`)
    const left=room.test ? '∞' : Math.ceil(state.ticksLeft/60)
    if (timer.textContent!==String(left)) {
      timer.textContent=left
      timer.style.setProperty('--left',room.test ? '100%' : left/45*100+'%')
      timer.classList.toggle('late',left<=10)
    }
    label(action,state.phase==='over' ? (state.winner==null?words.draw:(state.teams[state.winner].tech.nuke>=TECH.nuke.steps ? words.nukeWon : words.wins)(state.teams[state.winner].name))+' · '+words.armory.earned(earned()) :
      aim ? `${input.powerLocked()?words.locked+" ":""}${Math.round(aim.power*100)}%  ·  ${Math.round(aim.pitch*180/Math.PI)}° · ${range.toFixed(1)} m · ${stray(state,unit()) ? words.rushed : words.steady}` :
      shot ? words.flight : state.phase!=='aim' ? words.settle : state.teams[unit().team].computer ? words.waiting : big() ? words.readyBig : words.ready)
    weapons.forEach(b=>{
      const name=b.dataset.weapon, selected=name===unit().weapon
      if (!WEAPONS[name].station) {
        const out=!state.teams[state.teams[unit().team].computer ? 1-unit().team : unit().team].loadout[name]
        if (b.hidden!==out) b.hidden=out
      } else {
        const s=stationOf(state,unit()), text=words.weapons[name]+' '+(s?.rounds??0)
        if (b.hidden!==(s?.weapon!==name)) b.hidden=!b.hidden
        if (b.lastChild.textContent!==text) b.lastChild.textContent=text
        b.style.opacity=ready(state,unit(),name) ? .5 : ''
      }
      if (b.getAttribute('aria-pressed')!==String(selected)) b.setAttribute('aria-pressed',selected)
    })
    const crew=state.teams[unit().team].lab, home=playable() && (!!crew || atHome(state,unit()))
    if (labOpen.hidden===home) labOpen.hidden=!home
    if (!home && !lab.hidden) lab.hidden=true
    if (!lab.hidden) {
      labCall.hidden=!crew
      label(labHint,crew ? words.lab.busy(crew.id.toUpperCase()) : words.lab.hint)
    }
    if (!lab.hidden) for (const [name,{title,go,drops,sends}] of Object.entries(subjects)) {
      const n=state.teams[unit().team].tech[name], of=TECH[name].steps
      if (drops) {
        drops.hidden=!n
        sends.forEach((b,i)=>{
          const to=state.units.find(u=>u.id==='ab'[unit().team]+(i+1))
          label(b,to.id.toUpperCase()+(name==='arms' && to.kit.arms ? ' +'+to.kit.arms : to.kit[name] ? ' ✓' : ''))
          b.style.opacity=kept(state,unit(),to,name) ? .4 : ''
        })
      }
      label(title,words.lab.names[name]+' '+n+'/'+of+(name==='walls' ? ' · '+words.lab.materials[n] : ''))
      label(go,n>=of ? words.lab.done : crew?.name===name ? words.lab.left(crew.left) : crew ? words.lab.change : words.lab.start)
      go.setAttribute('aria-pressed',crew?.name===name)
      go.style.opacity=barred(state,unit(),name) ? .5 : ''
    }
    const own=stationOf(state,unit()), beside=near(state,unit()), act=!playable() ? '' : own?.carried ? 'place' : beside ? beside===own ? 'lift' : 'take' : ''
    if (grab.dataset.act!==act) grab.dataset.act=act
    if (grab.hidden!==!act) grab.hidden=!act
    if (act) label(grab,words[act]+' '+words.weapons[(act==='place' ? own : beside).weapon])
    frame=requestAnimationFrame(render)
  }
  render(performance.now())
  return {input,turn,dispose(){
    ;[...crates].forEach(uncrate)
    cancelAnimationFrame(frame)
    land.dispose()
    fort?.dispose()
    ground.dispose()
    backdrop.dispose()
    fx.dispose()
    audio.dispose()
    root.removeEventListener('pointerup',wake)
    root.removeEventListener('click',wake)
    scene.traverse(o=>{
      o.geometry?.dispose()
      o.skeleton?.dispose()
      o.material?.dispose()
    })
    film.dispose()
    for (const o of sheet.children) { o.geometry.dispose(); o.material.dispose() }
    renderer.dispose()
    renderer.forceContextLoss()
  }}
}
