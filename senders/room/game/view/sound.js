// Sounds made on the spot, no files. A skin lists the pieces of each: a tone sliding from one pitch to another, or noise through a
// closing filter. {noise, tone, from, to, time, gain, wait, band, echo}: band keeps only a narrow part of the noise, echo is how much goes into
// the long tail that comes back from the hills. Nothing plays, and nothing is created, before a real tap or key in the game.
const KEEP='splice-sky-volume'
/** ears(): {position, yaw} of the camera, for how loud, how dull and from which side a sound at a place arrives. */
export function sound(table, ears) {
  let audio=null, out=null, tail=null, hiss=null, bed=null, on=true, volume=.7, breeze=0
  try { const kept=parseFloat(localStorage.getItem(KEEP)); if (kept>=0 && kept<=1) volume=kept } catch {}
  function build() {
    audio=new (window.AudioContext||window.webkitAudioContext)()
    out=audio.createGain()
    out.gain.value=volume*.5
    const limit=audio.createDynamicsCompressor()      // several explosions at once stay below the ceiling
    limit.threshold.value=-10
    limit.ratio.value=8
    out.connect(limit).connect(audio.destination)
    const rate=audio.sampleRate
    hiss=audio.createBuffer(1,rate*2,rate)
    const d=hiss.getChannelData(0)
    for (let i=0;i<d.length;i++) d[i]=Math.random()*2-1
    // The valley: a made-up echo with a few late returns that fades over two and a half seconds.
    const far=audio.createBuffer(2,Math.floor(rate*2.5),rate)
    for (const c of [0,1]) {
      const e=far.getChannelData(c)
      let dull=0
      for (let i=0;i<e.length;i++) {
        const t=i/rate, back=[.38,.71,1.15].reduce((sum,at,n)=>sum+Math.exp(-Math.abs(t-at-c*.03)*26)*(.7-.18*n),0)
        dull+=((Math.random()*2-1)-dull)*Math.max(.06,.5-t*.25)
        e[i]=dull*(Math.exp(-t*3.2)*.55+back*.6)
      }
    }
    tail=audio.createConvolver()
    tail.buffer=far
    tail.connect(out)
    // Wind: the same noise through two slow bands.
    bed=[[260,.7,.09],[900,1.4,.23]].map(([pitch,narrow,beat])=>{
      const source=audio.createBufferSource(), band=audio.createBiquadFilter(), level=audio.createGain(), sway=audio.createOscillator(), depth=audio.createGain()
      source.buffer=hiss
      source.loop=true
      source.playbackRate.value=.7+beat
      band.type='bandpass'
      band.frequency.value=pitch
      band.Q.value=narrow
      level.gain.value=0
      sway.frequency.value=beat
      depth.gain.value=pitch*.35
      sway.connect(depth).connect(band.frequency)
      source.connect(band).connect(level).connect(out)
      source.start()
      sway.start()
      return level.gain
    })
    blow()
  }
  function blow() {
    if (!bed) return
    bed[0].setTargetAtTime(.05+breeze*.1,audio.currentTime,.8)
    bed[1].setTargetAtTime(breeze*breeze*.028,audio.currentTime,.8)
  }
  function wake() {
    if (!on || document.hidden) return
    try {
      if (!audio) build()
      if (audio.state!=='running') audio.resume().catch(()=>{})
    } catch { audio=null; bed=null }
  }
  function seen() { if (!audio) return; if (document.hidden) audio.suspend().catch(()=>{}); else if (on) audio.resume().catch(()=>{}) }
  document.addEventListener('visibilitychange',seen)
  function play(name,at) {
    if (!on || !volume || audio?.state!=='running') return
    let near=1, dull=0, side=0
    if (at && ears) {
      const {position:p,yaw}=ears(), dx=at.x-p.x, dy=at.y-p.y, dz=at.z-p.z, d=Math.hypot(dx,dy,dz)
      near=1/(1+Math.max(0,d-8)*.035)
      if (d>14) dull=16000*Math.exp(-d/32)+500
      side=Math.max(-.8,Math.min(.8,(dx*Math.cos(yaw)-dz*Math.sin(yaw))/Math.max(12,d)))
    }
    for (const {noise,tone='sine',from,to,time,gain=1,wait=0,band=0,echo=0} of table[name]||[]) {
      const t=audio.currentTime+wait, level=audio.createGain(), made=[level]
      const loud=gain*near
      level.gain.setValueAtTime(loud,t)
      level.gain.exponentialRampToValueAtTime(.0008,t+time)
      let source, pitch, end=level
      if (noise) {
        source=audio.createBufferSource()
        source.buffer=hiss
        source.loop=true
        const f=audio.createBiquadFilter()
        f.type=band ? 'bandpass' : 'lowpass'
        if (band) f.Q.value=band
        pitch=f.frequency
        source.connect(f).connect(level)
        made.push(f)
      } else {
        source=audio.createOscillator()
        source.type=tone
        pitch=source.frequency
        source.connect(level)
      }
      if (dull) { const f=audio.createBiquadFilter(); f.type='lowpass'; f.frequency.value=dull; end.connect(f); end=f; made.push(f) }
      if (side && audio.createStereoPanner) { const p=audio.createStereoPanner(); p.pan.value=side; end.connect(p); end=p; made.push(p) }
      end.connect(out)
      if (echo) { const send=audio.createGain(); send.gain.value=echo*(1.3-near*.5); end.connect(send).connect(tail); made.push(send) }
      pitch.setValueAtTime(from,t)
      pitch.exponentialRampToValueAtTime(to,t+time)
      source.onended=()=>made.forEach(n=>n.disconnect())
      if (noise) source.start(t,Math.random()*1.5)
      else source.start(t)
      source.stop(t+time)
    }
  }
  return {wake,play,
    get on(){return on}, get volume(){return volume},
    set(value){on=value;if(value)wake();else audio?.suspend().catch(()=>{})},
    loud(value) {
      volume=Math.max(0,Math.min(1,value))
      if (out) out.gain.setTargetAtTime(volume*.5,audio.currentTime,.03)
      try { localStorage.setItem(KEEP,volume) } catch {}
    },
    wind(strength) { if (strength!==breeze) { breeze=strength; blow() } },       // 0 to 3
    dispose(){document.removeEventListener('visibilitychange',seen);audio?.close().catch(()=>{});audio=bed=null}}
}
