import * as T from './three.module.min.js'

// Surface nets. Each sign-changing grid edge owns a quad joining the
// four surrounding cells. Cache one interpolated vertex per cell, including
// a one-cell apron so neighbouring meshes meet at identical positions.
export function terrain(scene, grid) {
  const {chunk:n,cx,cy,cz,data,nx,ny,nz,origin,voxel}=grid
  const material=new T.MeshLambertMaterial({vertexColors:true,side:T.DoubleSide})
  const meshes=new Map()
  const sample=(x,y,z)=>x<0||y<0||z<0||x>=nx||y>=ny||z>=nz ? 0 : data[x+nx*(y+ny*z)]
  const corners=Array.from({length:8},(_,i)=>[i&1,(i>>1)&1,i>>2])
  const edges=[]
  for (let i=0;i<8;i++) for (const bit of [1,2,4]) if (!(i&bit)) edges.push([i,i|bit])
  function rebuild(id) {
    const old=meshes.get(id)
    if (old) {
      scene.remove(old)
      old.geometry.dispose()
      meshes.delete(id)
    }
    const x0=id%cx*n, y0=Math.floor(id/cx)%cy*n, z0=Math.floor(id/(cx*cy))*n
    const vertices=[], indices=[], cache=new Map()
    function vertex(x,y,z) {
      const key=x+(nx+2)*(y+(ny+2)*z)
      if (cache.has(key)) return cache.get(key)
      const v=corners.map(([a,b,c])=>sample(x+a,y+b,z+c))
      let u=0,w=0,h=0,count=0
      for (const [a,b] of edges) {
        if ((v[a]>127)===(v[b]>127)) continue
        const f=(127.5-v[a])/(v[b]-v[a])
        u+=corners[a][0]+f*(corners[b][0]-corners[a][0])
        h+=corners[a][1]+f*(corners[b][1]-corners[a][1])
        w+=corners[a][2]+f*(corners[b][2]-corners[a][2])
        count++
      }
      const index=vertices.length/3
      vertices.push(origin.x+voxel*(x+u/count),origin.y+voxel*(y+h/count),origin.z+voxel*(z+w/count))
      cache.set(key,index)
      return index
    }
    function quad(out,a,b,c,d) {
      if (out) indices.push(a,b,c,a,c,d)
      else indices.push(a,d,c,a,c,b)
    }
    for (let z=z0;z<z0+n;z++) for (let y=y0;y<y0+n;y++) for (let x=x0;x<x0+n;x++) {
      const solid=sample(x,y,z)>127
      if (solid!==(sample(x+1,y,z)>127))
        quad(solid,vertex(x,y,z),vertex(x,y-1,z),vertex(x,y-1,z-1),vertex(x,y,z-1))
      if (solid!==(sample(x,y+1,z)>127))
        quad(solid,vertex(x,y,z),vertex(x,y,z-1),vertex(x-1,y,z-1),vertex(x-1,y,z))
      if (solid!==(sample(x,y,z+1)>127))
        quad(solid,vertex(x,y,z),vertex(x-1,y,z),vertex(x-1,y-1,z),vertex(x,y-1,z))
    }
    if (!indices.length) return
    const geometry=new T.BufferGeometry()
    geometry.setAttribute('position',new T.Float32BufferAttribute(vertices,3))
    geometry.setIndex(indices)
    geometry.computeVertexNormals()
    const colors=[], color=new T.Color()
    for (let i=0;i<vertices.length/3;i++) {
      const up=geometry.attributes.normal.getY(i)
      color.set(up>.65 ? 0x6678a4 : up>.25 ? 0x49507f : 0x4a345d)
      const band=vertices[i*3+1]*3+vertices[i*3]*.5
      color.multiplyScalar(.9+.13*Math.cos(band))
      colors.push(color.r,color.g,color.b)
    }
    geometry.setAttribute('color',new T.Float32BufferAttribute(colors,3))
    const mesh=new T.Mesh(geometry,material)
    scene.add(mesh)
    meshes.set(id,mesh)
  }
  for (let i=0;i<cx*cy*cz;i++) rebuild(i)
  function dispose() {
    for (const mesh of meshes.values()) {
      scene.remove(mesh)
      mesh.geometry.dispose()
    }
    meshes.clear()
    material.dispose()
  }
  return {rebuild,meshes,dispose}
}
