import * as T from './three.module.min.js'

// One pool of particles and one of rings for the whole game. A skin says what each moment looks like.
// burst: {count, colours, speed, up, size, life, fall, drag}   ring: {colour, from, to, life}
const MAX=420
export function effects(scene, table, calm) {
  const position=new Float32Array(MAX*3), colour=new Float32Array(MAX*3), look=new Float32Array(MAX*2)
  const live=Array.from({length:MAX},()=>null)
  const g=new T.BufferGeometry()
  const attribute=(name,array,size)=>g.setAttribute(name,new T.BufferAttribute(array,size).setUsage(T.DynamicDrawUsage))
  attribute('position',position,3)
  attribute('color',colour,3)
  attribute('look',look,2)
  const uniforms={height:{value:400}}
  const dots=new T.Points(g,new T.ShaderMaterial({uniforms,transparent:true,depthWrite:false,vertexColors:true,
    vertexShader:`attribute vec2 look;uniform float height;varying vec3 c;varying float a;
      void main(){c=color;a=look.y;vec4 p=modelViewMatrix*vec4(position,1.);gl_Position=projectionMatrix*p;gl_PointSize=look.x*height/max(.5,-p.z);}`,
    fragmentShader:`varying vec3 c;varying float a;void main(){float d=length(gl_PointCoord-.5);if(d>.5||a<=0.)discard;
      gl_FragColor=vec4(c,a*smoothstep(.5,.3,d));
      #include <colorspace_fragment>
    }`}))
  dots.frustumCulled=false
  scene.add(dots)
  const flat=new T.RingGeometry(.86,1,48).rotateX(-Math.PI/2)
  const rings=Array.from({length:4},()=>{
    const r=new T.Mesh(flat,new T.MeshBasicMaterial({transparent:true,depthWrite:false,side:T.DoubleSide}))
    r.visible=false
    scene.add(r)
    return r
  })
  const paint=new T.Color()
  let next=0, turn=0
  function burst(b,at,along) {
    const count=Math.ceil(b.count*(calm() ? .35 : 1))
    for (let k=0;k<count;k++) {
      const i=next=(next+1)%MAX, a=Math.random()*Math.PI*2, y=Math.random()*2-1, s=Math.sqrt(1-y*y), v=b.speed*(.35+.65*Math.random())
      paint.set(b.colours[Math.floor(Math.random()*b.colours.length)])
      paint.toArray(colour,i*3)
      position.set([at.x,at.y,at.z],i*3)
      live[i]={vx:Math.cos(a)*s*v+(along?.x||0),vy:y*v+(b.up||0)+(along?.y||0),vz:Math.sin(a)*s*v+(along?.z||0),
        t:0,life:b.life*(.6+.4*Math.random()),size:b.size*(.7+.6*Math.random()),fall:b.fall||0,drag:b.drag||0,grow:b.grow||0}
    }
  }
  function play(name,at,along) {
    const e=table[name]
    if (!e) return
    for (const b of e.bursts||[]) burst(b,at,along)
    if (e.ring) {
      const r=rings[turn=(turn+1)%rings.length]
      r.position.copy(at)
      r.material.color.set(e.ring.colour)
      r.userData={...e.ring,t:0}
      r.visible=true
    }
  }
  function tick(dt,height) {
    uniforms.height.value=height
    for (let i=0;i<MAX;i++) {
      const p=live[i]
      if (!p) continue
      p.t+=dt
      const part=p.t/p.life
      if (part>=1) { live[i]=null; look[i*2+1]=0; continue }
      const keep=Math.max(0,1-p.drag*dt)
      p.vx*=keep; p.vz*=keep; p.vy=p.vy*keep-p.fall*dt
      position[i*3]+=p.vx*dt; position[i*3+1]+=p.vy*dt; position[i*3+2]+=p.vz*dt
      look[i*2]=p.size*(1+p.grow*part)
      look[i*2+1]=1-part*part
    }
    for (const name of ['position','color','look']) g.attributes[name].needsUpdate=true
    for (const r of rings) {
      if (!r.visible) continue
      const u=r.userData, part=(u.t+=dt)/u.life
      if (part>=1) { r.visible=false; continue }
      r.scale.setScalar(calm() ? u.to : u.from+(u.to-u.from)*(1-(1-part)**2))
      r.material.opacity=(1-part)*.9
    }
  }
  function clear() {
    live.fill(null)
    look.fill(0)
    rings.forEach(r=>{r.visible=false})
  }
  return {play,tick,clear}
}
