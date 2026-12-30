import * as T from './three.module.min.js'
import {controls} from '../input/pull.js'
import {createGame,command,preview,step,LABELS} from '../rules/index.js'
import {terrain} from './terrain.js'

export function mount(root, room) {
  let first=0, level='easy'
  const create=()=>createGame({seed:crypto.getRandomValues(new Uint32Array(1))[0],first,
    teams:[{name:'Blue'},{name:'Red',computer:true,level}]})
  let state=create()
  const unit=()=>state.units.find(u=>u.id===state.active) || state.units[0]
  const playable=()=>state.phase==='aim' && !state.teams[unit().team].computer
  const fire=aim=>({type:'fire',id:state.active,...aim})
  const send=cmd=>playable() && command(state,{id:state.active,...cmd})
  const reduced = matchMedia('(prefers-reduced-motion: reduce)')
  const renderer = new T.WebGLRenderer({antialias:false})
  const canvas = renderer.domElement
  root.prepend(canvas)
  const scene = new T.Scene(), camera = new T.PerspectiveCamera(52,1,.1,120)
  scene.background = new T.Color(0x090f2a)
  scene.fog = new T.Fog(0x090f2a,26,85)
  const sun = new T.DirectionalLight(0xffedd1,2)
  sun.position.set(-6,10,4)
  scene.add(sun,new T.HemisphereLight(0xe8efff,0x9974ce,2))
  const stars=new T.BufferGeometry(), positions=[]
  const direction=new T.Vector3()
  for (let i=0;i<3000;i++) {
    direction.randomDirection().multiplyScalar(95)
    positions.push(direction.x,direction.y,direction.z)
  }
  stars.setAttribute('position',new T.Float32BufferAttribute(positions,3))
  const sky=new T.Points(stars,new T.PointsMaterial({color:0xacc3ff,size:1.5,sizeAttenuation:false,fog:false}))
  scene.add(sky)
  const planet=new T.Mesh(new T.SphereGeometry(11,36,24),new T.MeshLambertMaterial({color:0x6555bb,fog:false}))
  const belt=new T.Mesh(new T.RingGeometry(13,17,54),new T.MeshBasicMaterial({
    color:0xdda6ff,transparent:true,opacity:.65,side:T.DoubleSide,fog:false
  }))
  belt.rotation.x=Math.PI*.43
  belt.rotation.y=.32
  planet.add(belt)
  sky.add(planet)
  planet.position.set(69,-3,24)
  let land=terrain(scene,state.terrain)
  function orb(radius,color) {
    const obj=new T.Mesh(new T.SphereGeometry(radius,16,12),new T.MeshLambertMaterial({color}))
    scene.add(obj)
    return obj
  }
  const actors=state.units.map(u=>{
    const body=orb(.51,u.team ? 0xf53d26 : 0x1752eb), visor=orb(.32,0x132548)
    body.scale.set(.64,1.12,.64)
    for (const side of [-1,1]) {
      const boot=orb(.18,0x17233f)
      body.add(boot)
      boot.position.set(side*.23,-.53,.05)
      const arm=orb(.16,u.team ? 0xff7652 : 0x55baff)
      body.add(arm)
      arm.position.set(side*.51,-.06,0)
    }
    const beacon=orb(.09,0xffdd68)
    body.add(beacon)
    beacon.position.y=.61
    body.add(visor)
    visor.position.set(0,.12,.39)
    visor.scale.set(1,.65,.7)
    return body
  })
  // A small pack and contrasting stripe make the back of each pilot visible.
  for (const body of actors) {
    const pack=new T.Mesh(new T.BoxGeometry(.48,.45,.25),new T.MeshLambertMaterial({color:0x243453}))
    pack.position.set(0,-.07,-.44)
    const stripe=new T.Mesh(new T.BoxGeometry(.34,.065,.03),new T.MeshBasicMaterial({color:0xffda78}))
    stripe.position.set(0,.08,-.13)
    pack.add(stripe)
    body.add(pack)
  }
  const ring=new T.Mesh(new T.TorusGeometry(.72,.06,6,32),new T.MeshBasicMaterial({color:0xfff699}))
  ring.rotation.x=Math.PI/2
  const ball=orb(.22,0x17243d), blast=orb(1,0xffb127)
  blast.material.transparent=true
  // The rules cap flight at 1800 steps and sample the preview every third step.
  // Reuse one GPU buffer while dragging instead of reallocating every hand frame.
  const path=new T.BufferGeometry()
  const points=new T.BufferAttribute(new Float32Array(3*604),3).setUsage(T.DynamicDrawUsage)
  path.setAttribute('position',points)
  const line=new T.Line(path,new T.LineBasicMaterial({color:0x82ffff}))
  line.frustumCulled=false
  let range=0
  scene.add(line,ring)
  let yaw=0, desired=0, tilt=.31, aim, burst=0, lastTurn=-1
  const focus=new T.Vector3(), offset=new T.Vector3(), target=new T.Vector3()
  const ray=new T.Raycaster(), point=new T.Vector3()
  const get=s=>root.querySelector(s)
  const cursor=get('i'), status=get('output'), action=get('strong')
  const arrow=document.createElement('span')
  arrow.textContent='→'
  const health=document.createElement('span'), clock=document.createElement('span')
  status.append(health,LABELS.wind,arrow,clock)
  const weapons=['rocket','grenade','digger'].map(name=>{
    const b=document.createElement('button')
    b.dataset.weapon=name
    b.textContent=LABELS.weapons[name]
    b.onclick=()=>{if (!input.frozen()) send({type:'weapon',name})}
    get('footer').append(b)
    return b
  })
  const menu=document.createElement('nav')
  root.append(menu)
  function option(title,run) {
    const button=document.createElement('button')
    button.textContent=title
    button.onclick=run
    menu.append(button)
    return button
  }
  const difficulty=option('Easy',()=>{
    if (input.frozen()) return
    level={easy:'normal',normal:'hard',hard:'easy'}[level]
    difficulty.textContent=level[0].toUpperCase()+level.slice(1)
    room.message('Next game · '+difficulty.textContent)
  })
  const endTurn=option('End turn',()=>{
    if (input.frozen()) return
    input.cancel()
    send({type:'endTurn'})
  })
  option('New game',()=>{
    if (input.frozen()) return
    input.cancel()
    land.dispose()
    first=1-first
    state=create()
    land=terrain(scene,state.terrain)
    lastTurn=-1
    burst=accumulator=0
    tilt=.31
    smooth=null
    room.message(difficulty.textContent+" · "+state.teams[first].name+" starts")
  })
  const actor=()=>actors[state.units.indexOf(unit())]
  function project() {
    point.copy(actor().position).project(camera)
    return {x:(point.x+1)*canvas.clientWidth/2,y:(1-point.y)*canvas.clientHeight/2}
  }
  const input=controls({
    hit(x,y) {
      const b=document.elementFromPoint(x,y)?.closest('button')
      if (b && root.contains(b)) return ()=>b.click()
      if (!playable()) return null
      const p=project()
      if (Math.hypot(x-p.x,y-p.y)<36) return 'actor'
      ray.setFromCamera({x:x/canvas.clientWidth*2-1,y:1-y/canvas.clientHeight*2},camera)
      return ray.intersectObjects([...land.meshes.values()],false)[0]?.point
    },
    cursor(h) {
      cursor.hidden=!h
      if (h) cursor.style.transform=`translate(${h.x}px,${h.y}px)`
    },
    preview(value) {
      aim=value
      line.visible=!!aim
      if (!aim) return
      const arc=preview(state,fire(aim))
      const count=Math.min(points.count,arc.length)
      const last=arc.at(-1)
      range=last ? Math.hypot(last.x-unit().x,last.z-unit().z) : 0
      for (let i=0;i<count;i++) points.setXYZ(i,arc[i].x,arc[i].y,arc[i].z)
      path.setDrawRange(0,count)
      points.needsUpdate=true
    },
    heading:()=>yaw+Math.PI,
    look(dx,dy) {
      desired+=dx
      tilt=T.MathUtils.clamp(tilt+dy,.16,1.25)
    },
    fire:aim=>send(fire(aim)),
    walk:({x,z})=>send({type:'walk',x,z})
  })
  canvas.onpointerdown=e=>{
    canvas.setPointerCapture(e.pointerId)
    input.begin(e.pointerId,e.clientX,e.clientY,e.timeStamp)
  }
  canvas.onpointermove=e=>input.move(e.pointerId,e.clientX,e.clientY,e.timeStamp)
  canvas.onpointerup=e=>input.end(e.pointerId,e.timeStamp)
  canvas.onpointercancel=input.cancel
  let previous, smooth, impact
  function turn(h,v,t) {
    if (smooth && t<=smooth.h.time) return
    const next=room.filter(smooth,h,v,t)
    if (smooth && !input.frozen()) {
      desired-=(next.h.pos-smooth.h.pos)*Math.PI/180
      tilt=T.MathUtils.clamp(tilt-(next.v.pos-smooth.v.pos)*Math.PI/180,.16,1.25)
    }
    smooth=next
  }
  let quality=Math.min(1.25,devicePixelRatio)
  let accumulator=0, frame, width, height, frames=0, start=performance.now(), fps=0
  function render(now) {
    const dt=Math.min(.1,(now-(previous??now))/1000)
    previous=now
    input.tick(now)
    accumulator=Math.min(5/60,accumulator+dt)
    const changed=new Set()
    while (accumulator>=1/60) {
      accumulator-=1/60
      for (const event of step(state)) {
        if (event.type==='terrainChanged') for (const id of event.chunks) changed.add(id)
        if (event.type==='exploded') {
          impact=new T.Vector3().copy(event)
          blast.position.copy(event)
          blast.userData.radius=event.radius
          burst=.45
        }
      }
    }
    changed.forEach(land.rebuild)
    burst=Math.max(0,burst-dt)
    blast.visible=burst>0
    blast.scale.setScalar((blast.userData.radius||1)*(reduced.matches ? .6 : 1-burst*2))
    blast.material.opacity=burst*2
    if (width!==root.clientWidth || height!==root.clientHeight) {
      width=root.clientWidth
      height=root.clientHeight
      renderer.setPixelRatio(quality)
      renderer.setSize(width,height)
      camera.aspect=width/height
      camera.updateProjectionMatrix()
    }
    state.units.forEach((u,i)=>{
      actors[i].visible=u.alive
      actors[i].position.copy(u).y+=.8
      actors[i].rotation.y=u.yaw
    })
    const shot=state.shots[0]
    const initial=lastTurn===-1
    if (lastTurn!==state.turn) {
      input.cancel()
      impact=null
      lastTurn=state.turn
      const enemy=state.units.find(u=>u.alive && u.team!==unit().team)
      if (enemy) desired=Math.atan2(unit().x-enemy.x,unit().z-enemy.z)
      if (initial) yaw=desired
    }
    const disabled=!playable()
    if (endTurn.disabled!==disabled) endTurn.disabled=disabled
    ring.visible=playable()
    ring.position.copy(actor().position).y-=.65
    ball.visible=!!shot
    if (shot) ball.position.copy(shot)
    if (input.frozen()) desired=yaw
    if (!input.frozen()) {
      const blend=initial || reduced.matches ? 1 : 1-Math.exp(-6*dt)
      yaw+=Math.atan2(Math.sin(desired-yaw),Math.cos(desired-yaw))*blend
      target.copy(actor().position)
      target.x-=Math.sin(yaw)*2.5
      target.z-=Math.cos(yaw)*2.5
      if (!reduced.matches && (shot || impact)) target.copy(shot || impact)
      focus.lerp(target,blend)
      offset.setFromSphericalCoords(10,Math.PI/2-tilt,yaw)
      camera.position.copy(focus).add(offset)
      camera.lookAt(focus)
    }
    sky.position.copy(camera.position)
    renderer.render(scene,camera)
    frames++
    if (now-start>=1000) {
      fps=Math.round(frames*1000/(now-start))
      const scale=fps<40 ? Math.max(.625,quality*.75) : fps>55 ? Math.min(1.25,devicePixelRatio,quality+.125) : quality
      if (scale!==quality) { quality=scale; width=0 }
      frames=0
      start=now
    }
    const label=(el,text)=>{if(el.textContent!==text)el.textContent=text}
    const wind=Math.hypot(state.wind.x,state.wind.z)
    const angle=Math.atan2(state.wind.z,state.wind.x)+yaw
    arrow.style.transform='rotate('+angle+'rad)'
    const hp=team=>state.units.filter(u=>u.team===team).map(u=>u.health).join('·')
    label(health,`Blue ${hp(0)} | Red ${hp(1)}`)
    label(clock,`${wind.toFixed(1)} | ${Math.ceil(state.ticksLeft/60)}s · ${fps} fps`)
    label(action,state.phase==='over' ? (state.winner==null?'Draw':state.teams[state.winner].name+' wins') :
      aim ? `${input.powerLocked()?"Locked ":""}${Math.round(aim.power*100)}%  ·  ${Math.round(aim.pitch*180/Math.PI)}° · ${range.toFixed(1)} m` :
      shot ? 'In flight' : state.teams[unit().team].name+(playable()?' • Pull the robot to aim':' • Waiting'))
    weapons.forEach(b=>{
      const selected=b.dataset.weapon===unit().weapon
      if (b.getAttribute('aria-pressed')!==String(selected)) b.setAttribute('aria-pressed',selected)
    })
    frame=requestAnimationFrame(render)
  }
  render(performance.now())
  return {input,turn,dispose(){
    cancelAnimationFrame(frame)
    land.dispose()
    scene.traverse(o=>{
      o.geometry?.dispose()
      o.material?.dispose()
    })
    renderer.dispose()
    renderer.forceContextLoss()
  }}
}
