// The instruments round the picture: the bar at the top, the firing solution, the buttons for fire control, the reticles and the range ticks.
// They only show what they are given. Nothing here knows the rules, and nothing is written to the page unless it changed.
const DEG=Math.PI/180
const put=(el,text)=>{ if (el.textContent!==text) el.textContent=text }
const flag=(el,name,on)=>{ if (el.classList.contains(name)!==on) el.classList.toggle(name,on) }
const hide=(el,on)=>{ if (el.hidden!==on) el.hidden=on }
const three=n=>String(Math.round(n)%360).padStart(3,'0')

/** on: {press(axis, way), release(axis, way), nudge(axis, way), fire(), close()} */
export function display(root,words,on) {
  const make=(name,parent=root,tag='div')=>{ const e=document.createElement(tag); e.className=name; parent.append(e); return e }
  // The bar: who, compass with the clock, wind, strength of both sides.
  const bar=root.querySelector('output')
  const who=make('who',bar), call=make('',who,'b'), state=make('',who,'small')
  const strip=make('strip',bar), dial=make('',strip,'canvas'), heading=make('',strip,'b')
  const clock=make('clock',bar)
  const wind=make('wind',bar), arrow=make('dial',wind), windText=make('',wind,'b'), windFrom=make('',wind,'small')
  const score=make('score',bar)
  bar.setAttribute('aria-live','off')
  for (const [el,title] of [[strip,words.heading],[clock,words.timer],[wind,words.air],[score,words.teams]]) {
    el.setAttribute('role','group')
    el.setAttribute('aria-label',title)
  }
  arrow.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 9h10V4l9 8-9 8v-5H3z" fill="currentColor"/></svg>'
  let wide=0, tall=0, drawn=''
  const watch=new ResizeObserver(([e])=>{ wide=Math.round(e.contentRect.width); tall=Math.round(e.contentRect.height); drawn='' })
  watch.observe(strip)
  function compass(angle,foes,lay) {           // 100 degrees across; foes: [{bearing, css}]; lay: bearing of the gun or null
    const now=angle.toFixed(1)+foes.map(f=>f.bearing.toFixed(0)+f.css).join()+(lay?.toFixed(1) ?? '')
    if (now===drawn || !wide) return
    drawn=now
    const k=Math.min(2,devicePixelRatio), pen=dial.getContext('2d'), scale=wide/100
    if (dial.width!==wide*k || dial.height!==tall*k) { dial.width=wide*k; dial.height=tall*k }
    pen.setTransform(k,0,0,k,0,0)
    pen.clearRect(0,0,wide,tall)
    pen.textAlign='center'
    pen.font='600 10px ui-monospace,Menlo,Consolas,monospace'
    for (let a=Math.ceil((angle-50)/5)*5;a<=angle+50;a+=5) {
      const x=wide/2+(a-angle)*scale, main=a%45===0, mid=a%15===0
      pen.globalAlpha=Math.min(1,(50-Math.abs(a-angle))/12)
      pen.fillStyle=main ? '#eaf4f6' : '#8fa3ab'
      pen.fillRect(x-.5,tall-(main ? 9 : mid ? 7 : 4),1,main ? 9 : mid ? 7 : 4)
      const at=((a%360)+360)%360
      if (main) pen.fillText(['N','NE','E','SE','S','SW','W','NW'][at/45],x,tall-12)
      else if (mid && wide>150 && at%45!==0 && scale>1.7) pen.fillText(three(at),x,tall-12)
    }
    for (const f of [...foes,...(lay===null ? [] : [{bearing:lay,css:'#ffb547',gun:true}])]) {
      const off=((f.bearing-angle+540)%360)-180, x=wide/2+Math.max(-48,Math.min(48,off))*scale
      pen.globalAlpha=Math.abs(off)>48 ? .5 : 1
      pen.fillStyle=f.css
      pen.beginPath()
      if (f.gun) { pen.moveTo(x,tall-8); pen.lineTo(x+5,tall); pen.lineTo(x-5,tall) } else pen.arc(x,tall-3,2.5,0,7)
      pen.fill()
    }
    pen.globalAlpha=1
  }
  // The solution: charge, elevation, bearing, range, time of flight, and what is wrong with it.
  const fcs=make('fcs'), cells={}
  const meter=make('charge',fcs), fill=make('',meter,'u'), level=make('',meter,'b')
  for (const key of ['el','az','rng','tof']) { const c=make('',fcs), name=make('',c,'small'); name.textContent=words.fcs[key]; cells[key]=make('',c,'b') }
  const alert=make('alert',fcs)
  fcs.hidden=true
  // Fire control by buttons: hold to move, tap for one step.
  const pad=make('pad'), load=make('load')
  pad.hidden=load.hidden=true
  function key(parent,face,label,axis,way) {
    const b=make('',parent,'button')
    b.textContent=face
    b.setAttribute('aria-label',label)
    b.dataset.lay=axis+(way>0 ? '+' : '-')
    b.onpointerdown=e=>{ if (b.dataset.on) return; b.dataset.on=true; b.setPointerCapture?.(e.pointerId); on.nudge(axis,way); on.press(axis,way) }
    b.onpointerup=b.onpointercancel=b.onlostpointercapture=()=>{ if (b.dataset.on) { delete b.dataset.on; on.release(axis,way) } }
    b.onclick=e=>{ if (!e.detail) on.nudge(axis,way) }
  }
  key(pad,'▲',words.lay.up,'pitch',1); key(pad,'◀',words.lay.left,'yaw',1); key(pad,'▶',words.lay.right,'yaw',-1); key(pad,'▼',words.lay.down,'pitch',-1)
  key(load,'−',words.lay.less,'power',-1); key(load,'+',words.lay.more,'power',1)
  const shoot=make('shoot',load,'button'), leave=make('leave',load,'button')
  shoot.textContent=words.lay.fire
  shoot.onclick=()=>on.fire()
  leave.textContent=words.lay.close
  leave.onclick=()=>on.close()
  // Reticles round what is inside the blast, metres along the arc, and the range finder at the pointer.
  const locks=[], ticks=[], finder=make('finder')
  finder.hidden=true
  const pooled=(list,n,name)=>list[n] ??= make(name)
  return {
    bar(d) {
      put(call,d.call)
      put(state,d.state)
      if (who.dataset.css!==d.css) { who.dataset.css=d.css; who.style.setProperty('--team',d.css) }
      compass(d.heading,d.foes,d.lay)
      put(heading,three(d.heading)+'°')
      put(clock,d.clock)
      flag(clock,'late',d.late)
      const left=Math.round(d.left*100)+'%'
      if (clock.dataset.left!==left) { clock.dataset.left=left; clock.style.setProperty('--left',left) }
      const turn=`rotate(${Math.round(d.wind.turn/DEG)}deg)`
      if (arrow.style.transform!==turn) arrow.style.transform=turn
      put(windText,d.wind.speed.toFixed(1)+' '+words.speed)
      put(windFrom,words.wind+' '+three(d.wind.bearing)+'°')
      flag(wind,'high',d.wind.high)
      put(score,d.score)
    },
    /** s: {power, held, pitch, bearing, range, seconds, flags: [text], bad} or null */
    solution(s) {
      hide(fcs,!s)
      if (!s) return
      const wide=(s.power*100).toFixed(1)+'%'
      if (fill.style.width!==wide) fill.style.width=wide
      put(level,Math.round(s.power*100)+'%'+(s.held ? ' ■' : ''))
      const d=s.pitch/DEG
      put(cells.el,`${d.toFixed(1)}° ${Math.round(d*6400/360)} mil`)
      put(cells.az,three(s.bearing)+'°')
      put(cells.rng,s.range===null ? '––' : s.range.toFixed(1)+' m')
      put(cells.tof,s.seconds.toFixed(1)+' s')
      put(alert,s.flags.join(' · '))
      flag(fcs,'bad',s.bad)
    },
    laying(on) { hide(pad,!on); hide(load,!on); flag(root,'laying',on) },
    /** list: [{x, y, size, text}] in pixels */
    lock(list) {
      list.forEach((l,n)=>{
        const e=pooled(locks,n,'lock'), size=Math.round(l.size)+'px'
        hide(e,false)
        if (e.style.width!==size) e.style.width=e.style.height=size
        e.style.transform=`translate(${(l.x-l.size/2).toFixed(1)}px,${(l.y-l.size/2).toFixed(1)}px)`
        put(e,l.text)
      })
      for (let n=list.length;n<locks.length;n++) hide(locks[n],true)
    },
    ticks(list) {
      list.forEach((l,n)=>{
        const e=pooled(ticks,n,'tick')
        hide(e,false)
        e.style.transform=`translate(${l.x.toFixed(1)}px,${l.y.toFixed(1)}px)`
        put(e,l.text)
      })
      for (let n=list.length;n<ticks.length;n++) hide(ticks[n],true)
    },
    find(f) {                                  // {x, y, text, masked} or null
      hide(finder,!f)
      if (!f) return
      put(finder,f.text)
      const x=Math.max(4,Math.min(f.x+14,root.clientWidth-finder.offsetWidth-4))
      const y=Math.max(4,Math.min(f.y+16,root.clientHeight-finder.offsetHeight-4))
      finder.style.transform='translate('+Math.round(x)+'px,'+Math.round(y)+'px)'
      flag(finder,'masked',f.masked)
    },
    dispose() { watch.disconnect() }
  }
}

// Reserve the measured instruments first, then place callouts nearest their
// projected anchors. Measuring makes the browser lay the page out, so that happens
// six times a second, and at once when the view changes. In between only the remembered boxes are used.
let known=[], asked=0, shape=''
export function placeLabels(root,labels,width,height) {
  const now=performance.now(), key=width+' '+height+' '+root.className, look=now-asked>160 || shape!==key
  if (look) { known=[]; asked=now; shape=key }
  if (look) for (const el of root.querySelectorAll('header,output,nav,.peek,.eye,.squad,.wrist,.stick,.load,.pad,.drop,.grab,.labopen,.fcs,footer,strong,aside,.system,.lab,.finder,.lock')) {
    const r=el.getBoundingClientRect()
    if (r.width && getComputedStyle(el).visibility!=='hidden') known.push(r)
  }
  const occupied=[...known]
  for (const {el,x,y} of labels) {
    const tag=el.classList.contains('tag'), base=el.classList.contains('base')
    const half=tag ? 51 : base ? 41 : el.dataset.far ? 43 : 32
    const h=tag ? 16 : el.dataset.far ? 48 : 35
    const hurt=el.querySelector('em')?.textContent ? 20 : 0
    const cx=Math.max(half+3,Math.min(width-half-3,x))
    const cy=Math.max(4+hurt,Math.min(height-h-4,y-h))
    let best=null, cost=Infinity
    // Search both sides of crowded units. Limit station labels to nearby space.
    for (let dx=0;dx<=(tag ? 24 : 192) && dx*dx<cost;dx+=16) {
      for (const mid of dx ? [cx-dx,cx+dx] : [cx]) {
        if (mid-half<2 || mid+half>width-2) continue
        for (let dy=0;dy<=160 && dx*dx+dy*dy<cost;dy+=8) {
          for (const top of dy ? [cy-dy,cy+dy] : [cy]) {
            const box={left:mid-half,right:mid+half,top:top-hurt,bottom:top+h}
            if (box.top<2 || box.bottom>height-2 || occupied.some(r=>box.left<r.right+2 && box.right>r.left-2 && box.top<r.bottom+2 && box.bottom>r.top-2)) continue
            best={box,mid,top}
            cost=dx*dx+dy*dy
            break
          }
        }
      }
    }
    // Stay where it was beside its unit while that is free and hardly worse, so that labels do not jump about.
    const old=el.place
    if (best && old && (old.x || old.y)) {
      const mid=cx+old.x, top=cy+old.y, box={left:mid-half,right:mid+half,top:top-hurt,bottom:top+h}
      if (old.x*old.x+old.y*old.y<cost+1200 && box.left>=2 && box.right<=width-2 && box.top>=2 && box.bottom<=height-2 &&
        !occupied.some(r=>box.left<r.right+2 && box.right>r.left-2 && box.top<r.bottom+2 && box.bottom>r.top-2)) best={box,mid,top}
    }
    el.place=best && {x:best.mid-cx,y:best.top-cy}
    el.hidden=!best
    if (!best) continue
    occupied.push(best.box)
    el.style.transform='translate('+Math.round(best.mid)+'px,'+Math.round(best.top)+'px)'
    if (!tag) {
      const dx=x-best.mid, dy=y-best.top-h
      el.style.setProperty('--line',Math.max(0,Math.hypot(dx,dy)-4)+'px')
      el.style.setProperty('--angle',Math.atan2(dy,dx)+'rad')
    }
  }
}
