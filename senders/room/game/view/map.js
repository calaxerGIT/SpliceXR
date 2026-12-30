// The map on the operator's wrist: the islands from above, everyone on them, and where the active operator is going.
// A tap on it is a place to go to. Rules and drawing only read the game here.
import {groundBelow} from '../rules/terrain.js'
import {footing} from '../rules/paths.js'

/** Places to stand under a point of the map, highest first. Looks a little around it when there is only sky. */
export function places(t,x,z) {
  for (const far of [0,1,2]) for (let a=0;a<(far ? 8 : 1);a++) {
    const px=x+Math.cos(a*Math.PI/4)*far, pz=z+Math.sin(a*Math.PI/4)*far, found=[]
    for (let y=31;y>1;y-=.5) {
      const g=groundBelow(t,px,pz,y,y-1)
      if (g===null) continue
      if (footing(t,px,g,pz)!==null) found.push({x:px,y:g,z:pz})
      y=g
    }
    if (found.length) return found
  }
  return []
}

export function wrist(root,{colours,css,label,go}) {
  const el=document.createElement('div'), ground=document.createElement('canvas'), marks=document.createElement('canvas')
  el.className=go ? 'wrist' : 'survey'
  if (go) el.tabIndex=0
  el.setAttribute('role',go ? 'button' : 'img')
  el.setAttribute('aria-label',label)
  el.append(ground,marks)
  root.append(el)
  let t, before=-Infinity
  function draw(terrain) {                     // shades by height, lit from one side
    t=terrain
    const {nx,ny,nz,data}=t, tops=new Int16Array(nx*nz)
    marks.width=nx*2
    marks.height=nz*2
    ground.width=nx
    ground.height=nz
    for (let k=0;k<nz;k++) for (let i=0;i<nx;i++) {
      let j=ny-1
      while (j>=0 && data[i+nx*(j+ny*k)]<128) j--
      tops[i+nx*k]=j
    }
    const pen=ground.getContext('2d'), image=pen.createImageData(nx,nz)
    for (let k=0;k<nz;k++) for (let i=0;i<nx;i++) {
      const at=i+nx*k, h=tops[at]
      if (h<0) continue
      const slope=h-(tops[at-1]??h)+h-(tops[at-nx]??h), light=Math.max(.35,Math.min(1.5,.45+h/ny*.9+Math.max(-4,Math.min(4,slope))*.09))
      image.data.set([colours[0]*light,colours[1]*light,colours[2]*light,255],at*4)
    }
    pen.putImageData(image,0,0)
  }
  function tick(state,now,yaw,aim) {            // aim: {from, to, lands}, the shot that is being pulled
    if (go && now-before<(aim ? 30 : 120)) return
    before=now
    const pen=marks.getContext('2d'), spot=p=>[(p.x-t.origin.x)/t.voxel*2,(p.z-t.origin.z)/t.voxel*2]
    pen.clearRect(0,0,marks.width,marks.height)
    for (const b of state.bases) if (b.alive) {
      const [x,y]=spot(b)
      pen.fillStyle=css[b.team]
      pen.fillRect(x-7,y-8,14,16)
    }
    pen.fillStyle='#fffc'
    for (const s of state.stations) if (!s.carried) { const [x,y]=spot(s); pen.fillRect(x-3,y-3,6,6) }
    const end=state.route?.at(-1) ?? state.target
    if (end) {
      const [x,y]=spot(end)
      pen.strokeStyle='#ffd23c'
      pen.lineWidth=4
      pen.beginPath()
      pen.moveTo(x-7,y-7); pen.lineTo(x+7,y+7); pen.moveTo(x+7,y-7); pen.lineTo(x-7,y+7)
      pen.stroke()
    }
    for (const u of state.units) if (u.alive) {
      const [x,y]=spot(u), mine=u.id===state.active
      pen.fillStyle=css[u.team]
      pen.beginPath()
      pen.arc(x,y,mine ? 8 : 6,0,7)
      pen.fill()
      if (!mine) continue
      pen.strokeStyle='#fff'
      pen.lineWidth=3
      pen.stroke()
      pen.beginPath()                          // where the camera looks
      pen.moveTo(x-Math.sin(yaw)*10,y-Math.cos(yaw)*10)
      pen.lineTo(x-Math.sin(yaw)*24,y-Math.cos(yaw)*24)
      pen.stroke()
    }
    if (aim) {                                 // a dashed line to a ring with a cross where the shot comes down
      const [ax,ay]=spot(aim.from), [x,y]=spot(aim.to), far=Math.hypot(x-ax,y-ay), rim=aim.lands ? 10 : 0
      for (const [colour,wide] of [['#000c',8],['#fff',4]]) {
        pen.strokeStyle=colour
        pen.lineWidth=wide
        pen.setLineDash([9,7])
        pen.beginPath()
        if (far>rim+10) { pen.moveTo(ax+(x-ax)/far*10,ay+(y-ay)/far*10); pen.lineTo(x-(x-ax)/far*rim,y-(y-ay)/far*rim) }
        pen.stroke()
        pen.setLineDash([])
        if (!aim.lands) continue               // over the edge: only the line
        if (wide<5) pen.strokeStyle=aim.colour
        pen.beginPath()
        pen.arc(x,y,rim,0,7)
        for (const [dx,dy] of [[1,0],[-1,0],[0,1],[0,-1]]) { pen.moveTo(x+dx*4,y+dy*4); pen.lineTo(x+dx*16,y+dy*16) }
        pen.stroke()
      }
    }
  }
  if (!go) return {draw,tick}
  function tapped(x,y) {
    const r=marks.getBoundingClientRect()
    go(places(t,t.origin.x+(x-r.left)/r.width*t.nx*t.voxel,t.origin.z+(y-r.top)/r.height*t.nz*t.voxel))
  }
  el.onkeydown=e=>{
    if (e.code!=='Enter' && e.code!=='Space') return
    e.preventDefault()
    const r=marks.getBoundingClientRect()
    tapped(r.left+r.width/2,r.top+r.height/2)
  }
  el.onclick=e=>tapped(e.clientX,e.clientY)
  return {el,draw,tick,tapped}
}
