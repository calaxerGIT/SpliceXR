import * as T from './three.module.min.js'

// Pooled, instanced and unlit: at most three draw calls for all particles, plus one for each ring. Nothing is
// created during play. A skin says what each moment looks like.
// burst: {kind: 'chip' | 'smoke' | 'spark', count, colours, speed, up, size, life, fall, drag, grow, flash}
// ring: {colour, from, to, life}     glow: {colour, size}, a halo that follows a shot
const POOL={chip:110,smoke:110,spark:130}
export function effects(scene, table, calm) {
  const live={}, draw={}
  let share=1
  function cloud(kind, additive) {             // flat dots that always face the camera
    const g=new T.InstancedBufferGeometry(), size=POOL[kind], arrays={spot:new Float32Array(size*3),tint:new Float32Array(size*3),look:new Float32Array(size*2)}
    g.setAttribute('position',new T.Float32BufferAttribute([-1,-1,0,1,-1,0,1,1,0,-1,1,0],3))
    g.setIndex([0,1,2,0,2,3])
    for (const [name,array] of Object.entries(arrays)) g.setAttribute(name,new T.InstancedBufferAttribute(array,array.length/size).setUsage(T.DynamicDrawUsage))
    const mesh=new T.Mesh(g,new T.ShaderMaterial({transparent:true,depthWrite:false,blending:additive ? T.AdditiveBlending : T.NormalBlending,
      vertexShader:`attribute vec3 spot,tint;attribute vec2 look;varying vec2 at;varying vec4 c;
        void main(){at=position.xy;c=vec4(tint,look.y);vec4 p=modelViewMatrix*vec4(spot,1.);p.xy+=position.xy*look.x*.5;gl_Position=projectionMatrix*p;}`,
      fragmentShader:`varying vec2 at;varying vec4 c;void main(){float d=length(at);if(d>1.)discard;
        gl_FragColor=vec4(c.rgb,c.a*${additive ? 'pow(1.-d,1.6)' : 'smoothstep(1.,.35,d)*.8'});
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
    const mesh=new T.InstancedMesh(new T.TetrahedronGeometry(.62),new T.MeshBasicMaterial({toneMapped:false}),POOL.chip)
    const m=new T.Matrix4(), q=new T.Quaternion(), e=new T.Euler(), at=new T.Vector3(), size=new T.Vector3(), c=new T.Color()
    mesh.setColorAt(0,c)
    mesh.frustumCulled=false
    scene.add(mesh)
    return {
      put(n,p,s,alpha) {
        mesh.setMatrixAt(n,m.compose(at.set(p.x,p.y,p.z),q.setFromEuler(e.set(p.turn+p.t*p.spin,p.turn*2+p.t*p.spin*.7,0)),size.setScalar(s*Math.min(1,alpha*3))))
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
    live[kind]=Array.from({length:POOL[kind]},()=>({x:0,y:0,z:0,r:0,g:0,b:0,vx:0,vy:0,vz:0,t:0,life:0,size:0,fall:0,drag:0,grow:0,turn:0,spin:0}))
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
  let turn=0
  function burst(b,at) {
    if (b.flash && calm()) return              // Reduce Motion: no flashes
    const count=b.count<3 ? b.count : Math.ceil(b.count*share*(calm() ? .35 : 1)), kind=b.kind||'smoke'
    for (let k=0;k<count;k++) {
      const p=live[kind][next[kind]=(next[kind]+1)%POOL[kind]]
      const a=Math.random()*Math.PI*2, y=Math.random()*2-1, s=Math.sqrt(1-y*y), v=b.speed*(.35+.65*Math.random())
      paint.set(b.colours[Math.floor(Math.random()*b.colours.length)])
      Object.assign(p,{x:at.x,y:at.y,z:at.z,r:paint.r,g:paint.g,b:paint.b,vx:Math.cos(a)*s*v,vy:y*v+(b.up||0),vz:Math.sin(a)*s*v,t:0,life:b.life*(.6+.4*Math.random()),
        size:b.size*(.7+.6*Math.random()),fall:b.fall||0,drag:b.drag||0,grow:b.grow||0,turn:Math.random()*6,spin:calm() ? 0 : 4+Math.random()*10})
    }
  }
  function play(name,at) {
    const e=table[name]
    if (!e) return
    for (const b of e.bursts||[]) burst(b,at)
    if (e.ring) {
      const r=rings[turn=(turn+1)%rings.length]
      r.position.copy(at)
      r.material.color.set(e.ring.colour)
      r.userData={...e.ring,t:0}
      r.visible=true
    }
  }
  function tick(dt,shot) {                     // shot: what a halo follows this frame, or nothing
    for (const kind in POOL) {
      let n=0
      for (const p of live[kind]) {
        if (p.t>=p.life) continue
        p.t+=dt
        const part=p.t/p.life
        if (part>=1) continue
        const keep=Math.max(0,1-p.drag*dt)
        p.vx*=keep; p.vz*=keep; p.vy=p.vy*keep-p.fall*dt
        p.x+=p.vx*dt; p.y+=p.vy*dt; p.z+=p.vz*dt
        if (kind!=='spark' || n<POOL.spark-1) draw[kind].put(n++,p,p.size*(1+p.grow*part),1-part*part)
      }
      const glow=kind==='spark' && shot && table[shot.weapon]?.glow
      if (glow) {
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
  }
  return {play,tick,clear,live,set share(value){share=value},dispose(){for (const kind in draw) draw[kind].dispose()}}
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
