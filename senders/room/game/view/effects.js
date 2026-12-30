import * as T from './three.module.min.js'
import {glare} from './shapes.js'
import {sun} from './light.js'

// Pooled, instanced and unlit: at most three draw calls for all particles, one for all tracers, plus one for each ring. Nothing is
// created during play. A skin says what each moment looks like.
// burst: {kind: 'chip' | 'smoke' | 'spark', count, colours, speed, up, size, life, fall, drag, grow, flash, drift}. Wind carries smoke along, and
// sparks by their `drift`. Chips bounce, slide and come to rest on the ground.
// light: {colour, reach, life, power}, one moving light for the ground and the models, without the cost of a real one
// ring: {colour, from, to, life}     glow: {colour, size}, a halo that follows a shot
const POOL={chip:120,smoke:150,spark:180}, TRAILS=8, LINKS=40
/** world: {solid(x, y, z), wind(), camera} */
export function effects(scene, table, calm, world) {
  const live={}, draw={}
  let share=1
  function cloud(kind, additive) {             // flat dots that always face the camera
    const g=new T.InstancedBufferGeometry(), size=POOL[kind], arrays={spot:new Float32Array(size*3),tint:new Float32Array(size*3),look:new Float32Array(size*2)}
    g.setAttribute('position',new T.Float32BufferAttribute([-1,-1,0,1,-1,0,1,1,0,-1,1,0],3))
    g.setIndex([0,1,2,0,2,3])
    for (const [name,array] of Object.entries(arrays)) g.setAttribute(name,new T.InstancedBufferAttribute(array,array.length/size).setUsage(T.DynamicDrawUsage))
    const mesh=new T.Mesh(g,new T.ShaderMaterial({transparent:true,depthWrite:false,blending:additive ? T.AdditiveBlending : T.NormalBlending,uniforms:additive ? {} : {sunWay:sun.sunWay,sunTint:sun.sunTint,glareAt:glare.at,glareTint:glare.tint},
      vertexShader:`attribute vec3 spot,tint;attribute vec2 look;varying vec2 at;varying vec4 c;${additive ? '' : 'uniform vec3 sunWay;varying vec4 lamp;varying vec3 where;'}
        void main(){at=position.xy;${additive ? '' : 'where=spot;lamp=vec4((viewMatrix*vec4(sunWay,0.)).xyz,max(0.,dot(normalize(spot-cameraPosition),sunWay)));'}c=vec4(tint,look.y);vec4 p=modelViewMatrix*vec4(spot,1.);p.xy+=position.xy*look.x*.5;gl_Position=projectionMatrix*p;}`,
      fragmentShader:additive ? `varying vec2 at;varying vec4 c;void main(){float d=length(at);if(d>1.)discard;
        gl_FragColor=vec4(c.rgb,c.a*pow(1.-d,1.6));
        #include <colorspace_fragment>
      }` : `varying vec2 at;varying vec4 c,lamp;varying vec3 where;uniform vec3 sunTint,glareTint;uniform vec4 glareAt;
        float r(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
        float v(vec2 p){vec2 i=floor(p),f=fract(p);f*=f*(3.-2.*f);return mix(mix(r(i),r(i+vec2(1.,0.)),f.x),mix(r(i+vec2(0.,1.)),r(i+vec2(1.)),f.x),f.y);}
        void main(){float d=length(at);if(d>1.)discard;      // a puff with a ragged edge, a lit side, and light through its thin parts
        vec2 p=at*2.1+fract(where.xz*.13)*7.;float n=v(p)*.62+v(p*2.3)*.38,thick=smoothstep(1.,.2,d+(n-.5)*.75);
        vec3 up=vec3(at,sqrt(max(0.,1.-d*d)));float side=dot(normalize(up+vec3(n-.5)),lamp.xyz)*.5+.5,k=max(0.,1.-distance(where,glareAt.xyz)/glareAt.w);
        vec3 lit=c.rgb*(.3+1.15*side*side)+sunTint*c.rgb*pow(lamp.w,4.)*(1.-thick)*2.+c.rgb*glareTint*k*k;
        gl_FragColor=vec4(lit,c.a*thick*.82);
        #include <colorspace_fragment>
      }`}))
    mesh.frustumCulled=false
    mesh.renderOrder=additive ? 3 : 2
    scene.add(mesh)
    return {
      put(n,p,size,alpha) {
        arrays.spot[n*3]=p.x; arrays.spot[n*3+1]=p.y; arrays.spot[n*3+2]=p.z
        arrays.tint[n*3]=p.r; arrays.tint[n*3+1]=p.g; arrays.tint[n*3+2]=p.b
        arrays.look[n*2]=size; arrays.look[n*2+1]=alpha
      },
      done(n) {
        g.instanceCount=n
        mesh.visible=n>0
        if (n) for (const name in arrays) g.attributes[name].needsUpdate=true
      },
      dispose() {}
    }
  }
  function chips() {
    const mesh=new T.InstancedMesh(new T.TetrahedronGeometry(.45),new T.MeshLambertMaterial({flatShading:true}),POOL.chip)
    const m=new T.Matrix4(), q=new T.Quaternion(), e=new T.Euler(), at=new T.Vector3(), size=new T.Vector3(), c=new T.Color()
    mesh.setColorAt(0,c)
    mesh.frustumCulled=false
    scene.add(mesh)
    return {
      put(n,p,s,alpha) {
        mesh.setMatrixAt(n,m.compose(at.set(p.x,p.y,p.z),q.setFromEuler(e.set(p.turn+p.angle,p.turn*2+p.angle*.7,0)),size.setScalar(s*Math.min(1,alpha*3))))
        mesh.setColorAt(n,c.setRGB(p.r,p.g,p.b))
      },
      done(n) {
        mesh.count=n
        mesh.visible=n>0
        if (n) mesh.instanceMatrix.needsUpdate=mesh.instanceColor.needsUpdate=true
      },
      dispose:()=>mesh.dispose()
    }
  }
  draw.chip=chips()
  draw.smoke=cloud('smoke',false)
  draw.spark=cloud('spark',true)
  const next={}
  for (const kind in POOL) {
    live[kind]=Array.from({length:POOL[kind]},()=>({x:0,y:0,z:0,r:0,g:0,b:0,vx:0,vy:0,vz:0,t:0,life:0,size:0,fall:0,drag:0,grow:0,turn:0,spin:0,angle:0,drift:0}))
    next[kind]=0
  }
  const flat=new T.RingGeometry(.86,1,48).rotateX(-Math.PI/2)
  const rings=Array.from({length:4},()=>{
    const r=new T.Mesh(flat,new T.MeshBasicMaterial({transparent:true,depthWrite:false,side:T.DoubleSide,toneMapped:false}))
    r.visible=false
    scene.add(r)
    return r
  })
  const paint=new T.Color(), halo={x:0,y:0,z:0,r:0,g:0,b:0}
  // Tracers: a ribbon behind every shot that always turns its broad side to the camera. All of them are one mesh.
  const tape=new T.BufferGeometry(), at=new Float32Array(TRAILS*LINKS*6), ink=new Float32Array(TRAILS*LINKS*8), order=[]
  for (let t=0;t<TRAILS;t++) for (let k=0;k<LINKS-1;k++) { const a=(t*LINKS+k)*2; order.push(a,a+1,a+2,a+2,a+1,a+3) }
  tape.setAttribute('position',new T.BufferAttribute(at,3).setUsage(T.DynamicDrawUsage))
  tape.setAttribute('color',new T.BufferAttribute(ink,4).setUsage(T.DynamicDrawUsage))
  tape.setIndex(order)
  const ribbon=new T.Mesh(tape,new T.MeshBasicMaterial({vertexColors:true,transparent:true,depthWrite:false,blending:T.AdditiveBlending,side:T.DoubleSide,toneMapped:false,fog:false}))
  ribbon.frustumCulled=ribbon.visible=false
  ribbon.renderOrder=3
  scene.add(ribbon)
  const trails=Array.from({length:TRAILS},()=>({id:null,n:0,fade:0,p:new Float32Array(LINKS*3),r:1,g:1,b:1,wide:.1}))
  const along=new T.Vector3(), look=new T.Vector3()
  function trace(dt,shots) {
    for (const s of shots) {
      if (trails.some(t=>t.id===s.id)) continue
      const t=trails.find(t=>!t.fade && t.id===null), glow=table[s.weapon]?.glow
      if (!t || !glow) continue
      paint.set(glow.colour)
      Object.assign(t,{id:s.id,n:0,fade:1,r:paint.r,g:paint.g,b:paint.b,wide:glow.size*.07})
    }
    let any=false
    trails.forEach((t,index)=>{
      const s=t.id!==null && shots.find(s=>s.id===t.id), base=index*LINKS
      if (s) {
        t.p.copyWithin(3,0,(LINKS-1)*3)
        t.p.set([s.x,s.y,s.z])
        t.n=Math.min(LINKS,t.n+1)
      } else { t.id=null; t.fade=Math.max(0,t.fade-dt*2.2) }
      if (t.fade) any=true
      for (let k=0;k<LINKS;k++) {
        const j=Math.min(k,Math.max(0,t.n-1))*3, i=(base+k)*6, c=(base+k)*8, next=Math.min(j+3,Math.max(0,t.n-1)*3), last=Math.max(0,j-3)
        const x=t.p[j], y=t.p[j+1], z=t.p[j+2], wide=t.fade ? t.wide*(1-k/LINKS*.7) : 0
        along.set(t.p[last]-t.p[next],t.p[last+1]-t.p[next+1],t.p[last+2]-t.p[next+2])
        look.set(world.camera.position.x-x,world.camera.position.y-y,world.camera.position.z-z)
        along.cross(look).normalize().multiplyScalar(wide*Math.max(1,look.length()*.045))      // never thinner than a pixel or two from afar
        at[i]=x+along.x; at[i+1]=y+along.y; at[i+2]=z+along.z
        at[i+3]=x-along.x; at[i+4]=y-along.y; at[i+5]=z-along.z
        const a=t.fade*(1-k/LINKS)**1.5*.9
        for (const o of [0,4]) { ink[c+o]=t.r; ink[c+o+1]=t.g; ink[c+o+2]=t.b; ink[c+o+3]=a }
      }
    })
    ribbon.visible=any
    if (any) tape.attributes.position.needsUpdate=tape.attributes.color.needsUpdate=true
  }
  // The one light: the newest flash while it lasts, or else the first shot in the air.
  const flare={t:1,life:0,reach:1,power:0,colour:new T.Color()}
  function shine(dt,shots) {
    flare.t+=dt
    const left=flare.life ? 1-flare.t/flare.life : 0, s=shots[0], glow=s && table[s.weapon]?.glow
    if (left>0) glare.tint.value.copy(flare.colour).multiplyScalar(flare.power*left*left)
    else if (glow) {
      glare.at.value.set(s.x,s.y,s.z,6)
      glare.tint.value.set(glow.colour).multiplyScalar(.9)
    } else glare.tint.value.setRGB(0,0,0)
  }
  let turn=0
  function burst(b,at) {
    if (b.flash && calm()) return              // Reduce Motion: no flashes
    const count=b.count<3 ? b.count : Math.ceil(b.count*share*(calm() ? .35 : 1)), kind=b.kind||'smoke'
    for (let k=0;k<count;k++) {
      const p=live[kind][next[kind]=(next[kind]+1)%POOL[kind]]
      const a=Math.random()*Math.PI*2, y=Math.random()*2-1, s=Math.sqrt(1-y*y), v=b.speed*(.35+.65*Math.random())
      paint.set(b.colours[Math.floor(Math.random()*b.colours.length)])
      Object.assign(p,{x:at.x,y:at.y,z:at.z,r:paint.r,g:paint.g,b:paint.b,vx:Math.cos(a)*s*v,vy:y*v+(b.up||0),vz:Math.sin(a)*s*v,t:0,life:b.life*(.6+.4*Math.random()),
        size:b.size*(.7+.6*Math.random()),fall:b.fall||0,drag:b.drag||0,grow:b.grow||0,turn:Math.random()*6,angle:0,spin:calm() ? 0 : 4+Math.random()*10,drift:b.drift ?? (kind==='smoke' ? 1 : 0)})
    }
  }
  function play(name,at) {
    const e=table[name]
    if (!e) return
    for (const b of e.bursts||[]) burst(b,at)
    if (e.light && !calm()) {
      Object.assign(flare,{t:0,life:e.light.life,reach:e.light.reach,power:e.light.power})
      flare.colour.set(e.light.colour)
      glare.at.value.set(at.x,at.y+.6,at.z,e.light.reach)
    }
    if (e.ring) {
      const r=rings[turn=(turn+1)%rings.length]
      r.position.copy(at)
      r.material.color.set(e.ring.colour)
      r.userData={...e.ring,t:0}
      r.visible=true
    }
  }
  function tick(dt,shots) {                    // shots: what halos and tracers follow
    const wind=world.wind()
    trace(dt,shots)
    shine(dt,shots)
    for (const kind in POOL) {
      let n=0
      for (const p of live[kind]) {
        if (p.t>=p.life) continue
        p.t+=dt
        const part=p.t/p.life
        if (part>=1) continue
        const keep=Math.max(0,1-p.drag*dt)
        p.vx*=keep; p.vz*=keep; p.vy=p.vy*keep-p.fall*dt
        const carried=p.drift*dt*Math.min(1,p.t*2)*.45
        p.x+=p.vx*dt+wind.x*carried; p.y+=p.vy*dt; p.z+=p.vz*dt+wind.z*carried
        p.angle+=p.spin*dt
        if (kind==='chip' && p.fall && world.solid(p.x,p.y,p.z)) {          // bounce with some loss, then lie still
          p.x-=p.vx*dt; p.y-=p.vy*dt; p.z-=p.vz*dt
          if (Math.abs(p.vy)<1.6) { p.vx*=.5; p.vz*=.5; p.vy=0; if (Math.hypot(p.vx,p.vz)<.4) p.fall=p.spin=p.vx=p.vz=0 }
          else { p.vy*=-.38; p.vx*=.62; p.vz*=.62; p.spin*=.6 }
        }
        if (kind!=='spark' || n<POOL.spark-TRAILS) draw[kind].put(n++,p,p.size*(1+p.grow*part),1-part*part)
      }
      if (kind==='spark') for (const shot of shots.slice(0,TRAILS)) {
        const glow=table[shot.weapon]?.glow
        if (!glow) continue
        paint.set(glow.colour)
        Object.assign(halo,{x:shot.x,y:shot.y,z:shot.z,r:paint.r,g:paint.g,b:paint.b})
        draw.spark.put(n++,halo,glow.size,.9)
      }
      draw[kind].done(n)
    }
    for (const r of rings) {
      if (!r.visible) continue
      const u=r.userData, part=(u.t+=dt)/u.life
      if (part>=1) { r.visible=false; continue }
      r.scale.setScalar(calm() ? u.to : u.from+(u.to-u.from)*(1-(1-part)**2))
      r.material.opacity=(1-part)*.9
    }
  }
  function clear() {
    for (const kind in POOL) for (const p of live[kind]) p.t=p.life=0
    rings.forEach(r=>{r.visible=false})
    for (const t of trails) { t.id=null; t.fade=0 }
    ribbon.visible=false
    flare.life=0
    glare.tint.value.setRGB(0,0,0)
  }
  return {play,tick,clear,live,get busy(){return ribbon.visible || flare.t<flare.life || Object.values(live).some(list=>list.some(p=>p.life>0))},set share(value){share=value},dispose(){for (const kind in draw) draw[kind].dispose()}}
}

// Quality steps, best first: [level, pixel ratio]. It only ever goes down, so it cannot swing back and forth.
// Automatic quality begins at medium. High is there for whoever picks it.
export const STEPS=[['high',1.5],['high',1.25],['medium',1.25],['medium',1],['low',1],['low',.75]], BEGIN=2
/** Fed once a second with the frame rate. Returns the new step when it lowers the quality, or null. */
export function governor(step=0) {
  let slow=0, wait=2, before=0, useless=0
  return {
    get step(){return step},
    rest(){wait=2;slow=0},                     // after a pause or a new map the next seconds say little
    feed(fps) {
      if (wait>0) { wait--; return null }
      if (before) {                            // did the last change help? Twice no: the limit is elsewhere, such as low power mode
        useless=fps<before*1.08 ? useless+1 : 0
        before=0
      }
      slow=fps<45 ? slow+1 : 0
      if (slow<2 || useless>=2 || step>=STEPS.length-1) return null
      before=fps
      slow=0
      wait=2
      return ++step
    }
  }
}
