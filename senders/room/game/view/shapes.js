import * as T from './three.module.min.js'

// Joins simple shapes into one mesh with colours in its vertices, so a whole model costs one draw call.
// parts: [geometry, colour, [x,y,z], [turn x,y,z]?, [scale x,y,z]?]
// finishes: colour -> [roughness, metalness, glow]. A glow of -1 is camouflage cloth, -2 plain woven cloth. Colours without
// an entry are plastic.
export function meld(parts, material, finishes={}) {
  const position=[], normal=[], colour=[], finish=[], index=[], c=new T.Color(), m=new T.Matrix4(), q=new T.Quaternion()
  for (const [shape,paint,at,turn=[0,0,0],size=[1,1,1]] of parts) {
    const g=shape.clone(), first=position.length/3, look=finishes[paint]||[.6,0,0]
    m.compose(new T.Vector3(...at),q.setFromEuler(new T.Euler(...turn)),new T.Vector3(...size))
    g.applyMatrix4(m)
    for (const v of g.attributes.position.array) position.push(v)
    for (const v of g.attributes.normal.array) normal.push(v)
    if (g.index) for (const i of g.index.array) index.push(first+i)      // corners that triangles share are worked out once
    else for (let i=0;i<g.attributes.position.count;i++) index.push(first+i)
    c.set(paint)
    for (let i=0;i<g.attributes.position.count;i++) { colour.push(c.r,c.g,c.b); finish.push(...look) }
    g.dispose()
    shape.dispose()
  }
  const out=new T.BufferGeometry()
  out.setAttribute('position',new T.Float32BufferAttribute(position,3))
  out.setAttribute('normal',new T.Float32BufferAttribute(normal,3))
  out.setAttribute('color',new T.Float32BufferAttribute(colour,3))
  out.setAttribute('finish',new T.Float32BufferAttribute(finish,3))
  out.setIndex(index)
  return new T.Mesh(out,material)
}

// Models seen from far away are built from the same parts with far fewer triangles.
let coarse=false
export function simpler(make) {
  coarse=true
  try { return make() } finally { coarse=false }
}

/** A box with rounded edges that light runs smoothly over. `top` makes it narrower upwards. */
export function soft(w,h,d,r=.02,top=1) {
  if (coarse || r<.009) return new T.BoxGeometry(w,h,d)  // too small to see the bend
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

/** The one material for models: vertex colours, roughness, metal, glow and cloth, with a Fresnel edge in the given colour. */
export function paint(rim=0, strength=0) {
  const material=new T.MeshStandardMaterial({vertexColors:true}), colour={value:new T.Color(rim).multiplyScalar(strength)}
  material.onBeforeCompile=s=>{
    s.uniforms.rim=colour
    s.vertexShader=s.vertexShader.replace('#include <common>','#include <common>\nattribute vec3 finish;varying vec3 look;varying vec3 spot;varying float sky;')
      .replace('#include <begin_vertex>','#include <begin_vertex>\nlook=finish;spot=position;{vec3 o=normal;\n#ifdef USE_INSTANCING\no=mat3(instanceMatrix)*o;\n#endif\nsky=normalize(mat3(modelMatrix)*o).y;}')
    s.fragmentShader=s.fragmentShader.replace('#include <common>',`#include <common>
      uniform vec3 rim;varying vec3 look;varying vec3 spot;varying float sky;float grime,relief;
      float shard(vec3 p){vec3 a=abs(fract(p)-.5),b=abs(fract(p.zxy*1.31+.37)-.5);return dot(a,vec3(1.,.8,.6))-dot(b,vec3(.9,.7,.8));}
      float speck(vec3 p){return fract(sin(dot(p,vec3(12.99,78.23,37.72)))*43758.55);}
      float dirt(vec3 p){vec3 i=floor(p),f=fract(p);f*=f*(3.-2.*f);vec2 e=vec2(0.,1.);
        return mix(mix(mix(speck(i),speck(i+e.yxx),f.x),mix(speck(i+e.xyx),speck(i+e.yyx),f.x),f.y),mix(mix(speck(i+e.xxy),speck(i+e.yxy),f.x),mix(speck(i+e.xyy),speck(i+e.yyy),f.x),f.y),f.z);}`)
      .replace('#include <color_fragment>',`#include <color_fragment>
      if(look.x>.86){float e=sin(spot.x*3.1+sin(spot.y*2.3)*1.7)*sin(spot.z*2.7+spot.y*1.9);diffuseColor.rgb*=.9+.1*e-.12*smoothstep(.55,.9,abs(sin(spot.x*7.+e*2.)))*smoothstep(.2,-1.5,spot.y);}
      if(look.z<-.5){
        if(look.z>-1.5){float a=shard(spot*vec3(5.,4.2,5.)+.2),b=shard(spot.yzx*vec3(6.5,7.,6.)+.6);
          diffuseColor.rgb=a>.16?vec3(.017,.019,.016):b>.2?vec3(.145,.13,.085):b<-.2?vec3(.05,.062,.034):vec3(.085,.09,.055);}
        diffuseColor.rgb*=.86+.14*sin(spot.y*900.)*sin((spot.x+spot.z)*900.);}
      // Dirt in patches, streaks that run down, and small chips. Parts that glow stay clean.
      grime=0.;relief=.5;
      if(look.z<.5){grime=smoothstep(.35,.85,dirt(spot*vec3(3.3,1.4,3.3))*.65+dirt(spot*11.)*.35);
        diffuseColor.rgb=mix(diffuseColor.rgb,diffuseColor.rgb*vec3(.42,.37,.31)+vec3(.009,.009,.009),grime*.8);
        if(look.z>-.5){float sand=smoothstep(.72,.95,sky)*smoothstep(.38,.62,dirt(spot*vec3(2.1,1.,2.1)+5.)*.7+dirt(spot*8.)*.3);diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.42,.335,.225)*(.85+.3*dirt(spot*31.)),sand*.8);grime=max(grime,sand);}
        // Small pits and scratches, close up only.
        relief=look.z>-.5&&look.z<.5&&vViewPosition.z<22.?dirt(spot*13.)*.55+dirt(spot*41.)*.45:.5;diffuseColor.rgb*=.8+.4*relief;}`)
      .replace('#include <roughnessmap_fragment>','float roughnessFactor=mix(look.x,.95,grime*.7);')
      .replace('#include <metalnessmap_fragment>','float metalnessFactor=look.y*(1.-.6*grime);')
      .replace('#include <normal_fragment_maps>',`{vec3 px=dFdx(-vViewPosition),py=dFdy(-vViewPosition),r1=cross(py,normal),r2=cross(normal,px);float k=dot(px,r1);
        vec3 lean=sign(k)*(dFdx(relief)*r1+dFdy(relief)*r2)*.016;normal=normalize(abs(k)*normal-lean);}`)
      .replace('#include <emissivemap_fragment>','totalEmissiveRadiance+=rim*pow(1.-saturate(dot(normal,normalize(vViewPosition))),3.)+vColor*max(0.,look.z);')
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
    const i=x+y*SIZE, w=wrap(x+Math.round((big[i]-.5)*150))+wrap(y+Math.round((other[i]-.5)*150))*SIZE       // a bent look-up, so nothing runs straight
    layers[0][i]=.42*Math.max(blades[w],cross[w],slant[w])+.33*other[i]+.25*grain[i]
    layers[1][i]=.38*big[i]+.2*grain[i]+.5*stones[i]
    const plate=other[w]*7, ledge=(Math.floor(plate)+step(.55,.95,plate-Math.floor(plate)))/7                  // broken into slabs
    layers[2][i]=.62*ledge+.3*big[i]+.16*grain[i]-.3*(1-step(0,.022,Math.abs(big[w]-.52)))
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
