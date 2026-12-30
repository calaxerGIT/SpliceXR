import * as T from './three.module.min.js'

// Surface nets. Each sign-changing grid edge owns a quad joining the four surrounding cells. Neighbouring
// chunks compute the same vertices and normals from the shared samples, so no seams show.
// Every vertex also carries its depth below the first surface of its own layer and its place on paths, so a skin can paint them.
export function terrain(scene, grid, material) {
  const {chunk:n,cx,cy,cz,data,nx,ny,nz,origin,voxel}=grid
  const meshes=new Map()
  const sample=(x,y,z)=>x<0||y<0||z<0||x>=nx||y>=ny||z>=nz ? 0 : data[x+nx*(y+ny*z)]
  const corners=Array.from({length:8},(_,i)=>[i&1,(i>>1)&1,i>>2])
  const edges=[]
  for (let i=0;i<8;i++) for (const bit of [1,2,4]) if (!(i&bit)) edges.push([i,i|bit])

  // For every solid sample, the height where its own layer of untouched ground begins: terraces and tunnel floors each have a top.
  const tops=new Float32Array(nx*ny*nz)
  for (let z=0;z<nz;z++) for (let x=0;x<nx;x++) for (let y=ny-1,high=0;y>=0;y--) {
    const i=x+nx*(y+ny*z)
    if (data[i]<=127) continue
    if (sample(x,y+1,z)<=127) high=origin.y+voxel*(y+(data[i]-127.5)/Math.max(1,data[i]-sample(x,y+1,z)))
    tops[i]=high
  }
  // Cliffs lean, so a column in one starts below the terrace it belongs to: rock layers follow the highest top nearby.
  let strata=tops
  for (const step of [1,nx*ny]) {
    const wide=strata.slice()
    for (let i=0;i<wide.length;i++) {
      if (!strata[i]) continue
      let high=strata[i]
      for (const way of [-step,step]) for (let k=1,at=i+way;k<6 && strata[at];k++,at+=way) if (strata[at]>high) high=strata[at]
      wide[i]=high
    }
    strata=wide
  }
  const found=[]
  function depth(px,py,pz,tops) {               // blended between columns of the same layer, so the bands run smoothly
    const x=Math.floor(px), y=Math.floor(py), z=Math.floor(pz), own=origin.y+voxel*py
    found.length=0
    for (let k=0;k<4;k++) for (let up=1;up>-2;up--) {
      const a=x+(k&1), c=z+(k>>1)
      if (a<0||c<0||a>=nx||c>=nz||y+up<0||y+up>=ny) continue
      const v=tops[a+nx*(y+up+ny*c)]
      if (v) found.push(v,(1.02-Math.abs(px-a))*(1.02-Math.abs(pz-c)))
    }
    let near=0, sum=0, weight=0
    for (let i=0;i<found.length;i+=2) if (!near || Math.abs(found[i]-own)<Math.abs(near-own)) near=found[i]
    for (let i=0;i<found.length;i+=2) if (Math.abs(found[i]-near)<1) { sum+=found[i]*found[i+1]; weight+=found[i+1] }
    return weight ? Math.max(0,sum/weight-own) : 0
  }
  // How far a point is from the nearest path, and how far to the side of a tunnel's middle, for the skin to pave.
  const lines=(grid.plan?.paths||[]).flatMap(p=>p.slice(1).map((b,i)=>[p[i],b])), road=grid.plan?.road
  function pave(out,x,y,z,flat) {
    let near=9
    if (flat) for (const [a,b] of lines) {
      const ex=b[0]-a[0], ez=b[2]-a[2], t=Math.max(0,Math.min(1,((x-a[0])*ex+(z-a[2])*ez)/(ex*ex+ez*ez||1)))
      if (Math.abs(a[1]+(b[1]-a[1])*t-y)<1.6) near=Math.min(near,Math.hypot(x-a[0]-ex*t,z-a[2]-ez*t))
    }
    out.push(near,road && y<road.y+4.4 && Math.abs(z)<road.z+4 ? Math.max(-9,Math.min(9,Math.abs(x)-road.u)) : 9)
  }
  // Ambient occlusion: how much of the space in front of a surface is ground, looked up in the grid 0.6 to 4.5 m out.
  const around=[0,1,2,3,4,5].map(i=>[Math.cos(i*Math.PI/3),Math.sin(i*Math.PI/3)]), far=[[1.2,.3],[3.2,.4],[8,.3]]
  function light(px,py,pz,a,b,c) {
    const flat=Math.abs(b)<.9, l=flat ? Math.hypot(a,c) : Math.hypot(b,c)      // two directions along the surface
    const ux=flat ? c/l : 0, uy=flat ? 0 : c/l, uz=flat ? -a/l : -b/l
    const vx=b*uz-c*uy, vy=c*ux-a*uz, vz=a*uy-b*ux
    let filled=0
    for (const [d,w] of far) {
      filled+=w*.16*full(px+a*d,py+b*d,pz+c*d)
      for (const [s,t] of around) {
        const x=a*.62+(ux*s+vx*t)*.78, y=b*.62+(uy*s+vy*t)*.78, z=c*.62+(uz*s+vz*t)*.78
        filled+=w*.14*full(px+x*d,py+y*d,pz+z*d)
      }
    }
    return 1-Math.min(1,filled*1.5)
  }
  const full=(x,y,z)=>sample(Math.round(x),Math.round(y),Math.round(z))/255
  function relight(id) {                       // new light on an unchanged shape
    const mesh=meshes.get(id)
    if (!mesh) return
    const {position,normal,ao,burn}=mesh.geometry.attributes, p=position.array, n=normal.array
    for (let i=0;i<ao.count;i++) {
      burn.array[i]=scorch(p[i*3],p[i*3+1],p[i*3+2])
      ao.array[i]=light((p[i*3]-origin.x)/voxel,(p[i*3+1]-origin.y)/voxel,(p[i*3+2]-origin.z)/voxel,n[i*3],n[i*3+1],n[i*3+2])
    }
    ao.needsUpdate=burn.needsUpdate=true
  }
  const burnt=[]                               // craters, for scorched edges
  function burn({x,y,z,radius}) { burnt.push([x,y,z,radius]) }
  function scorch(x,y,z) {
    let most=0
    for (const [a,b,c,r] of burnt) {
      const d=Math.hypot(x-a,y-b,z-c)-r
      if (d<1.4) most=Math.max(most,d<.35 ? .55+.45*Math.max(0,1+d/r) : 1-(d-.35)/1.05)
    }
    return Math.min(1,most)
  }
  const waiting=new Set()
  function queue(ids) {                      // the chunks beside changed ones: same shape, but their light changed
    for (const id of ids) {
      const x=id%cx, y=Math.floor(id/cx)%cy, z=Math.floor(id/(cx*cy))
      for (let c=Math.max(0,z-1);c<=Math.min(cz-1,z+1);c++) for (let b=Math.max(0,y-1);b<=Math.min(cy-1,y+1);b++) for (let a=Math.max(0,x-1);a<=Math.min(cx-1,x+1);a++) {
        const near=a+cx*(b+cy*c)
        if (!ids.has(near) && meshes.has(near)) waiting.add(near)
      }
    }
    for (const id of ids) waiting.delete(id)
  }
  function tick(ms) {                          // spread over frames, so an explosion does not stall one
    const end=performance.now()+ms
    for (const id of waiting) {
      waiting.delete(id)
      relight(id)
      if (performance.now()>=end) break
    }
  }
  function field(x,y,z) {
    const i=Math.floor(x), j=Math.floor(y), k=Math.floor(z), u=x-i, v=y-j, w=z-k
    if (i>=0&&j>=0&&k>=0&&i<nx-1&&j<ny-1&&k<nz-1) {          // nearly always: all eight samples are in the grid
      const p=i+nx*(j+ny*k), q=p+nx, r=p+nx*ny, s=r+nx, o=1-u
      return ((data[p]*o+data[p+1]*u)*(1-v)+(data[q]*o+data[q+1]*u)*v)*(1-w)+((data[r]*o+data[r+1]*u)*(1-v)+(data[s]*o+data[s+1]*u)*v)*w
    }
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
    const vertices=[], normals=[], depths=[], lights=[], burns=[], ways=[], indices=[], cache=new Map(), v=[0,0,0,0,0,0,0,0]
    function vertex(x,y,z) {
      const key=x+1+(nx+2)*(y+1+(ny+2)*(z+1))
      if (cache.has(key)) return cache.get(key)
      for (let i=0;i<8;i++) v[i]=sample(x+(i&1),y+(i>>1&1),z+(i>>2))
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
      depths.push(depth(px,py,pz,tops))
      ways.push(depth(px,py,pz,strata))
      pave(ways,origin.x+voxel*px,origin.y+voxel*py,origin.z+voxel*pz,gy/l>.3)
      burns.push(scorch(origin.x+voxel*px,origin.y+voxel*py,origin.z+voxel*pz))
      lights.push(light(px,py,pz,gx/l,gy/l,gz/l))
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
    geometry.setAttribute('ao',new T.Float32BufferAttribute(lights,1))
    geometry.setAttribute('burn',new T.Float32BufferAttribute(burns,1))
    geometry.setAttribute('way',new T.Float32BufferAttribute(ways,3))
    geometry.setIndex(indices)
    const mesh=new T.Mesh(geometry,material)
    mesh.matrixAutoUpdate=false
    geometry.computeBoundingSphere()
    mesh.userData.middle=geometry.boundingSphere.center
    mesh.castShadow=mesh.receiveShadow=true
    scene.add(mesh)
    meshes.set(id,mesh)
  }
  for (let i=0;i<cx*cy*cz;i++) rebuild(i)
  function wear(next) {                         // another quality level: same shapes, another material
    material=next
    for (const mesh of meshes.values()) mesh.material=next
  }
  function dispose() {
    for (const mesh of meshes.values()) {
      scene.remove(mesh)
      mesh.geometry.dispose()
    }
    meshes.clear()
    waiting.clear()
  }
  const solid=(x,y,z)=>field((x-origin.x)/voxel,(y-origin.y)/voxel,(z-origin.z)/voxel)>127
  return {solid,rebuild,relight:queue,tick,burn,wear,meshes,waiting,dispose}
}
