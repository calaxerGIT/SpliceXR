import * as T from './three.module.min.js'

// Joins simple shapes into one mesh with colours in its vertices, so a whole model costs one draw call.
// A list of colours gives every triangle one of them, for camouflage.
// parts: [geometry, colour, [x,y,z], [turn x,y,z]?, [scale x,y,z]?]
// finishes: colour -> [roughness, metalness, glow]. Colours without an entry are plain cloth and plastic.
export function meld(parts, material, finishes={}) {
  const position=[], normal=[], colour=[], finish=[], c=new T.Color(), m=new T.Matrix4(), q=new T.Quaternion()
  for (const part of parts) {
    const [shape,paint,at,turn=[0,0,0],size=[1,1,1]]=part
    const g=shape.index ? shape.toNonIndexed() : shape.clone(), list=[paint].flat(), look=finishes[list[0]]||[.6,0,0]
    m.compose(new T.Vector3(...at),q.setFromEuler(new T.Euler(...turn)),new T.Vector3(...size))
    g.applyMatrix4(m)
    for (const v of g.attributes.position.array) position.push(v)
    for (const v of g.attributes.normal.array) normal.push(v)
    for (let i=0;i<g.attributes.position.count;i++) {
      if (i%3===0) { const v=Math.sin(parts.indexOf(part)*7.3+Math.floor(i/6)*12.9898)*43758.5453; c.set(list[Math.floor((v-Math.floor(v))*list.length)]) }
      colour.push(c.r,c.g,c.b); finish.push(...look) }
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

/** The one material for models: vertex colours, roughness, metal and glow, with a Fresnel edge in the given colour. */
export function paint(rim=0, strength=0) {
  const material=new T.MeshStandardMaterial({vertexColors:true}), colour={value:new T.Color(rim).multiplyScalar(strength)}
  material.onBeforeCompile=s=>{
    s.uniforms.rim=colour
    s.vertexShader=s.vertexShader.replace('#include <common>','#include <common>\nattribute vec3 finish;varying vec3 look;')
      .replace('#include <begin_vertex>','#include <begin_vertex>\nlook=finish;')
    s.fragmentShader=s.fragmentShader.replace('#include <common>','#include <common>\nuniform vec3 rim;varying vec3 look;')
      .replace('#include <roughnessmap_fragment>','float roughnessFactor=look.x;')
      .replace('#include <metalnessmap_fragment>','float metalnessFactor=look.y;')
      .replace('#include <emissivemap_fragment>','totalEmissiveRadiance+=rim*pow(1.-saturate(dot(normal,normalize(vViewPosition))),3.)+vColor*look.z;')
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
