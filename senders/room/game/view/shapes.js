import * as T from './three.module.min.js'

// Joins simple shapes into one mesh with colours in its vertices, so a whole model costs one draw call.
// parts: [geometry, colour, [x,y,z], [turn x,y,z]?, [scale x,y,z]?]
// finishes: colour -> [roughness, metalness, glow]. A glow of -1 is camouflage cloth, -2 plain woven cloth. Colours without
// an entry are plastic.
export function meld(parts, material, finishes={}) {
  const position=[], normal=[], colour=[], finish=[], c=new T.Color(), m=new T.Matrix4(), q=new T.Quaternion()
  for (const [shape,paint,at,turn=[0,0,0],size=[1,1,1]] of parts) {
    const g=shape.index ? shape.toNonIndexed() : shape.clone(), look=finishes[paint]||[.6,0,0]
    m.compose(new T.Vector3(...at),q.setFromEuler(new T.Euler(...turn)),new T.Vector3(...size))
    g.applyMatrix4(m)
    for (const v of g.attributes.position.array) position.push(v)
    for (const v of g.attributes.normal.array) normal.push(v)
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
    s.vertexShader=s.vertexShader.replace('#include <common>','#include <common>\nattribute vec3 finish;varying vec3 look;varying vec3 spot;')
      .replace('#include <begin_vertex>','#include <begin_vertex>\nlook=finish;spot=position;')
    s.fragmentShader=s.fragmentShader.replace('#include <common>',`#include <common>
      uniform vec3 rim;varying vec3 look;varying vec3 spot;
      float shard(vec3 p){vec3 a=abs(fract(p)-.5),b=abs(fract(p.zxy*1.31+.37)-.5);return dot(a,vec3(1.,.8,.6))-dot(b,vec3(.9,.7,.8));}`)
      .replace('#include <color_fragment>',`#include <color_fragment>
      if(look.x>.86){float e=sin(spot.x*3.1+sin(spot.y*2.3)*1.7)*sin(spot.z*2.7+spot.y*1.9);diffuseColor.rgb*=.9+.1*e-.12*smoothstep(.55,.9,abs(sin(spot.x*7.+e*2.)))*smoothstep(.2,-1.5,spot.y);}
      if(look.z<-.5){
        if(look.z>-1.5){float a=shard(spot*vec3(5.,4.2,5.)+.2),b=shard(spot.yzx*vec3(6.5,7.,6.)+.6);
          diffuseColor.rgb=a>.16?vec3(.017,.019,.016):b>.2?vec3(.145,.13,.085):b<-.2?vec3(.05,.062,.034):vec3(.085,.09,.055);}
        diffuseColor.rgb*=.86+.14*sin(spot.y*900.)*sin((spot.x+spot.z)*900.);}`)
      .replace('#include <roughnessmap_fragment>','float roughnessFactor=look.x;')
      .replace('#include <metalnessmap_fragment>','float metalnessFactor=look.y;')
      .replace('#include <emissivemap_fragment>','totalEmissiveRadiance+=rim*pow(1.-saturate(dot(normal,normalize(vViewPosition))),3.)+vColor*max(0.,look.z);')
  }
  return material
}

// Ground textures, computed once from noise when a game opens: nothing to download and nothing to license.
// Three layers each: grass, dirt, rock. `detail` packs ambient occlusion, roughness, metalness and shade (RGBA).
const SIZE=256
let heights=null
function height() {
  if (heights) return heights
  heights=[0,1,2].map(()=>new Float32Array(SIZE*SIZE))
  const at=(x,y,s)=>{let h=Math.imul(x,374761393)+Math.imul(y,668265263)+Math.imul(s,69069)|0;h=Math.imul(h^h>>>13,1274126177);return ((h^h>>>16)>>>0)/4294967296}
  const lattice=(px,py,s)=>{                  // smooth noise that repeats every texture, as a whole table
    const out=new Float32Array(SIZE*SIZE)
    for (let y=0;y<SIZE;y++) for (let x=0;x<SIZE;x++) {
      const u=x*px/SIZE, v=y*py/SIZE, i=Math.floor(u), j=Math.floor(v), a=u-i, b=v-j, e=a*a*(3-2*a), f=b*b*(3-2*b), k=(i+1)%px, l=(j+1)%py
      out[x+y*SIZE]=(at(i,j,s)*(1-e)+at(k,j,s)*e)*(1-f)+(at(i,l,s)*(1-e)+at(k,l,s)*e)*f
    }
    return out
  }
  const blades=lattice(64,14,1), tufts=lattice(10,10,2), cross=lattice(16,56,3), soft=lattice(8,8,4), grit=lattice(60,60,5), stones=lattice(22,22,6),
    cracks=lattice(7,7,7), split=lattice(15,15,8), fine=lattice(40,40,9)
  for (let i=0;i<SIZE*SIZE;i++) {
    heights[0][i]=.45*Math.max(blades[i],cross[i])+.3*tufts[i]+.25*grit[i]
    heights[1][i]=.4*soft[i]+.25*grit[i]+.35*Math.max(0,Math.min(1,(stones[i]-.55)*4))
    heights[2][i]=.55*Math.min(1,Math.abs(cracks[i]-.5)*5)+.25*Math.min(1,Math.abs(split[i]-.5)*5)+.2*fine[i]
  }
  return heights
}
function stack(fill) {
  const data=new Uint8Array(SIZE*SIZE*4*3)
  height().forEach((h,layer)=>{
    for (let y=0;y<SIZE;y++) for (let x=0;x<SIZE;x++) {
      const i=x+y*SIZE, side=h[(x+1)%SIZE+y*SIZE]-h[(x+SIZE-1)%SIZE+y*SIZE], along=h[x+(y+1)%SIZE*SIZE]-h[x+(y+SIZE-1)%SIZE*SIZE]
      fill(h[i],side,along,layer).forEach((v,c)=>{data[(i+layer*SIZE*SIZE)*4+c]=Math.max(0,Math.min(255,v*255))})
    }
  })
  const t=new T.DataArrayTexture(data,SIZE,SIZE,3)
  t.wrapS=t.wrapT=T.RepeatWrapping
  t.minFilter=T.LinearMipmapLinearFilter
  t.magFilter=T.LinearFilter
  t.generateMipmaps=true
  t.anisotropy=4
  t.needsUpdate=true
  return t
}
const rough=[[.9,.1],[.9,.1],[.75,.15]]
export const detail=()=>stack((h,x,y,layer)=>[.55+.45*Math.min(1,h*1.5),rough[layer][0]+rough[layer][1]*(1-h),0,h])
export const bumps=()=>stack((h,x,y,layer)=>{const k=layer===2 ? 3.2 : 2.2;return [.5-x*k,.5-y*k,1,1]})
