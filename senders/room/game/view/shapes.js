import * as T from './three.module.min.js'
import {BEAMS,lightwork} from './light.js'

// Joins simple shapes into one mesh with colours in its vertices, so a whole model costs one draw call.
// parts: [geometry, colour, [x,y,z], [turn x,y,z]?, [scale x,y,z]?, bone?]
// finishes: colour -> [roughness, metalness, glow]. A glow of -1 is camouflage cloth, -2 plain woven cloth. Colours without
// an entry are plastic. With `bones` the whole model bends as one: `bone` is the number of the one a part hangs on, or
// a function from a corner's place to [bone, other bone, share of the other], for cloth that stretches over a joint.
export function meld(parts, material, finishes={}, bones=null) {
  const position=[], normal=[], colour=[], finish=[], index=[], skin=[], weight=[], solids=[], c=new T.Color(), q=new T.Quaternion(), v=new T.Vector3()
  for (const [shape,paint,at,turn=[0,0,0],size=[1,1,1],bone=0] of parts) {
    const m=new T.Matrix4().compose(new T.Vector3(...at),q.setFromEuler(new T.Euler(...turn)),new T.Vector3(...size))
    shape.computeBoundingBox()
    const middle=shape.boundingBox.getCenter(new T.Vector3()), half=shape.boundingBox.getSize(new T.Vector3()).multiplyScalar(.5)
    const g=shape.clone(), first=position.length/3, look=finishes[paint]||[.6,0,0]
    if (coarse && !look[2] && half.length()*Math.max(...size.map(Math.abs))<coarse) { g.dispose(); shape.dispose(); continue }      // too small to see from afar
    g.applyMatrix4(m)
    solids.push({from:first,to:first+g.attributes.position.count,back:m.clone().invert().elements,middle,half,centre:middle.clone().applyMatrix4(m),reach:half.length()*Math.max(...size.map(Math.abs))})
    for (const n of g.attributes.position.array) position.push(n)
    for (const n of g.attributes.normal.array) normal.push(n)
    if (g.index) for (const i of g.index.array) index.push(first+i)      // corners that triangles share are worked out once
    else for (let i=0;i<g.attributes.position.count;i++) index.push(first+i)
    c.set(paint)
    for (let i=0;i<g.attributes.position.count;i++) {
      colour.push(c.r,c.g,c.b)
      finish.push(...look,1)
      if (bones) {
        const [a,b,share]=typeof bone==='function' ? bone(v.fromBufferAttribute(g.attributes.position,i)) : [bone,0,0]
        skin.push(a,b,0,0)
        weight.push(1-share,share,0,0)
      }
    }
    g.dispose()
    shape.dispose()
  }
  enclosed(position,normal,finish,solids)
  const out=new T.BufferGeometry()
  out.setAttribute('position',new T.Float32BufferAttribute(position,3))
  out.setAttribute('normal',new T.Float32BufferAttribute(normal,3))
  out.setAttribute('color',new T.Float32BufferAttribute(colour,3))
  out.setAttribute('finish',new T.Float32BufferAttribute(finish,4))
  if (bones) {
    out.setAttribute('skinIndex',new T.Uint16BufferAttribute(skin,4))
    out.setAttribute('skinWeight',new T.Float32BufferAttribute(weight,4))
  }
  out.setIndex(index)
  return bones ? rig(out,material,bones) : new T.Mesh(out,material)
}

/** A model that bends. bones: [parent, x, y, z] with places in the model's own space; every one hangs on an earlier one. */
export function rig(geometry, material, bones) {
  const mesh=new T.SkinnedMesh(geometry,material), made=[]
  for (const [parent,x,y,z] of bones) {
    const b=new T.Bone(), p=bones[parent]
    b.position.set(...(p ? [x-p[1],y-p[2],z-p[3]] : [x,y,z]))
    ;(made[parent]||mesh).add(b)
    made.push(b)
  }
  mesh.updateMatrixWorld(true)
  mesh.bind(new T.Skeleton(made))
  mesh.boundingSphere=new T.Sphere(new T.Vector3(0,.8,0),1.4)       // room for every pose
  return mesh
}

// How open each corner lies between the other parts, 0 to 1, worked out once. It darkens gaps and folds under pouches and plates.
function enclosed(position, normal, finish, solids) {
  let low=Infinity, high=-Infinity
  for (let i=0;i<position.length;i+=3) { low=Math.min(low,position[i],position[i+1]); high=Math.max(high,position[i],position[i+1]) }
  const far=Math.min(.45,Math.max(.05,(high-low)*.075)), steps=[.18*far,.5*far,far], near=[]
  for (const own of solids) {
    near.length=0
    for (const s of solids) if (s!==own && s.centre.distanceTo(own.centre)<s.reach+own.reach+far) near.push(s)
    if (near.length) for (let i=own.from;i<own.to;i++) {
      const x=position[i*3], y=position[i*3+1], z=position[i*3+2], a=normal[i*3], b=normal[i*3+1], c=normal[i*3+2]
      const flat=Math.abs(b)>.8 ? [1,0,0] : [0,1,0], u=[b*flat[2]-c*flat[1],c*flat[0]-a*flat[2],a*flat[1]-b*flat[0]], w=[b*u[2]-c*u[1],c*u[0]-a*u[2],a*u[1]-b*u[0]]
      let shut=0
      for (let k=0;k<5;k++) {
        const s=k===1 ? 1 : k===2 ? -1 : 0, t=k===3 ? 1 : k===4 ? -1 : 0
        const dx=a+u[0]*s+w[0]*t, dy=b+u[1]*s+w[1]*t, dz=c+u[2]*s+w[2]*t
        look: for (let n=0;n<3;n++) {
          const px=x+dx*steps[n], py=y+dy*steps[n], pz=z+dz*steps[n]
          for (const {back:e,middle,half} of near) {
            const lx=(e[0]*px+e[4]*py+e[8]*pz+e[12]-middle.x)/half.x, ly=(e[1]*px+e[5]*py+e[9]*pz+e[13]-middle.y)/half.y, lz=(e[2]*px+e[6]*py+e[10]*pz+e[14]-middle.z)/half.z
            if (lx*lx*lx*lx+ly*ly*ly*ly+lz*lz*lz*lz<1) { shut+=(k ? .17 : .32)*(1-n*.25); break look }
          }
        }
      }
      finish[i*4+3]=Math.max(.12,1-shut)
    }
  }
}

// Models seen from far away are built from the same parts with far fewer triangles.
let coarse=0
export const isCoarse=()=>!!coarse
export function simpler(make,least=.05) {     // least: parts smaller than this are left out
  coarse=least
  try { return make() } finally { coarse=0 }
}

/** Lets a model cast the shadow of a simpler one: both lie in one geometry, and each pass draws its own part. */
export function castAs(mesh, plain) {
  const g=mesh.geometry
  if (!g.userData.parts) {
    const own=g.attributes.position.count, from=g.index.count
    for (const name in g.attributes) {
      const a=g.attributes[name], b=plain.attributes[name], all=new a.array.constructor(a.array.length+b.array.length)
      all.set(a.array)
      all.set(b.array,a.array.length)
      g.setAttribute(name,new T.BufferAttribute(all,a.itemSize,a.normalized))
    }
    g.setIndex([...g.index.array,...Array.from(plain.index.array,i=>i+own)])
    g.userData.parts=[from,plain.index.count]
    g.setDrawRange(0,from)
  }
  const [from,rest]=g.userData.parts
  mesh.onBeforeShadow=()=>g.setDrawRange(from,rest)
  mesh.onAfterShadow=()=>g.setDrawRange(0,from)
}

/** A box with rounded edges that light runs smoothly over. `top` makes it narrower upwards. */
export function soft(w,h,d,r=.02,top=1) {
  if (coarse || r<.0115) return new T.BoxGeometry(w,h,d)  // too small to see the bend
  r=Math.min(r,w/2.01,h/2.01,d/2.01)
  const g=new T.BoxGeometry(1,1,1,3,3,3), p=g.attributes.position, n=g.attributes.normal, v=new T.Vector3(), core=new T.Vector3()
  const place=(t,half)=>{                       // even steps become: corner, straight, straight, corner
    const k=Math.round((t+.5)*3)
    return [-half,r-half,half-r,half][k]
  }
  for (let i=0;i<p.count;i++) {
    v.set(place(p.getX(i),w/2),place(p.getY(i),h/2),place(p.getZ(i),d/2))
    core.set(T.MathUtils.clamp(v.x,r-w/2,w/2-r),T.MathUtils.clamp(v.y,r-h/2,h/2-r),T.MathUtils.clamp(v.z,r-d/2,d/2-r))
    v.sub(core).normalize()
    n.setXYZ(i,v.x,v.y,v.z)
    v.multiplyScalar(r).add(core)
    const s=1+(top-1)*(v.y/h+.5)
    p.setXYZ(i,v.x*s,v.y,v.z*s)
  }
  return g
}

/** A smooth body through rings [y, half width, half depth, middle x, middle z], from the top down. `folds` creases the cloth. */
export function loft(rings, folds=0, around=12, between=2) {
  if (coarse) { around=Math.max(5,Math.round(around*.45)); between=1; folds=0 }
  const p=[], index=[], at=(a,b,c,d,t)=>.5*(2*b+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(3*b-a-3*c+d)*t*t*t)
  const get=(i,k)=>rings[Math.max(0,Math.min(rings.length-1,i))][k]??0, rows=(rings.length-1)*between
  for (let row=0;row<=rows;row++) {
    const i=Math.min(rings.length-2,Math.floor(row/between)), t=row/between-i, [y,w,d,x,z]=[0,1,2,3,4].map(k=>at(get(i-1,k),get(i,k),get(i+1,k),get(i+2,k),t))
    for (let s=0;s<around;s++) {
      const a=s/around*Math.PI*2, crease=1+folds*(Math.sin(y*95+Math.sin(a*2+y*20)*2.2)*.6+Math.sin(y*47+a*3)*.4)
      p.push(x+Math.sin(a)*w*crease,y,z+Math.cos(a)*d*crease)
    }
  }
  for (let row=0;row<rows;row++) for (let s=0;s<around;s++) {
    const a=row*around+s, b=row*around+(s+1)%around
    index.push(a,a+around,b,b,a+around,b+around)
  }
  for (const [row,flip] of [[0,false],[rows,true]]) {      // closed ends
    const c=p.length/3
    p.push(get(row ? rings.length-1 : 0,3),get(row ? rings.length-1 : 0,0),get(row ? rings.length-1 : 0,4))
    for (let s=0;s<around;s++) { const a=row*around+s, b=row*around+(s+1)%around; index.push(c,flip ? b : a,flip ? a : b) }
  }
  const g=new T.BufferGeometry()
  g.setAttribute('position',new T.Float32BufferAttribute(p,3))
  g.setIndex(index)
  g.computeVertexNormals()
  return g
}

/** One light for flashes and tracers that every material reads: where it is, how far it reaches, and its colour. Black is off. */
export const glare={at:{value:new T.Vector4(0,-99,0,1)},tint:{value:new T.Color(0,0,0)}}
export const GLARE='uniform vec4 glareAt;uniform vec3 glareTint;\nvec3 lit(vec3 p){float k=max(0.,1.-distance(p,glareAt.xyz)/glareAt.w);return glareTint*k*k;}'
export function lamp(uniforms) { uniforms.glareAt=glare.at; uniforms.glareTint=glare.tint }

/** The one material for models: vertex colours, roughness, metal, glow and cloth, with a Fresnel edge in the given colour. */
export function paint(rim=0, strength=0) {
  const material=new T.MeshStandardMaterial({vertexColors:true}), colour={value:new T.Color(rim).multiplyScalar(strength)}
  material.onBeforeCompile=s=>{
    s.uniforms.rim=colour
    lamp(s.uniforms)
    lightwork(s.uniforms)
    s.vertexShader=s.vertexShader.replace('#include <common>','#include <common>\nattribute vec4 finish;varying vec4 look;varying vec3 spot;varying float sky;')
      .replace('#include <begin_vertex>','#include <begin_vertex>\nlook=finish;spot=position;{vec3 o=normal;\n#ifdef USE_INSTANCING\no=mat3(instanceMatrix)*o;\n#endif\nsky=normalize(mat3(modelMatrix)*o).y;}')
    s.fragmentShader=s.fragmentShader.replace('#include <common>',`#include <common>
      ${GLARE}
      ${BEAMS}
      uniform vec3 rim;varying vec4 look;varying vec3 spot;varying float sky;float grime,relief,rubbed;vec3 diffuse0;
      float speck(vec3 p){return fract(sin(dot(p,vec3(12.99,78.23,37.72)))*43758.55);}
      float dirt(vec3 p){vec3 i=floor(p),f=fract(p);f*=f*(3.-2.*f);vec2 e=vec2(0.,1.);
        return mix(mix(mix(speck(i),speck(i+e.yxx),f.x),mix(speck(i+e.xyx),speck(i+e.yyx),f.x),f.y),mix(mix(speck(i+e.xxy),speck(i+e.yxy),f.x),mix(speck(i+e.xyy),speck(i+e.yyy),f.x),f.y),f.z);}`)
      .replace('#include <color_fragment>',`#include <color_fragment>
      vec3 across=fwidth(spot);float pixel=max(1e-5,max(across.x,max(across.y,across.z))),close=1.-smoothstep(.004,.014,pixel);
      grime=0.;relief=.5;rubbed=0.;
      if(look.x>.86){float e=sin(spot.x*3.1+sin(spot.y*2.3)*1.7)*sin(spot.z*2.7+spot.y*1.9);diffuseColor.rgb*=.9+.1*e-.12*smoothstep(.55,.9,abs(sin(spot.x*7.+e*2.)))*smoothstep(.2,-1.5,spot.y);}
      if(look.z<-.5){                          // cloth: camouflage in soft patches, a weave close up, creases
        if(look.z>-1.5){float a=dirt(spot*vec3(11.,8.,11.)+.2),b=dirt(spot.yzx*vec3(17.,21.,17.)+3.6);
          vec3 k=mix(vec3(.135,.125,.083),vec3(.075,.085,.052),smoothstep(.5,.58,a));k=mix(k,vec3(.082,.06,.04),smoothstep(.6,.66,b));
          diffuseColor.rgb=mix(k,vec3(.21,.185,.13),smoothstep(.36,.3,b)*.8);}
        diffuseColor.rgb*=1.+.22*close*sin(spot.y*800.)*sin((spot.x+spot.z)*800.);
        relief=dirt(spot*vec3(15.,27.,15.));diffuseColor.rgb*=.84+.32*relief;}
      if(look.z<.5){                           // dust in patches, and sand that settled on top
        grime=smoothstep(.4,.9,dirt(spot*vec3(4.3,2.,4.3))*.6+dirt(spot*15.)*.4)*.6+.4*(1.-look.w);
        diffuseColor.rgb=mix(diffuseColor.rgb,diffuseColor.rgb*vec3(.5,.45,.39)+vec3(.016,.013,.009),grime*.65);
        float sand=smoothstep(.75,.97,sky)*smoothstep(.42,.66,dirt(spot*vec3(2.1,1.,2.1)+5.)*.7+dirt(spot*8.)*.3)*look.w;
        if(look.z>-.5){diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.42,.335,.225)*(.85+.3*dirt(spot*31.)),sand*.6);grime=max(grime,sand);}
        if(look.z>-.5&&close>0.){              // paint rubbed off along bevelled edges, small pits
          float bend=length(fwidth(normalize(vNormal)))/length(fwidth(vViewPosition)),fleck=dirt(spot*38.);
          rubbed=smoothstep(22.,60.,bend)*smoothstep(.3,.62,fleck)*close*(1.-grime);
          diffuseColor.rgb=mix(diffuseColor.rgb,diffuseColor.rgb*1.5+vec3(.085,.083,.08),rubbed*.75);
          relief=mix(.5,fleck,close*.35);diffuseColor.rgb*=.93+.14*fleck;}
        diffuseColor.rgb*=.45+.55*look.w;}
      diffuse0=diffuseColor.rgb;`)
      .replace('#include <roughnessmap_fragment>','float roughnessFactor=mix(mix(look.x,.95,grime*.6),.38,rubbed*.7);')
      .replace('#include <metalnessmap_fragment>','float metalnessFactor=max(max(0.,look.y)*(1.-.5*grime),rubbed*.6);')
      .replace('#include <normal_fragment_maps>',`{vec3 px=dFdx(-vViewPosition),py=dFdy(-vViewPosition),r1=cross(py,normal),r2=cross(normal,px);float k=dot(px,r1);
        vec3 lean=sign(k)*(dFdx(relief)*r1+dFdy(relief)*r2)*.014;normal=normalize(abs(k)*normal-lean);}`)
      .replace('#include <aomap_fragment>','reflectedLight.indirectDiffuse*=look.w;reflectedLight.indirectSpecular*=look.w*look.w;')
      .replace('#include <emissivemap_fragment>','totalEmissiveRadiance+=rim*look.w*max(0.,sky*.5+.5)*pow(1.-saturate(dot(normal,normalize(vViewPosition))),4.)+vColor*max(0.,look.z)+through();')
      .replace('void main() {',`vec3 through(){       // flashes, and sunlight that passes through leaves (metalness below zero) and a little through cloth
        vec3 at=(vec4(-vViewPosition,0.)*viewMatrix).xyz+cameraPosition,c=diffuse0*lit(at);
        float thin=look.y<-.5?1.:look.z<-.5?.22:0.;if(thin<=0.)return c;
        vec3 eye=normalize(at-cameraPosition),n=normalize((vec4(normalize(vNormal),0.)*viewMatrix).xyz);float back=max(0.,dot(eye,sunWay)),behind=max(0.,.25-dot(n,sunWay))*.8;
        return c+diffuse0*vec3(1.25,1.15,.55)*sunTint*thin*look.w*(behind*.7+pow(back,3.)*1.6)*sunny(at+sunWay*.35);}
      void main() {`)
  }
  return material
}

// Ground textures, computed once from noise when a game opens: nothing to download and nothing to license.
// Four layers: dry grass, dirt with pebbles, broken rock, wind-blown sand. Each point holds the slope of the surface
// (red and green), its height (blue) and how open it lies (alpha), so one read gives relief, shade and roughness.
const SIZE=512
let packed=null
function pack() {
  if (packed) return packed
  const at=(x,y,s)=>{let h=Math.imul(x,374761393)+Math.imul(y,668265263)+Math.imul(s,69069)|0;h=Math.imul(h^h>>>13,1274126177);return ((h^h>>>16)>>>0)/4294967296}
  const all=SIZE*SIZE, wrap=n=>n&SIZE-1
  const lattice=(px,py,s,out=new Float32Array(all),k=1)=>{         // smooth noise that repeats every texture, added to a table
    const grid=new Float32Array(px*py), us=new Float32Array(SIZE), is=new Uint16Array(SIZE)
    for (let j=0;j<py;j++) for (let i=0;i<px;i++) grid[i+j*px]=at(i,j,s)*k
    for (let x=0;x<SIZE;x++) { const u=x*px/SIZE, a=u-(is[x]=Math.floor(u)); us[x]=a*a*(3-2*a) }
    for (let y=0;y<SIZE;y++) {
      const v=y*py/SIZE, j=Math.floor(v), b=v-j, f=b*b*(3-2*b), p=j*px, q=(j+1)%py*px
      for (let x=0;x<SIZE;x++) {
        const i=is[x], n=(i+1)%px, e=us[x]
        out[x+y*SIZE]+=(grid[p+i]*(1-e)+grid[p+n]*e)*(1-f)+(grid[q+i]*(1-e)+grid[q+n]*e)*f
      }
    }
    return out
  }
  const cloud=(p,s,octaves)=>{                 // several sizes of noise on top of each other
    const out=new Float32Array(all)
    let k=.5, sum=0
    for (let o=0;o<octaves;o++,k/=2) { lattice(p<<o,p<<o,s+o,out,k); sum+=k }
    for (let i=0;i<all;i++) out[i]/=sum
    return out
  }
  const step=(a,b,v)=>{v=Math.max(0,Math.min(1,(v-a)/(b-a)));return v*v*(3-2*v)}
  const big=cloud(4,1,6), other=cloud(5,11,5), grain=cloud(64,21,3), blades=lattice(128,20,31), cross=lattice(22,120,32), slant=lattice(90,60,33)
  const stones=new Float32Array(all)
  for (let c=0;c<900;c++) {                    // pebbles of many sizes, some half buried
    const x=at(c,1,41)*SIZE, y=at(c,2,41)*SIZE, r=2+at(c,3,41)**4*17, up=.35+at(c,4,41)*.65, flat=.6+at(c,5,41)*.4
    for (let b=Math.floor(y-r);b<=y+r;b++) for (let a=Math.floor(x-r);a<=x+r;a++) {
      const d=((a-x)**2+((b-y)/flat)**2)/(r*r), i=wrap(a)+wrap(b)*SIZE
      if (d<1) stones[i]=Math.max(stones[i],Math.sqrt(1-d)*up*Math.min(1,r/7))
    }
  }
  const layers=[0,1,2,3].map(()=>new Float32Array(all))
  for (let y=0;y<SIZE;y++) for (let x=0;x<SIZE;x++) {
    const i=x+y*SIZE, w=wrap(x+Math.round((big[i]-.5)*60))+wrap(y+Math.round((other[i]-.5)*60))*SIZE       // a bent look-up, so nothing runs straight
    layers[0][i]=.42*Math.max(blades[w],cross[w],slant[w])+.33*other[i]+.25*grain[i]
    layers[1][i]=.38*big[i]+.2*grain[i]+.5*stones[i]
    const plate=other[w]*7, ledge=(Math.floor(plate)+step(.55,.95,plate-Math.floor(plate)))/7                  // broken into slabs
    layers[2][i]=.62*ledge+.3*big[i]+.16*grain[i]-.1*(1-step(0,.012,Math.abs(big[w]-.52)))
    layers[3][i]=.5+.2*Math.sin((y*9/SIZE+(big[i]-.5)*2.6)*2*Math.PI)*step(.25,.7,other[i]+.1)+.16*(grain[i]-.5)+.25*(big[i]-.5)
  }
  packed=new Uint8Array(all*16)
  layers.forEach((h,layer)=>{
    const slope=[5,6,7,5][layer], far=[.5,.6,.7,.35][layer]
    for (let y=0;y<SIZE;y++) for (let x=0;x<SIZE;x++) {
      const i=x+y*SIZE, o=(i+layer*all)*4, get=(a,b)=>h[wrap(x+a)+wrap(y+b)*SIZE]
      const hollow=(get(5,0)+get(-5,0)+get(0,5)+get(0,-5))/4-h[i]
      packed[o]=Math.max(0,Math.min(255,(.5-(get(1,0)-get(-1,0))*slope*.5)*255))
      packed[o+1]=Math.max(0,Math.min(255,(.5-(get(0,1)-get(0,-1))*slope*.5)*255))
      packed[o+2]=Math.max(0,Math.min(255,h[i]*255))
      packed[o+3]=Math.max(0,Math.min(255,(1-Math.max(0,hollow)*far*9)*255))
    }
  })
  return packed
}
export function detail() {
  const t=new T.DataArrayTexture(pack(),SIZE,SIZE,4)
  t.wrapS=t.wrapT=T.RepeatWrapping
  t.minFilter=T.LinearMipmapLinearFilter
  t.magFilter=T.LinearFilter
  t.generateMipmaps=true
  t.anisotropy=4
  t.needsUpdate=true
  return t
}
