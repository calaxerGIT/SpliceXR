// What lies far away: three rows of ridges in the haze, radar stations on them, and dust in the air. They stand still in the world
// while the sky travels with the camera, so near and far slide past each other. All of it is unlit and small: a few draw calls.
import * as T from '../../three.module.min.js'
import {BEAMS,lightwork} from '../../light.js'

const ROWS=[[88,0x454c4d,-6,17,3],[106,0x626968,-3,24,8],[124,0x858a85,2,34,15]], ROUND=170      // distance, colour, lowest and highest crest, seed
const HAZE=new T.Color(0xb3a78e), GLOW=0xff5a3c
const crest=(a,seed)=>.5+.22*Math.sin(a*3+seed)+.16*Math.sin(a*7+seed*2.3)+.09*Math.sin(a*17+seed*5)+.06*Math.sin(a*41+seed)+.05*Math.abs(Math.sin(a*29+seed*3))+.03*Math.sin(a*83+seed*7)
export function horizon(scene) {
  const position=[], colour=[], index=[], tint=new T.Color(), feet=new T.Color()
  for (const [far,paint,low,high,seed] of ROWS) {
    const first=position.length/3
    for (let i=0;i<=ROUND;i++) {
      const a=i/ROUND*Math.PI*2, up=low+(high-low)*Math.max(0,crest(a,seed)), r=far+4*Math.sin(a*5+seed)
      for (const [y,k] of [[up,0],[up*.45-6,.45],[-34,1]]) {      // darker crests, and feet that dissolve in the haze
        position.push(Math.cos(a)*r,y,Math.sin(a)*r)
        tint.set(paint)
        feet.copy(tint).lerp(HAZE,k)
        colour.push(feet.r,feet.g,feet.b)
      }
      if (i<ROUND) for (const k of [0,1]) { const p=first+i*3+k; index.push(p,p+1,p+3,p+3,p+1,p+4) }
    }
  }
  const shape=new T.BufferGeometry()
  shape.setAttribute('position',new T.Float32BufferAttribute(position,3))
  shape.setAttribute('color',new T.Float32BufferAttribute(colour,3))
  shape.setIndex(index)
  const flat=new T.MeshBasicMaterial({vertexColors:true,fog:false,side:T.DoubleSide,toneMapped:false}), ridges=new T.Mesh(shape,flat)
  ridges.frustumCulled=false
  ridges.renderOrder=.9                        // after the ground, before the sky
  scene.add(ridges)
  // The valley under the islands and the mountains that close it in. Scenery only: the rules end at the islands,
  // and whoever falls off them is lost long before reaching this floor. One draw call, coloured once.
  {
    const RINGS=[[0,-17],[30,-18],[52,-15],[61,-4],[68,7],[74,2],[82,-12]], N=96, at=[], paint=[], rock=new T.Color()
    const corner=(r,i)=>{
      const [radius,height]=RINGS[r], a=i%N/N*Math.PI*2, peak=r<3 ? 0 : crest(a,11+r*.7)
      const far=radius+(r>1 ? 4*Math.sin(a*7+r*2)+2*Math.sin(a*19+r) : 0)
      const y=height+(r<3 ? Math.sin(a*9+r*3)*1.4*(r>0) : (peak-.5)*(r===4 ? 22 : 9))
      return [Math.cos(a)*far,y,Math.sin(a)*far]
    }
    for (let r=0;r<RINGS.length-1;r++) for (let i=0;i<N;i++) {
      for (const face of [[corner(r,i),corner(r,i+1),corner(r+1,i)],[corner(r+1,i),corner(r,i+1),corner(r+1,i+1)]]) {
        const [a,b,c]=face.map(v=>new T.Vector3(...v)), n=b.clone().sub(a).cross(c.clone().sub(a)).normalize()
        if (n.y<0) n.negate()
        const up=(a.y+b.y+c.y)/3, lit=.72+.42*Math.max(0,n.x*.5+n.y*.55-n.z*.35)
        rock.set(up>6 ? 0x8b8577 : up>-8 ? (i*7+r)%5 ? 0x756a55 : 0x66664a : 0x6f6a4c).multiplyScalar(lit).lerp(HAZE,Math.max(.18,Math.min(.7,.45-up*.02)))
        for (const v of face) { at.push(...v); paint.push(rock.r,rock.g,rock.b) }
      }
    }
    const land=new T.BufferGeometry()
    land.setAttribute('position',new T.Float32BufferAttribute(at,3))
    land.setAttribute('color',new T.Float32BufferAttribute(paint,3))
    const range=new T.Mesh(land,flat)
    range.frustumCulled=false
    range.renderOrder=.85
    scene.add(range)
  }
  // Radar stations: a lattice mast, or a dish that turns, with a red lamp on top.
  const dark=new T.MeshBasicMaterial({color:0x353c3e,fog:false,side:T.DoubleSide,toneMapped:false}), red=new T.MeshBasicMaterial({color:GLOW,fog:false,toneMapped:false})
  const mast=new T.CylinderGeometry(.12,.7,13,4,1), bar=new T.BoxGeometry(3,.22,.22), hut=new T.BoxGeometry(3,2,3), bowl=new T.SphereGeometry(2.6,10,4,0,Math.PI*2,0,1), bulb=new T.SphereGeometry(.34,6,4)
  const dishes=[], lamps=[]
  for (const [row,a,dish] of [[0,.55,1],[0,2.35,0],[0,3.85,1],[1,1.4,0],[1,5.35,1],[1,4.6,0]]) {
    const [far,,low,high,seed]=ROWS[row], site=new T.Group(), add=(g,m,x,y,z)=>{const o=new T.Mesh(g,m);o.position.set(x,y,z);site.add(o);return o}
    add(hut,dark,0,.6,0)
    if (dish) {
      const head=new T.Group()
      head.position.y=4.2
      site.add(head)
      add(new T.CylinderGeometry(.35,.6,3.4,6),dark,0,2.6,0)
      const b=new T.Mesh(bowl,dark)
      b.rotation.x=1.1
      b.position.z=-.6
      head.add(b)
      dishes.push(head)
      lamps.push(add(bulb,red,0,6.4,0))
    } else {
      add(mast,dark,0,7,0)
      for (const y of [6,9,11.5]) add(bar,dark,0,y,0)
      lamps.push(add(bulb,red,0,13.8,0))
    }
    site.position.set(Math.cos(a)*(far+4*Math.sin(a*5+seed)-.6),low+(high-low)*crest(a,seed)-.6,Math.sin(a)*(far+4*Math.sin(a*5+seed)-.6))
    site.rotation.y=-a
    site.traverse(o=>{o.renderOrder=.8;o.castShadow=false})
    scene.add(site)
  }
  // Dust: specks in a box round the camera that wraps, so there is always the same amount and nothing is ever made.
  const COUNT=220, SIZE=44, specks=new Float32Array(COUNT*3), move={value:new T.Vector3()}, scale={value:1}
  for (let i=0;i<specks.length;i++) specks[i]=Math.random()*SIZE
  const cloud=new T.BufferGeometry()
  cloud.setAttribute('position',new T.BufferAttribute(specks,3))
  const dust=new T.Points(cloud,new T.ShaderMaterial({transparent:true,depthWrite:false,uniforms:lightwork({move,scale}),
    vertexShader:`${BEAMS}
    uniform vec3 move;uniform float scale;varying float a;void main(){
      vec3 p=mod(position+move-cameraPosition,${SIZE}.)-${SIZE/2}.;float far=length(p);a=smoothstep(${SIZE/2}.,9.,far)*smoothstep(1.5,5.,far);vec3 to=p/far;a*=(.25+1.5*pow(max(0.,dot(to,sunWay)),3.)+.35)*(.2+.8*sunny(p+cameraPosition));
      vec4 v=viewMatrix*vec4(p+cameraPosition,1.);gl_Position=projectionMatrix*v;gl_PointSize=clamp(scale*(.8+fract(position.x*7.))*16./-v.z,1.,4.*scale);}`,
    fragmentShader:`varying float a;void main(){gl_FragColor=vec4(.83,.76,.62,a*.5);
      #include <colorspace_fragment>
    }`}))
  dust.frustumCulled=false
  dust.renderOrder=2
  scene.add(dust)
  let time=0
  return {
    move(dt,wind) {                            // wind: {x, z} as in the rules
      time+=dt
      for (const d of dishes) d.rotation.y+=dt*.5
      const lit=time%1.6<.9
      if (lamps[0].visible!==lit) for (const l of lamps) l.visible=lit
      move.value.x=(move.value.x+(wind.x*1.7+.12)*dt)%(SIZE*100)
      move.value.y=(move.value.y-(.16-Math.sin(time*.6)*.1)*dt)%(SIZE*100)
      move.value.z=(move.value.z+wind.z*1.7*dt)%(SIZE*100)
    },
    level(name,ratio) { cloud.setDrawRange(0,{low:70,medium:140,high:COUNT}[name]); scale.value=ratio }
  }
}
