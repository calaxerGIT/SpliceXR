import * as T from './three.module.min.js'

// Surface nets. Each sign-changing grid edge owns a quad joining the four surrounding cells. Neighbouring
// chunks compute the same vertices and normals from the shared samples, so no seams show.
// Every vertex also carries its depth below the island's first surface, so a skin can paint layers.
export function terrain(scene, grid, material) {
  const {chunk:n,cx,cy,cz,data,nx,ny,nz,origin,voxel}=grid
  const meshes=new Map()
  const sample=(x,y,z)=>x<0||y<0||z<0||x>=nx||y>=ny||z>=nz ? 0 : data[x+nx*(y+ny*z)]
  const corners=Array.from({length:8},(_,i)=>[i&1,(i>>1)&1,i>>2])
  const edges=[]
  for (let i=0;i<8;i++) for (const bit of [1,2,4]) if (!(i&bit)) edges.push([i,i|bit])

  // Height of the untouched ground in every column, in metres. Empty columns next to it borrow its height.
  let tops=new Float32Array(nx*nz).fill(NaN)
  for (let z=0;z<nz;z++) for (let x=0;x<nx;x++) for (let y=ny-2;y>=0;y--) {
    const a=sample(x,y,z), b=sample(x,y+1,z)
    if (a<=127) continue
    tops[x+nx*z]=origin.y+voxel*(y+(a-127.5)/Math.max(1,a-b))
    break
  }
  for (let pass=0;pass<4;pass++) {
    const wider=tops.slice()
    for (let z=1;z<nz-1;z++) for (let x=1;x<nx-1;x++) {
      const i=x+nx*z
      if (!Number.isNaN(tops[i])) continue
      const near=[i-1,i+1,i-nx,i+nx].map(j=>tops[j]).filter(v=>!Number.isNaN(v))
      if (near.length) wider[i]=near.reduce((a,b)=>a+b)/near.length
    }
    tops=wider
  }
  const top=(x,z)=>{
    const v=tops[Math.max(0,Math.min(nx-1,Math.round(x)))+nx*Math.max(0,Math.min(nz-1,Math.round(z)))]
    return Number.isNaN(v) ? 18 : v
  }
  function field(x,y,z) {
    const i=Math.floor(x), j=Math.floor(y), k=Math.floor(z), u=x-i, v=y-j, w=z-k
    const row=(b,c)=>sample(i,b,c)*(1-u)+sample(i+1,b,c)*u
    return (row(j,k)*(1-v)+row(j+1,k)*v)*(1-w)+(row(j,k+1)*(1-v)+row(j+1,k+1)*v)*w
  }

  function rebuild(id) {
    const old=meshes.get(id)
    if (old) {
      scene.remove(old)
      old.geometry.dispose()
      meshes.delete(id)
    }
    const x0=id%cx*n, y0=Math.floor(id/cx)%cy*n, z0=Math.floor(id/(cx*cy))*n
    const vertices=[], normals=[], depths=[], indices=[], cache=new Map()
    function vertex(x,y,z) {
      const key=x+1+(nx+2)*(y+1+(ny+2)*(z+1))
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
      const px=x+u/count, py=y+h/count, pz=z+w/count, e=.5
      const gx=field(px-e,py,pz)-field(px+e,py,pz), gy=field(px,py-e,pz)-field(px,py+e,pz), gz=field(px,py,pz-e)-field(px,py,pz+e)
      const l=Math.hypot(gx,gy,gz)||1
      const index=vertices.length/3
      vertices.push(origin.x+voxel*px,origin.y+voxel*py,origin.z+voxel*pz)
      normals.push(gx/l,gy/l,gz/l)
      depths.push(top(px,pz)-(origin.y+voxel*py))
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
    geometry.setAttribute('normal',new T.Float32BufferAttribute(normals,3))
    geometry.setAttribute('depth',new T.Float32BufferAttribute(depths,1))
    geometry.setIndex(indices)
    const mesh=new T.Mesh(geometry,material)
    mesh.matrixAutoUpdate=false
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
  }
  return {rebuild,meshes,dispose}
}
