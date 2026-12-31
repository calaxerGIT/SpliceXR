import * as T from './three.module.min.js'
import {controls} from '../input/pull.js'
import {keyboard,laying} from '../input/lay.js'
import {createGame,command,idle,step,stray} from '../rules/index.js'
import {STRONG,bearing,marks,solve} from '../rules/ballistics.js'
import {near,ready,stationOf} from '../rules/stations.js'
import {reach,rise,strength} from '../rules/shots.js'
import {places,wrist} from './map.js'
import {PACKED,atHome,barred,kept} from '../rules/research.js'
import {BASE,SQUAD,TECH,WALK,WEAPONS,spec} from '../rules/settings.js'
import {terrain} from './terrain.js'
import {simpler} from './shapes.js'
import {BEGIN,STEPS,effects,governor} from './effects.js'
import {armory} from './armory.js'
import {sound} from './sound.js'
import {scope,tactical} from './camera.js'
import {display,placeLabels} from './hud.js'
import {recon} from './recon.js'

// Every colour, word, model, effect and sound comes from the skin. Only the chosen one is loaded.
const skins={warfare:()=>import('./skins/warfare/skin.js')}
const share={low:.4,medium:.75,high:1}, looks=['auto','low','medium','high']
let reached=BEGIN                                 // the step automatic quality settled on, kept until the page reloads
const VIEW='splice-sky-view', DAY=Math.PI/180
const modes=['easy','normal','hard','friend'], modeNames={easy:'Easy',normal:'Normal',hard:'Hard',friend:'2 players'}

export async function mount(root, room) {
  const skin=(await (Object.hasOwn(skins,room.skin) ? skins[room.skin] : skins.warfare)()).default
  if (!root.isConnected) return null
  const {words}=skin, live=room.live, squadGame=!!(live || room.squad), direct=!!(room.test || squadGame)      // live: a game with someone on another device
  let first=room.first??0, level=direct ? 'friend' : 'easy', fresh=true, banked=false
  const armoury=armory(root,skin,{
    start(){
      if (fresh && armoury.seed===null && level+JSON.stringify(armoury.loadout())===packed) fresh=false      // the islands behind the armory are still unplayed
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
    if (live) return live.start()
    if (squadGame) return createGame({size:4,squad:true,setup:true,first,seed:crypto.getRandomValues(new Uint32Array(1))[0],teams:words.teams.map(name=>({name}))})
    return createGame({size:4,test:!!room.test,seed:armoury.seed ?? crypto.getRandomValues(new Uint32Array(1))[0],first,
    teams:[{name:words.teams[0],loadout},level==='friend' ? {name:words.teams[1],loadout} : {name:words.teams[1],computer:true,level}]})
  }
  let state=create()
  const unit=()=>state.units.find(u=>u.id===state.active) || state.units[0]
  const playable=()=>!armoury.open && state.phase==='aim' && !state.teams[unit().team].computer && (!live || live.side===unit().team && live.even)
  // Before a squad game: the team that is being placed on this device, or null.
  const placing=()=>{ if (state.phase!=='setup') return null; const team=live ? live.side : state.placed[state.first] ? 1-state.first : state.first; return state.placed[team] ? null : team }
  const known=u=>state.phase!=='setup' || u.team===(live ? live.side : placing())      // where the others stand stays secret until the game begins
  const tidy=cmd=>Object.fromEntries(Object.entries(cmd).map(([k,v])=>[k,typeof v==='number' ? Math.round(v*1e4)/1e4 : v]))
  const who=u=>u?.role || String(u?.id ?? '').toUpperCase(), named=id=>who(state.units.find(u=>u.id===id) ?? {id})
  const fire=aim=>({type:'fire',id:state.active,...aim})
  const send=cmd=>{
    if (!playable()) return false
    const full={id:state.active,...cmd}
    if (!live) return command(state,full)
    const exact=tidy(full), tick=state.tick, result=command(state,exact)
    if (result.ok) live.say(tick,exact)
    return result
  }
  // Specials: an operator aims theirs and locks it. EXECUTE fires the locked ones in the order they were locked.
  let locks=[], special=null          // special: {id, home} while one is being aimed
  const gunner=()=>special?.id===state.active ? {...unit(),weapon:unit().signature} : unit()
  const moved=l=>{ const u=state.units.find(o=>o.id===l.id); return !u?.alive || Math.hypot(u.x-l.x,u.y-l.y,u.z-l.z)>.05 }
  let curtain=null
  function handoff(team) {
    if (live || !squadGame || curtain) return
    curtain=element('handoff',root,'button')
    curtain.style.cssText='position:absolute;inset:0;width:100%;height:100%;z-index:50;background:#101917;color:#83e69a;border-radius:0'
    curtain.textContent='Pass to '+state.teams[team].name+' · Tap to continue'
    curtain.onclick=()=>{curtain.remove(); curtain=null}
    curtain.focus()
  }
  function deployAt(x,z) {
    const point=places(state.terrain,x,z)[0]
    if (point) stand(point)
    else room.message('Choose solid ground on your side')
  }
  function stand(at,ready=false) {             // puts the chosen operator somewhere, or fixes the whole team
    const team=placing(), places=state.units.filter(u=>u.team===team).map(({id,x,y,z})=>at && id===state.active ? tidy(at) : {x,y,z})
    const result=command(state,{type:'deploy',team,places,ready})
    if (!result.ok) { room.message(words.refused[result.reason]||'Choose an open spot on your side'); return false }
    audio.play('select')
    if (!ready) { room.message((unit().role||unit().id)+' placed'); return true }
    if (!live) handoff(placing()??unit().team)
    if (live) live.place(places)
    if (placing()!==null) { state.active='ab'[placing()]+1; room.message(words.setup.next(state.teams[placing()].name)) }
    return true
  }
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
    const model=skin.operator(u.team), plain=simpler(()=>skin.operator(u.team),.065), shadow=new T.Mesh(shade,shadeMaterial), mark=element('mark',root,'div')
    mark.style.setProperty('--team',skin.teams[u.team].css)
    const name=element('',mark), bar=element('',mark,'u'), fuel=element('',mark,'s'), hurt=element('',mark,'em')
    name.textContent=who(u)
    shadow.position.y=.05
    model.root.add(shadow)
    scene.add(model.root,plain.root)
    plain.root.traverse(o=>{o.castShadow=false})       // a soft round shadow is enough that far away
    plain.root.add(shadow.clone())
    return {...model,plain,shadow,mark,name,bar,fuel,hurt,stride:0,hurtFor:0}
  })
  const guns=state.stations.map(s=>{          // every map has the same big weapons, in the same order
    const model=skin.station(s.weapon), plain=simpler(()=>skin.station(s.weapon)), tag=element('tag',root,'div')
    scene.add(model.root,plain.root)
    return {...model,plain,id:s.id,tag}
  })
  function lodge(team,walls) {                // a base, and the same with fewer triangles for when it is far away
    const model=skin.hq(team,walls), plain=simpler(()=>skin.hq(team,walls),.09)
    for (const m of [model,plain]) m.castShadow=m.receiveShadow=true
    scene.add(model,plain)
    return {model,plain}
  }
  const posts=state.bases.map(b=>{            // the two bases stand in much the same place on every map
    const look=lodge(b.team,0), mark=element('mark base',root,'div')
    mark.style.setProperty('--team',skin.teams[b.team].css)
    const name=element('',mark), bar=element('',mark,'u'), hurt=element('',mark,'em')
    name.textContent=words.baseName
    return {...look,mark,name,bar,hurt,hurtFor:0,walls:0}
  })
  const big=()=>!!WEAPONS[unit().weapon].station
  const wall=squadGame && new T.Mesh(new T.PlaneGeometry(56,26),new T.MeshBasicMaterial({color:skin.aim.arc.good,transparent:true,opacity:.13,side:T.DoubleSide,depthWrite:false,toneMapped:false}))      // where the own half ends
  if (wall) { wall.rotation.y=Math.PI/2; wall.position.y=15; scene.add(wall) }
  const ring=new T.Mesh(new T.TorusGeometry(.72,.045,6,32),new T.MeshBasicMaterial({color:skin.aim.active,toneMapped:false}))
  ring.rotation.x=Math.PI/2
  // The same ring once more where something stands in front of it. It is painted after the ground and before the operators,
  // so it shows through walls but not over the operator's own legs.
  const through=new T.Mesh(ring.geometry,new T.MeshBasicMaterial({color:skin.aim.active,toneMapped:false,depthFunc:T.GreaterDepth,depthWrite:false}))
  through.renderOrder=.3
  through.userData.middle=new T.Vector3()
  ring.add(through)
  const rig=tactical(camera,{calm:()=>reduced.matches}), scout=recon()
  for (const a of actors) a.root.traverse(o=>{o.renderOrder=.5})
  const shots=skin.shots()
  for (const [name,model] of Object.entries(shots)) {
    model.visible=false
    model.castShadow=true
    shots[name]=Array.from({length:spec(name,3).fan?.length||1},(_,i)=>i ? model.clone() : model)
    scene.add(...shots[name])
  }
  const fx=effects(scene,skin.effects,()=>reduced.matches,{solid:(x,y,z)=>land.solid(x,y,z),wind:()=>state.wind,camera}), audio=sound(skin.sounds,()=>({position:camera.position,yaw:rig.yaw}))
  const wake=()=>audio.wake()     // iPhones allow sound only from inside a finished tap
  root.addEventListener('pointerup',wake)
  root.addEventListener('click',wake)
  const tap=e=>{ const b=e.target.closest?.('button'); if (b && !b.dataset.weapon) audio.play('click') }
  root.addEventListener('click',tap)
  // The rules cap flight at 1800 steps and the solver samples every third. One buffer is reused while aiming. Dots grow with every
  // 5 m over the ground, fade where the wind makes the end uncertain, and shine faintly through ground that hides them.
  const DOTS=604+40, path=new T.BufferGeometry()
  const points=new T.BufferAttribute(new Float32Array(3*DOTS),3).setUsage(T.DynamicDrawUsage), ink=new T.BufferAttribute(new Float32Array(4*DOTS),4).setUsage(T.DynamicDrawUsage), sizes=new T.BufferAttribute(new Float32Array(DOTS),1).setUsage(T.DynamicDrawUsage)
  path.setAttribute('position',points)
  path.setAttribute('ink',ink)
  path.setAttribute('size',sizes)
  const dot={value:1}, dots=(depthFunc,see)=>new T.ShaderMaterial({transparent:true,depthWrite:false,depthFunc,uniforms:{dot,see:{value:see}},
    vertexShader:'attribute vec4 ink;attribute float size;uniform float dot;varying vec4 c;void main(){c=ink;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);gl_PointSize=size*dot;}',
    fragmentShader:`uniform float see;varying vec4 c;void main(){float r=length(gl_PointCoord-.5);if(r>.5)discard;gl_FragColor=vec4(r>.36?c.rgb*.12:c.rgb,c.a*see);
      #include <colorspace_fragment>
    }`})
  const line=new T.Points(path,dots(T.LessEqualDepth,1)), hidden=new T.Points(path,dots(T.GreaterDepth,.28))
  line.renderOrder=hidden.renderOrder=3
  hidden.frustumCulled=false
  line.add(hidden)
  const goal=new T.Mesh(new T.RingGeometry(.5,.62,32).rotateX(-Math.PI/2),new T.MeshBasicMaterial({color:skin.aim.line,side:T.DoubleSide,depthTest:false,toneMapped:false}))
  goal.visible=line.visible=false
  line.frustumCulled=false
  let guide=null, solved=null, ruler=[]
  const way=new T.Mesh(new T.RingGeometry(.2,.42,4).rotateX(-Math.PI/2),new T.MeshBasicMaterial({color:0xffd23c,side:T.DoubleSide,depthTest:false,toneMapped:false}))
  way.visible=false                            // where the operator is walking to
  scene.add(line,ring,goal,way)
  let aim, lastTurn='', puff=0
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
  let beat=0, spy=null                         // spy: whom the drone watches
  function glimpse() {
    const spied=spy && !aim, on=!!aim && !!guide || !!spied
    if (peek.hidden===on) { peek.hidden=!on; root.classList.toggle('aiming',on); beat=0 }
    if (peek.classList.contains('drone')!==!!spied) { peek.classList.toggle('drone',!!spied); beat=0 }
    if (!on) return
    if (spied) {                               // the drone's picture of an opponent
      const f=scout.foes(state,unit(),performance.now()).find(f=>f.id===spy.id)
      peek.classList.remove('off')
      if (f) label(peekText,words.recon.sees(who(spy),f.metres.toFixed(0),String(Math.round(f.bearing)%360).padStart(3,'0'),f.masked))
      return shoot(null)
    }
    const lands=guide.lands, {from,to}=guide, blast=strength(state,unit(),unit().weapon).blast
    peek.classList.toggle('off',!lands)
    if (!lands) { label(peekText,words.peek.off); beat=0; return }
    const hit=[...state.units.filter(u=>u.alive && reach(u,to.x,to.y,to.z)<blast).map(u=>who(u)+(u.team===unit().team ? words.peek.own : '')),
      ...state.bases.filter(b=>b.alive && Math.hypot(Math.max(0,Math.abs(to.x-b.x)-BASE.x),Math.max(0,Math.abs(to.z-b.z)-BASE.z),Math.max(0,b.y-to.y,to.y-b.y-BASE.height))<blast).map(b=>words.peek.base+(b.team===unit().team ? words.peek.own : ''))]
    label(peekText,hit.length ? words.peek.hits(hit.join(', ')) : words.peek.clear)
    shoot(()=>{
      const dx=from.x-to.x, dz=from.z-to.z, d=Math.hypot(dx,dz) || 1, back=blast+3.5, up=blast+2
      let free=1                               // nearer when rock is in the way
      for (let s=.15;s<=1;s+=.05) if (land.solid(to.x+dx/d*back*s,to.y+.6+up*s,to.z+dz/d*back*s)) { free=Math.max(.25,s-.12); break }
      eye.position.set(to.x+dx/d*back*free,to.y+.6+up*free,to.z+dz/d*back*free)
      eye.lookAt(shotAt.set(to.x,to.y+.4,to.z))
      zone.position.copy(to).y+=.1
      zone.scale.setScalar(blast)
      zone.visible=true
      line.visible=false                       // the arc would hide the target
    },()=>{ zone.visible=false; line.visible=true })
  }
  function shoot(before,after) {               // takes the second camera's picture every third frame and lays it over the canvas
    const r=peek.getBoundingClientRect(), c=canvas.getBoundingClientRect(), w=peek.clientWidth, h=peek.clientHeight
    if (beat++%3===0) {                       // every third frame is enough, and spares the battery
      const pw=Math.round(w*renderer.getPixelRatio()), ph=Math.round(h*renderer.getPixelRatio())
      if (film.width!==pw || film.height!==ph) { film.setSize(pw,ph); eye.aspect=w/h; eye.updateProjectionMatrix() }
      before?.()
      renderer.setRenderTarget(film)
      renderer.render(scene,eye)
      renderer.setRenderTarget(null)
      after?.()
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
  stick.setAttribute('role','img')
  stick.setAttribute('aria-label',words.stick)
  let push=null, keys=null, thumb=null, asked=0, driven=null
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
    const way=push || keys
    if (driven && (!way || driven!==state.active)) {         // stop where they stand
      if (driven===state.active) send({type:'walk',x:unit().x,z:unit().z})
      driven=null
    }
    if (!way || !playable() || input.frozen()) return
    if (!rig.lock) rig.turn(-way.x*dt*1.1)
    if (rig.panned) rig.centre()
    if (now-asked<90) return
    asked=now
    const ahead=2, s=Math.sin(rig.yaw), c=Math.cos(rig.yaw)
    const result=send({type:'walk',x:unit().x+(way.x*c+way.y*s)*ahead,z:unit().z+(way.y*c-way.x*s)*ahead})
    if (result?.ok) driven=state.active
    else if (result?.reason==='no-walk-left') { room.message(words.refused['no-walk-left']); asked=now+2500 }
  }
  const cursor=get('i'), action=get('strong')
  // Fire control: an aim that stays, set with buttons, keys or the wheel. The last one of every operator is kept.
  const last=new Map()
  let clicked=0
  const lay=laying((value,axis)=>{
    if (value) { last.set(aimKey(),{...value}); if (axis && performance.now()-clicked>55) { clicked=performance.now(); audio.play('notch') } }
    if (!!value===pads) return sight(value)
    pads=!!value
    hud.laying(pads)
    root.classList.toggle('manual',pads)
    if (laidOn) laidOn.setAttribute('aria-pressed',pads)
    sight(value)
  })
  let pads=false, laidOn=null
  const aimKey=()=>special ? state.active+'*' : state.active
  function lie(on) {                           // opens or closes fire control
    if (!on) return special ? stand_down() : lay.close()
    if (lay.aim || !playable() || input.frozen()) return
    system.hidden=lab.hidden=true
    more.setAttribute('aria-pressed',false)
    rig.centre()
    lay.open(last.get(aimKey()) || {yaw:rig.yaw+Math.PI,pitch:special ? .1 : .7,power:.55})
  }
  const loose=shot=>special ? lock(shot) : send(shot)
  const release=()=>{ if (!lay.aim) return; const shot=fire({...aim}); lay.close(); loose(shot) }
  const hud=display(root,words.hud,{
    press:(axis,way)=>lay.press(axis,way), release:(axis,way)=>lay.release(axis,way), nudge:(axis,way)=>lay.nudge(axis,way), fire:release, close:()=>lie(false)
  })
  if (squadGame) root.querySelector('output .clock').setAttribute('aria-label',words.setup.stamina)
  function announce(team) {
    root.querySelector('.scan')?.remove()
    if (reduced.matches) return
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
    const rounds=element('rounds',b,'small')
    rounds.textContent='∞'
    if (WEAPONS[name].station) b.dataset.big=''
    b.onclick=()=>{
      const result=!input.frozen() && send({type:'weapon',name}), reason=result?.reason
      if (result?.ok) { audio.play('select'); room.message(words.weapons[name]) }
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
      if (placing()!==null) { state.active=b.dataset.id; return }
      const reason=send({type:'select',to:b.dataset.id})?.reason
      if (reason) room.message(words.refused[reason]||'')
    }
    return {b,name,bar}
  })
  function muster() {
    const team=live ? live.side : state.teams[0].computer ? 1 : state.teams[1].computer ? 0 : unit().team, mine=state.units.filter(u=>u.team===team), busy=state.teams[team].lab?.id
    squad.style.setProperty('--team',skin.teams[team].css)
    picks.forEach(({b,name,bar},n)=>{
      const u=mine[n], id=u?.id ?? ''
      if (b.hidden!==!u) b.hidden=!u
      if (!u) return
      if (b.dataset.id!==id) { b.dataset.id=id; name.textContent=u.role || id.toUpperCase(); bar.style.width='' }
      const off=!u.alive || busy===id || !playable() && placing()===null, on=String(id===state.active)
      if (b.disabled!==off) b.disabled=off
      if (b.getAttribute('aria-pressed')!==on) b.setAttribute('aria-pressed',on)
      const health=(u.alive ? Math.ceil(u.health) : 0)+'%'
      if (bar.style.width!==health) {
        bar.style.width=health
        b.setAttribute('aria-label',words.pick(u.role || id.toUpperCase())+' · '+words.hud.health+' '+health)
      }
    })
  }
  const strip=element('specials',root,'div')
  const slots=[0,1,2,3].map(()=>{
    const b=element('',strip,'button'), name=element('',b,'b'), note=element('',b,'small')
    b.onclick=()=>{ if (!input.frozen()) pickSpecial(b.dataset.id) }
    return {b,name,note}
  })
  const execute=element('execute',strip,'button'), unlock=element('unlock',strip,'button')
  execute.onclick=()=>{
    if (input.frozen() || !locks.length) return
    if (special) stand_down()
    const chain=locks.map(({id,yaw,pitch,power})=>({id,yaw,pitch,power})), result=send({type:'strike',chain})
    if (result?.ok) locks=[]
    else room.message(words.refused[result?.reason]||words.special.refused)
  }
  unlock.onclick=()=>{ if (!special) return; locks=locks.filter(l=>l.id!==special.id); stand_down() }
  function choose_operator(id) {
    if (id===state.active) return true
    const result=send({type:'select',to:id})
    if (result?.ok) lastTurn=state.turn+state.active      // keep the view and controls: this is not a new turn
    else room.message(words.refused[result?.reason]||'')
    return !!result?.ok
  }
  function stand_down() {                      // leaves special aiming and gives the controls back
    const back=special?.home
    special=null
    root.classList.remove('special')
    lay.close()
    input.cancel()
    if (back && playable()) choose_operator(back)
    lastTurn=state.turn+state.active
    rig.centre()
  }
  function pickSpecial(id) {
    if (!playable()) return
    if (special?.id===id) return stand_down()
    const home=special?.home ?? state.active
    if (special) { special=null; lay.close() }
    if (!choose_operator(id)) return
    special={id,home}
    root.classList.add('special')
    rig.centre()
    const kept=locks.find(l=>l.id===id)
    if (kept) last.set(aimKey(),{yaw:kept.yaw,pitch:kept.pitch,power:kept.power})
    lie(true)
    room.message(words.special.aim(unit().role))
  }
  function lock({yaw,pitch,power}) {
    const u=unit(), entry={id:u.id,yaw,pitch:rise(u.signature,pitch),power,x:u.x,y:u.y,z:u.z}, at=locks.findIndex(l=>l.id===u.id)
    if (at<0) locks.push(entry); else locks[at]=entry
    audio.play('select')
    stand_down()
    room.message(words.special.locked(u.role,locks.findIndex(l=>l.id===u.id)+1))
  }
  function armSpecials() {                     // every frame: drops what no longer holds, and keeps the buttons true
    const show=squadGame && state.phase==='aim' && playable()
    if (state.phase==='setup' || state.phase==='over') { locks=[]; special=null }
    if (special && (!show || state.active!==special.id)) { special=null; lay.close() }
    root.classList.toggle('special',!!special)
    if (show) {
      const team=unit().team, cooling=state.teams[team].cooldowns
      locks=locks.filter(l=>{
        const u=state.units.find(o=>o.id===l.id)
        if (u?.team!==team) return false
        if (!moved(l)) return true
        room.message(words.special.lost(u.role))
        return false
      })
      const mine=state.units.filter(u=>u.team===team)
      slots.forEach(({b,name,note},n)=>{
        const u=mine[n]
        b.hidden=!u
        if (!u) return
        const order=locks.findIndex(l=>l.id===u.id)+1, wait=cooling[u.signature] || 0, off=!u.alive || !!wait || state.teams[team].lab?.id===u.id
        b.dataset.id=u.id
        b.disabled=off
        b.dataset.state=special?.id===u.id ? 'aiming' : order ? 'locked' : off ? 'off' : 'ready'
        label(name,spec(u.signature).label.split(' ')[0])
        label(note,!u.alive ? words.special.out : wait ? words.special.wait(wait) : special?.id===u.id ? words.special.aiming : order ? words.special.order(order) : u.role)
        b.setAttribute('aria-label',u.role+' '+spec(u.signature).label+' '+note.textContent)
      })
    }
    if (strip.hidden===show) strip.hidden=!show
    execute.hidden=!locks.length
    label(execute,words.special.execute(locks.length))
    unlock.hidden=!(special && locks.some(l=>l.id===special.id))
    label(unlock,words.special.unlock)
    label(fireButton,special ? words.special.lock : words.hud.lay.fire)
  }
  const fireButton=root.querySelector('button.shoot')
  const grab=element('grab',root,'button')      // take, pick up or put down a big weapon
  grab.hidden=true
  grab.onclick=()=>{
    if (input.frozen()) return
    const reason=send({type:grab.dataset.act})?.reason
    if (reason) room.message(words.refused[reason]||'')
  }
  // Research: a button beside the own base, and a small panel with the three subjects.
  const labOpen=element('labopen',root,'button'), lab=element('lab',root,'section'), subjects={}
  lab.setAttribute('aria-label',words.lab.title)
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
  const menu=element('',root,'nav'), system=element('system',root,'section')
  system.setAttribute('aria-label',words.system.open)
  system.hidden=true
  function option(title,run,into=menu,name='') {
    const button=element('',into,'button')
    button.textContent=title
    button.onclick=run
    button.dataset.do=name
    return button
  }
  const toggle=(title,name,run)=>{             // a switch in the system panel
    const b=option(title,()=>{ run(b.getAttribute('aria-pressed')!=='true') },system,name)
    return b
  }
  let armed=false
  const jet=option(words.jet,()=>{
    if (input.frozen() || !playable()) return
    armed=!armed && unit().jets>0
    room.message(armed ? words.jetReady : words.refused[unit().jets>0 ? '' : 'no-fuel'] || '')
  },menu,'jet')
  laidOn=option(words.hud.lay.open,()=>{ laidOn.blur(); lie(!lay.aim) },menu,'lay')
  const drone=option(words.recon.open,()=>{
    if (input.frozen() || !playable()) return
    if (scout.flying) return scout.land()
    if (scout.launch(state.turn)) audio.play('drone')
    else room.message(words.recon.spent)
  },menu,'recon')
  function go({x,y,z}) {                   // a tapped place: walk there, or fly when the jet pack is armed. Fire control turns the gun to it
    if (placing()!==null) return void stand({x,y,z})
    if (lay.aim) return lay.open({...lay.aim,yaw:Math.atan2(x-guide.from.x,z-guide.from.z)})
    rig.centre()
    const result=send({type:armed ? 'jet' : 'walk',x,y,z})
    if (result?.ok) armed=false
    else if (words.refused[result?.reason]) room.message(words.refused[result.reason])
  }
  // The map on the wrist: a tap is a place to go to. Under a roof there are several, so the first that can be reached counts.
  const map=wrist(root,{colours:skin.map,css:skin.teams.map(t=>t.css),label:words.map,go(spots) {
    if (input.frozen()) return
    if (placing()!==null) return void (spots[0] && stand(spots.at(-1)))
    if (!playable()) return
    if (lay.aim && spots.length) return go(spots[0])
    let reason='no-route'
    for (const p of spots) {
      const result=send({type:armed ? 'jet' : 'walk',...p})
      if (result?.ok) { armed=false; return }
      reason=result?.reason ?? reason
    }
    room.message(words.refused[reason]||'')
  }})
  map.draw(state.terrain)
  const endTurn=option(words.dig,()=>{
    if (input.frozen()) return
    if (placing()!==null) return void stand(null,true)
    input.cancel()
    lay.close()
    send({type:'endTurn'})
  },menu,'end')
  const more=option(words.system.open,()=>{ system.hidden=!system.hidden; more.setAttribute('aria-pressed',!system.hidden) },menu,'system')
  const difficulty=option('Easy',()=>{
    if (input.frozen()) return
    level=modes[(modes.indexOf(level)+1)%modes.length]
    difficulty.textContent=modeNames[level]
    if (!armoury.open) room.message('Next game · '+difficulty.textContent)
  },system,'level')
  const rivalName=()=>words.armory.rival(difficulty.textContent)
  root.classList.toggle('testing',direct)
  root.classList.toggle('rack',squadGame)
  difficulty.hidden=direct
  if (!direct) armoury.show(false,rivalName())
  else { armoury.hide(); fresh=false }
  const newGame=option('New game',()=>{
    if (input.frozen()) return
    if (live && state.phase!=='over' && newGame.textContent!==words.setup.sure) {      // it ends the game on both devices, so ask once more
      newGame.textContent=words.setup.sure
      setTimeout(()=>{ newGame.textContent='New game' },4000)
      return
    }
    newGame.textContent='New game'
    input.cancel()
    lay.close()
    system.hidden=true
    more.setAttribute('aria-pressed',false)
    if (live) return live.again()
    if (direct) return renew()
    armoury.show(!fresh && state.phase!=='over',rivalName())
  },system,'new')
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
    rig.reset()
    if (state.phase==='setup') rig.above(true)
    last.clear()
    scout.reset()
    smooth=null
    room.message(squadGame ? words.setup.hint : difficulty.textContent+" · "+state.teams[first].name+" starts")
  }
  const speaker=option('Sound on',()=>{
    audio.set(!audio.on)
    speaker.textContent=audio.on ? 'Sound on' : 'Sound off'
  },system,'sound')
  const loud=element('row',system,'div'), louder=by=>{ audio.loud(Math.round((audio.volume+by)*10)/10); label(level2,words.system.volume(Math.round(audio.volume*100))); audio.play('click') }
  option('−',()=>louder(-.1),loud,'quieter').setAttribute('aria-label',words.system.quieter)
  const level2=element('',loud,'b')
  level2.textContent=words.system.volume(Math.round(audio.volume*100))
  option('+',()=>louder(.1),loud,'louder').setAttribute('aria-label',words.system.louder)
  const lookButton=option('Graphics',()=>{
    setLook(looks[(looks.indexOf(choice)+1)%looks.length])
    try { localStorage.setItem('splice-sky-quality',choice) } catch {}
  },system,'look')
  // How the picture behaves. Kept for the next game.
  const view={first:true,follow:true,lock:false,map:true,crt:false}
  try { const kept=JSON.parse(localStorage.getItem(VIEW)); for (const k in view) if (typeof kept?.[k]==='boolean') view[k]=kept[k] } catch {}
  const crt=element('crt',root,'div'), switches={}, scoped=scope(camera)
  const sightButton=element('eye',root,'button')      // while aiming: through the operator's eyes, or from behind
  sightButton.textContent=words.eye
  sightButton.onclick=()=>flip('first')
  function adjust(name,on) {
    view[name]=on
    rig.follow=view.follow
    rig.lock=view.lock
    map.el.hidden=!view.map
    crt.hidden=!view.crt
    for (const k in view) switches[k]?.setAttribute('aria-pressed',view[k])
    sightButton.setAttribute('aria-pressed',view.first)
  }
  const flip=(name,on=!view[name])=>{ adjust(name,on); room.message(words.system[name]+' · '+(on ? words.system.on : words.system.off)); try { localStorage.setItem(VIEW,JSON.stringify(view)) } catch {} }
  for (const name in view) switches[name]=toggle(words.system[name],name,on=>flip(name,on))
  adjust('follow',view.follow)
  const help=element('help',system,'p'), rate=element('rate',system,'small')
  help.textContent=words.system.keys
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
  const LINE=Object.fromEntries(Object.entries(skin.aim.arc).map(([k,c])=>[k,new T.Color(c)]))
  /** Works out and draws the aim: the arc, where it ends, and the numbers beside it. value: {yaw, pitch, power} or null. */
  function sight(value) {
    aim=value && {...value,pitch:rise(gunner().weapon,value.pitch)}
    goal.visible=line.visible=!!aim
    if (!aim) { solved=guide=null; ruler=[]; return }
    solved=solve(state,gunner(),aim)
    const {arc,from,to,lands}=solved, count=Math.min(604,arc.length), look=solved.blocked || !lands ? 'bad' : solved.windy ? 'windy' : 'good', c=LINE[look]
    goal.visible=lands
    goal.material.color.copy(c)
    goal.position.copy(to).y+=.08
    goal.scale.setScalar(1+stray(state,unit())*solved.range*1.6)     // how far it may stray
    guide={from,to,lands,colour:'#'+c.getHexString()}
    for (let i=0;i<count;i++) {
      points.setXYZ(i,arc[i].x,arc[i].y,arc[i].z)
      ink.setXYZW(i,c.r,c.g,c.b,solved.windy ? 1-.65*i/count : 1)
      sizes.setX(i,i%2 ? 0 : 5)
    }
    ruler=marks(arc,5).slice(0,DOTS-604)
    ruler.forEach((m,n)=>{ points.setXYZ(count+n,m.x,m.y,m.z); ink.setXYZW(count+n,.92,.97,1,1); sizes.setX(count+n,m.metres%10 ? 7 : 11) })
    path.setDrawRange(0,count+ruler.length)
    points.needsUpdate=ink.needsUpdate=sizes.needsUpdate=true
  }
  let laid=''
  function follow() {                          // fire control stays true while the operator walks or takes another weapon
    if (!lay.aim) { laid=''; return }
    if (!playable()) return lay.close()
    const u=gunner(), now=[u.x,u.y,u.z,u.weapon,state.tick>>5&&stationOf(state,u)?.x].join()
    if (now!==laid) { laid=now; sight(lay.aim) }
  }
  const input=controls({
    hit(x,y) {
      const under=document.elementFromPoint(x,y), b=under?.closest('button')
      if (map.el.contains(under)) return ()=>map.tapped(x,y)
      if (b && root.contains(b)) return ()=>b.click()
      const setting=placing()!==null
      if (!playable() && !setting) return null
      if (!setting && stick.contains(under)) return 'stick'
      if (view.first && lay.aim) return null       // through the eyes a drag turns the gun
      const p=project()
      if (!setting && (Math.hypot(x-p.x,y-p.y)<36 || ringed(x,y))) return 'actor'
      ray.setFromCamera({x:x/canvas.clientWidth*2-1,y:1-y/canvas.clientHeight*2},camera)
      return ray.intersectObjects([...land.meshes.values()],false)[0]?.point
    },
    cursor(h) {
      cursor.hidden=!h
      if (h) cursor.style.transform=`translate(${h.x}px,${h.y}px)`
    },
    preview(value) {
      if (value) lay.close()
      sight(value || lay.aim)
    },
    steer:(x,y)=>{ if (x!==null || thumb===null) steer(x,y) },
    away(x,y) {
      const r=drop.getBoundingClientRect(), over=!drop.hidden && Math.hypot(x-r.left-r.width/2,y-r.top-r.height/2)<=r.width/2+8
      drop.classList.toggle('over',over)
      return over
    },
    heading:()=>rig.yaw+Math.PI,
    look:(dx,dy)=>{
      if (!view.first || !lay.aim) return rig.turn(dx,dy)
      lay.nudge('yaw',-dx*50)                    // to the right turns right, up raises the barrel
      lay.nudge('pitch',-dy*50)
    },
    pinch(by,x,y,dx,dy) {
      rig.zoomBy(by,scout.under(camera,x,y,width,height,land.solid))
      rig.slide(dx,dy,height)
    },
    fire:aim=>loose(fire(aim)),
    walk:go
  })
  let sliding=null, hover=null, looked=0
  canvas.style.touchAction='none'
  let placement
  canvas.onpointerdown=e=>{
    if (input.frozen()) return input.cancel()     // a second finger drops the shot as well
    canvas.setPointerCapture(e.pointerId)
    if (e.button===1 || e.button===2) { sliding={id:e.pointerId,x:e.clientX,y:e.clientY}; e.preventDefault(); return }      // the other mouse buttons move the view
    if (placing()!==null) {
      placement={id:e.pointerId,x:e.clientX,y:e.clientY}
      return
    }
    input.begin(e.pointerId,e.clientX,e.clientY,e.timeStamp)
  }
  canvas.onpointermove=e=>{
    hover=e.pointerType==='mouse' ? {x:e.clientX,y:e.clientY} : null
    if (sliding?.id===e.pointerId) { rig.slide(e.clientX-sliding.x,e.clientY-sliding.y,height); Object.assign(sliding,{x:e.clientX,y:e.clientY}); return }
    if (placement?.id===e.pointerId) {
      const dx=e.clientX-placement.x, dy=e.clientY-placement.y
      if (placement.pan || Math.hypot(dx,dy)>10) {
        rig.slide(dx,dy,height)
        placement={id:e.pointerId,x:e.clientX,y:e.clientY,pan:true}
      }
      return
    }
    input.move(e.pointerId,e.clientX,e.clientY,e.timeStamp)
  }
  canvas.onpointerup=e=>{
    if (placement?.id===e.pointerId) {
      const tap=!placement.pan
      placement=null
      if (!tap || placing()===null) return
      const r=canvas.getBoundingClientRect()
      ray.setFromCamera({x:(e.clientX-r.left)*2/r.width-1,y:1-(e.clientY-r.top)*2/r.height},camera)
      const hit=ray.intersectObjects([...land.meshes.values()],false)[0]
      if (hit) stand(hit.point)
      else room.message('Tap solid ground or use the map')
      return
    }
    if (sliding?.id===e.pointerId) sliding=null; else input.end(e.pointerId,e.timeStamp) }
  canvas.onpointercancel=()=>{ placement=null; sliding=null; input.cancel() }
  canvas.onpointerleave=()=>{ hover=null }
  canvas.oncontextmenu=e=>e.preventDefault()
  canvas.onwheel=e=>{
    e.preventDefault()
    const by=e.deltaY*(e.deltaMode ? 16 : 1)
    if (input.frozen()) return
    if (lay.aim && !e.ctrlKey) { const steps=-Math.sign(e.deltaY || e.deltaX)*Math.min(4,Math.max(1,Math.abs(by || e.deltaX)/60)); lay.nudge(e.shiftKey ? 'power' : 'pitch',steps); return }
    rig.zoomBy(Math.exp(Math.max(-120,Math.min(120,by))*(e.ctrlKey ? .01 : .0018)),scout.under(camera,e.clientX,e.clientY,width,height,land.solid))
  }
  const another=way=>{                         // the next operator of the team who can take the turn
    const live=picks.filter(p=>!p.b.hidden && !p.b.disabled), at=live.findIndex(p=>p.b.dataset.id===state.active)
    live[(at+way+live.length)%live.length]?.b.click()
  }
  const choose=n=>()=>{ if (playable()) weapons.filter(b=>!b.hidden)[n]?.click() }
  function cancelControl() {
    if (input.frozen()) input.cancel()
    else if (!system.hidden) { system.hidden=true; more.setAttribute('aria-pressed',false) }
    else if (!lab.hidden) lab.hidden=true
    else if (lay.aim) lie(false)
    else return false
    return true
  }
  let fine=false
  function setupKey(e) {
    if (curtain || placing()===null || e.ctrlKey || e.metaKey || e.altKey) return
    const n=Number(e.key)-1, u=unit()
    const delta={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.code]
    if (delta) deployAt(u.x+delta[0],u.z+delta[1])
    else if (picks[n]) picks[n].b.click()
    else if (e.code==='Enter' && !e.repeat && !e.target.closest?.('button')) stand(null,true)
    else return
    e.preventDefault()
    e.stopImmediatePropagation()
  }
  window.addEventListener('keydown',setupKey,true)
  const typed=keyboard(window,{
    ready:()=>!curtain && root.isConnected && !armoury.open && !!width,
    fine:on=>{ fine=on },
    rest:()=>lay.rest(),
    hold(axis,way,down) {
      if (!down) return lay.release(axis,way)
      if (!lay.aim) lie(true)
      if (lay.aim) { lay.nudge(axis,way*(fine ? .2 : 1)); lay.press(axis,way) }
    },
    walk(way) { keys=way },
    sure:(code,target)=>code==='Escape' ? !!lay.aim || !system.hidden || !lab.hidden || input.frozen() : !!lay.aim && !target?.closest?.('#sky :is(button,.wrist):focus-visible'),
    once:{
      Space:release,Enter:release,
      Escape:cancelControl,
      KeyF:()=>flip('follow'),KeyT:()=>flip('first'),KeyV:()=>flip('lock'),KeyM:()=>flip('map'),KeyN:()=>speaker.click(),KeyR:()=>drone.click(),KeyC:()=>rig.centre(),KeyG:()=>lie(!lay.aim),
      KeyQ:()=>another(-1),KeyE:()=>another(1),
      ...Object.fromEntries(Array.from({length:10},(_,i)=>['Digit'+((i+1)%10),choose(i)]))
    }
  })
  let previous, smooth, impact, cast
  function turn(h,v,t) {
    if (smooth && t<=smooth.h.time) return
    const next=room.filter(smooth,h,v,t)
    if (smooth && !input.frozen()) {
      rig.turn(-(next.h.pos-smooth.h.pos)*DAY,-(next.v.pos-smooth.v.pos)*DAY)
    }
    smooth=next
  }
  let warden=governor(reached), choice='auto', ratio=1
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
  let settled=false, locked='', found=null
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
      if (look!==type) audio.play(look,event)
      rig.hit(event,event.radius*.22)
    }
    if (type==='fired') {
      const speed=Math.hypot(event.vx,event.vy,event.vz)||1
      Object.assign(actors[i],{kick:1,held:.6,pitch:Math.asin(event.vy/speed),yaw:Math.atan2(event.vx,event.vz)})       // the barrel jumps, then stays up for a moment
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
      room.message(words.lab.dropped(named(event.id),words.lab.names[event.name]))
    }
    if (type==='researched') {
      room.message(words.lab.told(state.teams[event.team].name,words.lab.names[event.name],event.step,event.of))
      if (event.name==='nuke' && event.step===event.of) {
        const b=state.bases[1-event.team]
        impact=new T.Vector3().copy(b)
        fx.play('nuke',{x:b.x,y:b.y+2,z:b.z})
        audio.play('nuke')
        rig.hit(b,2.6)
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
      room.message(named(event.id)+' · '+words.causes[event.cause])
    }
    if (type==='gameOver' && !banked) {
      banked=true
      if (!direct) armoury.earn(earned())
      live?.over()
    }
    if (type==='selected') fx.play('turnStarted',{x:u.x,y:u.y+.1,z:u.z})
    if (type==='turnStarted') {
      fx.play(type,{x:u.x,y:u.y+.1,z:u.z})
      announce(event.team)
      live?.mark(state)
      if (live) room.message(event.team===live.side ? words.setup.yours : words.setup.theirs)
      else if (event.turn>1 && !state.teams.some(t=>t.computer)) room.message(words.pass(state.teams[event.team].name))
    }
    if (type==='deployed') return
    if (type!=='wood' || event.state==='burning') audio.play(type,Number.isFinite(event.x) ? event : u)
  }
  const label=(el,text)=>{if(el.textContent!==text)el.textContent=text}
  function render(now) {
    const dt=Math.max(0,Math.min(.1,(now-(previous??now))/1000))      // the first frame can carry an older time than the mount
    previous=now
    if (live?.news) renew()
    input.tick(now)
    lay.tick(dt,fine)
    drive(now,dt)
    if (drop.hidden===input.frozen()) { drop.hidden=!input.frozen(); drop.classList.remove('over') }
    accumulator=armoury.open ? 0 : Math.min(5/60,accumulator+rig.pass(dt))       // the game waits while the armory is open
    const changed=new Set()
    if (live && accumulator>=1/60 && live.lag(state)>20) accumulator+=3/60       // behind the other device: catch up
    while (accumulator>=1/60) {
      if (squadGame && !(live ? live.may(state) : !idle(state))) { accumulator=0; break }
      accumulator-=1/60
      let blast=false
      for (const event of step(state)) {
        if (event.type==='terrainChanged') for (const id of event.chunks) changed.add(id)
        if (event.type==='exploded') blast=true
        if (event.carve && blast) land.burn(event.carve)      // a tunnel is dug, not burnt
        happened(event)
      }
    }
    if (live && state.phase==='aim' && unit().team===live.side) live.now(state.tick)
    if (changed.size) {
      changed.forEach(id=>land.rebuild(id))
      land.relight(changed)
      map.draw(state.terrain)
      for (const {at} of fort?.settle()||[]) fx.play('broken',at)
    }
    land.tick(2)
    follow()
    if (width!==root.clientWidth || height!==root.clientHeight) {
      width=root.clientWidth
      height=root.clientHeight
      renderer.setPixelRatio(ratio)
      renderer.setSize(width,height)
      dot.value=renderer.getPixelRatio()
      camera.aspect=width/height
      camera.updateProjectionMatrix()
    }
    state.units.forEach((u,i)=>{
      const a=actors[i], p=a.root.position, mine=aim && u.id===state.active
      const moved=Math.hypot(u.x-p.x,u.z-p.z)
      a.root.visible=u.alive && known(u)
      p.copy(u)
      a.shadow.visible=!u.falling
      const up=u.id===state.active && state.climb ? 1 : 0       // hand over hand
      a.stride=up ? now*.007 : u.falling ? 1 : moved>.0005 && moved<1 ? (a.stride+moved*4.5)%(Math.PI*2) : moved<.0005 && !reduced.matches ? a.stride*Math.exp(-12*dt) : a.stride
      a.held=Math.max(0,(a.held||0)-dt)
      a.kick=(a.kick||0)*Math.exp(-11*dt)
      const still=a.held>0 && !mine, face=mine ? aim.yaw : still ? a.yaw : u.yaw ?? 0, by=reduced.matches || big() ? 0 : a.kick
      a.root.rotation.y=face
      a.root.position.x-=Math.sin(face)*by*.14
      a.root.position.z-=Math.cos(face)*by*.14
      a.pose(a.stride,mine ? aim.pitch : still ? a.pitch+by*.3 : 0,up)
      const far=p.distanceTo(camera.position)>(a.plain.root.visible ? 11 : 13) && !mine     // two distances, so it cannot flicker
      a.plain.root.visible=u.alive && known(u) && far
      a.behead?.(mine && scoped.on>.5 && !big())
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
        for (const m of [p.model,p.plain]) {
          scene.remove(m)
          m.geometry.dispose()
          m.material.dispose()
        }
        Object.assign(p,lodge(b.team,p.walls=walls))
      }
      const far=camera.position.distanceTo(b)>(p.plain.visible ? 17 : 19)
      p.model.visible=b.alive && !far
      p.plain.visible=b.alive && far
      p.model.position.copy(b)
      p.plain.position.copy(b)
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
      const kick=s.yaw!==undefined && u && !s.carried && !reduced.matches && u.weapon===s.weapon ? actors[state.units.indexOf(u)].kick||0 : 0
      show.root.position.x-=Math.sin(show.root.rotation.y)*kick*.3
      show.root.position.z-=Math.cos(show.root.rotation.y)*kick*.3
      const text=words.weapons[s.weapon]+' '+s.rounds
      if (g.tag.textContent!==text) g.tag.textContent=text
      g.tag.style.setProperty('--team',u ? skin.teams[u.team].css : '#fff')
    })
    const shot=state.shots[0]
    const initial=lastTurn==='', whose=state.turn+state.active      // a new turn, or another operator in it
    if (lastTurn!==whose) {
      input.cancel()
      lay.close()
      armed=false
      impact=null
      rig.centre()
      lastTurn=whose
      const enemy=state.units.find(u=>u.alive && u.team!==unit().team)
      if (squadGame) rig.face(unit().team ? Math.PI/2 : -Math.PI/2,initial)
      else if (enemy) rig.face(Math.atan2(unit().x-enemy.x,unit().z-enemy.z),initial)
    }
    if (placing()!==null && unit().team!==placing()) state.active='ab'[placing()]+1
    armSpecials()
    muster()
    const disabled=!playable()
    const setting=placing()!==null, held=disabled && !setting
    if (endTurn.disabled!==held) endTurn.disabled=held
    label(endTurn,setting ? words.setup.ready : words.dig)
    if (root.classList.contains('placing')!==(state.phase==='setup')) { root.classList.toggle('placing',state.phase==='setup'); rig.above(state.phase==='setup') }
    if (wall) { wall.visible=setting; wall.position.x=(placing() ? 1 : -1)*SQUAD.line }
    if (jet.disabled!==disabled) jet.disabled=disabled
    if (jet.hidden===!!unit().kit.jet) jet.hidden=!jet.hidden      // only with a delivered jet pack
    const jets=words.jet+' '+unit().jets
    if (jet.textContent!==jets) jet.textContent=jets
    if (jet.getAttribute('aria-pressed')!==String(armed)) jet.setAttribute('aria-pressed',armed)
    ring.visible=(playable() || setting) && !(scoped.on>.3)
    const end=state.phase==='aim' && (state.route?.at(-1) ?? state.target)
    way.visible=!!end && end.y!==undefined
    if (way.visible) { way.position.copy(end).y+=.1; way.rotation.y=reduced.matches ? 0 : now*.002 }
    if (view.map) map.tick(state.phase==='setup' ? {...state,units:state.units.filter(known)} : state,now,rig.yaw,aim && guide)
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
    if (input.frozen()) rig.still()
    else rig.move(dt,{subject:handle(),shot:shot || state.phase!=='over' && impact,first:initial,solid:land.solid})
    // First person: the camera goes to the eyes of the shooter, or behind the big gun, and comes back when the aim is gone.
    const through=view.first && aim && playable()
    if (through && lay.aim) rig.face(aim.yaw+Math.PI,true)
    scoped.move(dt,through && {at:handle(),yaw:aim.yaw,pitch:aim.pitch,big:big()},reduced.matches)
    const spied=scout.flying ? state.units.filter(f=>f.alive && f.team!==unit().team) : []
    spy=scout.tick(dt,spied,land.solid,eye,reduced.matches)
    for (const c of [...crates]) {             // care packages come down, stand a moment and are gone
      const {y}=c.model.position
      if (y>c.ground) c.model.position.y=Math.max(c.ground,y-dt*9)
      else if ((c.wait-=dt)<0) uncrate(c)
    }
    backdrop.move(camera,reduced.matches ? 0 : dt,state.wind)
    // Draw shadows again only when something that casts one has moved or changed.
    let casting=changed.size
    for (const a of actors) casting+=a.root.position.x+a.root.position.y*3+a.root.position.z*7+a.root.rotation.y*11+a.stride*13+a.root.visible*17
    for (const s of state.shots) casting+=s.x*19+s.y*23+s.z*29
    for (const g of guns) casting+=g.root.position.x*37+g.root.position.y*41+g.root.position.z*43+g.root.rotation.y*47+(g.root.visible ? 53 : 0)+g.plain.root.position.x*31+g.plain.root.position.y*29+g.plain.root.visible*59
    for (const {model} of crates) casting+=model.position.y*67+1
    for (const {model,plain} of posts) casting+=model.position.y*59+model.visible*61+plain.visible*73
    casting+=aim ? aim.pitch*31 : 0
    const cameraIdle=casting===cast && !aim && !shot && !rig.shake && !fx.busy && camera.position.distanceTo(seen)<.0005
    seen.copy(camera.position)
    pace++
    if (casting!==cast && (tier==='high' || pace%2)) { cast=casting; renderer.shadowMap.needsUpdate=true }
    fx.tick(dt,state.shots)
    const labels=[]
    function markAt(el,active=false) {
      const x=(point.x+1)*width/2, y=(1-point.y)*height/2
      if (x<0 || x>width || y<0 || y>height) { el.hidden=true; return }
      if (active) labels.unshift({el,x,y})
      else labels.push({el,x,y})
    }
    const facts=(aim || spy) && playable() ? scout.foes(state,unit(),now) : []
    state.units.forEach((u,i)=>{
      const a=actors[i]
      point.copy(a.root.position)
      point.y+=1.85
      point.project(camera)
      const hidden=!u.alive || !known(u) || Math.abs(point.z)>1 || u.id===state.active && scoped.on>.3
      if (a.mark.hidden!==hidden) a.mark.hidden=hidden
      if (!a.mark.hidden) markAt(a.mark,u.id===state.active)
      if (a.shown!==u.health) a.bar.style.setProperty('--health',(a.shown=u.health)+'%')
      label(a.name,who(u)+(state.teams[u.team].lab?.id===u.id ? ' '+words.lab.tag : u.dug ? ' ▲' : u.ablaze ? ' ♨' : ''))
      const now_=u.id===state.active, fact=facts.find(f=>f.id===u.id)
      a.mark.classList.toggle('now',now_)
      a.mark.classList.toggle('dug',!!u.dug)
      const fuel=room.test ? '100%' : now_ ? Math.round(Math.min(1,state.walkLeft/(squadGame ? SQUAD : WALK).metres)*100)+'%' : '0%'
      if (a.fuel.style.width!==fuel) a.fuel.style.width=fuel
      const told=fact ? fact.metres.toFixed(0)+' m'+(fact.masked ? ' '+words.recon.masked : '') : ''
      if ((a.mark.dataset.far||'')!==told) a.mark.dataset.far=told
      if (a.hurtFor>0 && (a.hurtFor-=dt)<=0) a.hurt.textContent=''
    })
    state.bases.forEach((b,i)=>{
      const p=posts[i]
      point.copy(b).y+=3.4
      point.project(camera)
      const hidden=!b.alive || Math.abs(point.z)>1
      if (p.mark.hidden!==hidden) p.mark.hidden=hidden
      if (!p.mark.hidden) markAt(p.mark)
      if (p.shown!==b.health) p.bar.style.setProperty('--health',(p.shown=b.health)/(BASE.health+TECH.walls.health*state.teams[b.team].tech.walls)*100+'%')
      const {nuke}=state.teams[b.team].tech
      label(p.name,nuke ? words.lab.progress(nuke,TECH.nuke.steps) : words.baseName)
      if (p.hurtFor>0 && (p.hurtFor-=dt)<=0) p.hurt.textContent=''
    })
    for (const g of guns) {
      if (!g.root.visible && !g.plain.root.visible) { g.tag.hidden=true; continue }
      point.copy((g.root.visible ? g : g.plain).root.position)
      const close=point.distanceTo(camera.position)<28
      point.y+=2
      point.project(camera)
      g.tag.hidden=!close || Math.abs(point.z)>1
      if (!g.tag.hidden) markAt(g.tag)
    }
    if (!cameraIdle || pace%2) renderer.render(scene,camera)      // half as often while nothing moves: cooler, and easier on the battery
    glimpse()
    frames++
    if (now-start>=1000) {
      fps=Math.round(frames*1000/(now-start))
      if (now-start>1500) warden.rest()        // the page was hidden or stalled
      else if (choice==='auto' && warden.feed(fps)!==null) { reached=warden.step; setLook('auto') }
      frames=0
      start=now
    }
    const wind=Math.hypot(state.wind.x,state.wind.z), hp=team=>state.units.filter(u=>u.team===team).reduce((sum,u)=>sum+Math.ceil(u.health),0), me=unit(), turned=360-rig.yaw/DAY
    audio.wind(wind)
    hud.bar({call:(me.role || words.hud.defaultClass).toUpperCase(),ammo:big() ? stationOf(state,me)?.rounds ?? 0 : '∞',state:`${words.hud.health} ${Math.ceil(me.health)}${me.dug ? ' · '+words.hud.dug : ''}`,
      heading:((turned%360)+360)%360,lay:solved ? solved.bearing : null,foes:state.units.filter(u=>u.alive && known(u) && u.team!==me.team).map(u=>({bearing:bearing(me,u),css:skin.teams[u.team].css})),
      clock:room.test ? '∞' : squadGame ? (state.phase==='setup' ? SQUAD.metres : Math.floor(state.walkLeft))+' m' : String(Math.ceil(state.ticksLeft/60)),left:room.test ? 1 : squadGame ? state.phase==='setup' ? 1 : state.walkLeft/SQUAD.metres : Math.min(1,state.ticksLeft/2700),late:squadGame ? state.phase==='aim' && state.walkLeft<4 : !room.test && state.ticksLeft<=600,
      wind:{speed:wind,turn:Math.atan2(state.wind.z,state.wind.x)+rig.yaw,bearing:bearing({x:0,z:0},state.wind),high:wind>=STRONG},score:`${hp(0)} : ${hp(1)}`})
    const flags=!solved ? [] : [solved.blocked && words.hud.flags.blocked,!solved.lands && words.hud.flags.off,solved.windy && words.hud.flags.wind(solved.drift.toFixed(1)),solved.lands && !solved.blocked && !solved.sees && words.hud.flags.masked].filter(Boolean)
    hud.solution(solved && {power:aim.power,held:input.powerLocked(),pitch:aim.pitch,bearing:solved.bearing,range:solved.lands ? solved.range : null,seconds:solved.seconds,
      flags:flags.length ? flags : [stray(state,me) ? words.rushed : words.steady],bad:solved.blocked || !solved.lands})
    const pixel=height/(2*Math.tan(camera.fov*Math.PI/360)), onScreen=(x,y,z)=>{ point.set(x,y,z); const far=point.distanceTo(camera.position); point.project(camera); return Math.abs(point.z)>1 ? null : {x:(point.x+1)*width/2,y:(1-point.y)*height/2,far} }
    const near2=[]
    if (solved?.lands) {                       // brackets round everyone the blast would reach
      const {blast}=strength(state,me,gunner().weapon)
      for (const u of state.units) if (u.alive && reach(u,solved.to.x,solved.to.y,solved.to.z)<blast) {
        const p=onScreen(u.x,u.y+.85,u.z)
        if (p) near2.push({x:p.x,y:p.y,size:Math.max(26,2.3*pixel/p.far),text:u.team===me.team ? words.hud.own : words.hud.lock,id:u.id,own:u.team===me.team})
      }
    }
    hud.lock(near2)
    const aimed=near2.filter(l=>!l.own).map(l=>l.id).join()
    if (aimed && aimed!==locked) audio.play('lock')
    locked=aimed
    hud.ticks(ruler.filter(m=>m.metres%10===0).slice(0,8).map(m=>{ const p=onScreen(m.x,m.y,m.z); return p && {x:p.x,y:p.y,text:String(m.metres)} }).filter(Boolean))
    // The range finder at the mouse, eight times a second.
    if (!hover || !playable() || input.frozen() || sliding) { if (found) { found=null; hud.find(null) } }
    else if (now-looked>120) {
      looked=now
      const at=scout.under(camera,hover.x,hover.y,width,height,land.solid)
      if (at) { const m=scout.measure(state,me,{x:at.x,y:at.y+.3,z:at.z}); found={text:`${m.metres.toFixed(1)} m  ${String(Math.round(m.bearing)%360).padStart(3,'0')}°  ${m.rise>=0 ? '+' : '−'}${Math.abs(m.rise).toFixed(1)}  ${m.masked ? words.recon.masked : words.recon.clear}`,masked:m.masked} }
      else found=null
      hud.find(found && {...found,...hover})
    }
    if (frames===0) label(rate,fps+' fps · '+tier)
    label(action,state.phase==='over' ? (state.winner==null?words.draw:(state.teams[state.winner].tech.nuke>=TECH.nuke.steps ? words.nukeWon : words.wins)(state.teams[state.winner].name))+(direct ? '' : ' · '+words.armory.earned(earned())) :
      live?.broken ? words.setup.broken : live && !live.here ? words.setup.gone : setting ? words.setup.hint : state.phase==='setup' ? words.setup.wait :
      shot ? words.flight : state.phase!=='aim' ? words.settle : live && !playable() ? words.setup.theirs : state.teams[unit().team].computer ? words.waiting : big() ? words.readyBig : words.ready)
    if (drone.disabled!==disabled) drone.disabled=disabled
    if (laidOn.disabled!==disabled) laidOn.disabled=disabled
    const up2=String(scout.flying), spent=!scout.flying && !scout.can(state.turn)
    if (drone.getAttribute('aria-pressed')!==up2) drone.setAttribute('aria-pressed',up2)
    drone.classList.toggle('spent',spent)
    weapons.forEach(b=>{
      const name=b.dataset.weapon, selected=name===unit().weapon
      if (!WEAPONS[name].station) {
        const out=!state.teams[state.teams[unit().team].computer ? 1-unit().team : unit().team].loadout[name]
        if (b.hidden!==out) b.hidden=out
      } else {
        const s=stationOf(state,unit()), text=String(s?.rounds??0)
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
      label(labHint,crew ? words.lab.busy(named(crew.id)) : words.lab.hint)
    }
    if (!lab.hidden) for (const [name,{title,go,drops,sends}] of Object.entries(subjects)) {
      const n=state.teams[unit().team].tech[name], of=TECH[name].steps
      if (drops) {
        drops.hidden=!n
        sends.forEach((b,i)=>{
          const to=state.units.find(u=>u.id==='ab'[unit().team]+(i+1))
          label(b,who(to)+(name==='arms' && to.kit.arms ? ' +'+to.kit.arms : to.kit[name] ? ' ✓' : ''))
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
    if (!armoury.open) placeLabels(root,labels,width,height)
    frame=requestAnimationFrame(render)
  }
  render(performance.now())
  return {input,turn,dispose(){
    ;[...crates].forEach(uncrate)
    window.removeEventListener('keydown',setupKey,true)
    curtain?.remove()
    cancelAnimationFrame(frame)
    typed.dispose()
    hud.dispose()
    root.classList.remove('aiming','laying','manual','placing','special','rack')
    land.dispose()
    fort?.dispose()
    ground.dispose()
    backdrop.dispose()
    fx.dispose()
    audio.dispose()
    root.removeEventListener('pointerup',wake)
    root.removeEventListener('click',wake)
    root.removeEventListener('click',tap)
    scene.traverse(o=>{
      o.geometry?.dispose()
      o.skeleton?.dispose()
      o.material?.dispose()
    })
    film.dispose()
    for (const o of sheet.children) { o.geometry.dispose(); o.material.dispose() }
    renderer.dispose()
    renderer.forceContextLoss()
  },cancelControl}
}
