import * as T from './three.module.min.js'

// Joins simple shapes into one mesh with colours in its vertices, so a whole model costs one draw call.
// parts: [geometry, colour, [x,y,z], [turn x,y,z]?, [scale x,y,z]?]
export function meld(parts, material) {
  const position=[], normal=[], colour=[], c=new T.Color(), m=new T.Matrix4(), q=new T.Quaternion()
  for (const [shape,paint,at,turn=[0,0,0],size=[1,1,1]] of parts) {
    const g=shape.index ? shape.toNonIndexed() : shape.clone()
    m.compose(new T.Vector3(...at),q.setFromEuler(new T.Euler(...turn)),new T.Vector3(...size))
    g.applyMatrix4(m)
    position.push(...g.attributes.position.array)
    normal.push(...g.attributes.normal.array)
    c.set(paint)
    for (let i=0;i<g.attributes.position.count;i++) colour.push(c.r,c.g,c.b)
    g.dispose()
    shape.dispose()
  }
  const out=new T.BufferGeometry()
  out.setAttribute('position',new T.Float32BufferAttribute(position,3))
  out.setAttribute('normal',new T.Float32BufferAttribute(normal,3))
  out.setAttribute('color',new T.Float32BufferAttribute(colour,3))
  return new T.Mesh(out,material)
}
