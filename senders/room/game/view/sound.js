// Small made-up sounds, no files. A skin lists the pieces of each: a tone sliding from one pitch to another,
// or noise through a closing filter. Nothing plays, and nothing is created, before a real tap in the game.
export function sound(table) {
  let audio=null, out=null, hiss=null, on=true
  function wake() {
    if (!on) return
    try {
      if (!audio) {
        audio=new (window.AudioContext||window.webkitAudioContext)()
        out=audio.createGain()
        out.gain.value=.35
        out.connect(audio.destination)
        hiss=audio.createBuffer(1,audio.sampleRate,audio.sampleRate)
        const d=hiss.getChannelData(0)
        for (let i=0;i<d.length;i++) d[i]=Math.random()*2-1
      }
      if (audio.state!=='running') audio.resume().catch(()=>{})
    } catch { audio=null }
  }
  function play(name) {
    if (!on || audio?.state!=='running') return
    for (const {noise,tone='sine',from,to,time,gain=1,wait=0} of table[name]||[]) {
      const t=audio.currentTime+wait, level=audio.createGain()
      level.gain.setValueAtTime(gain,t)
      level.gain.exponentialRampToValueAtTime(.001,t+time)
      level.connect(out)
      let source, pitch
      if (noise) {
        source=audio.createBufferSource()
        source.buffer=hiss
        source.loop=true
        const f=audio.createBiquadFilter()
        f.type='lowpass'
        pitch=f.frequency
        source.connect(f).connect(level)
      } else {
        source=audio.createOscillator()
        source.type=tone
        pitch=source.frequency
        source.connect(level)
      }
      pitch.setValueAtTime(from,t)
      pitch.exponentialRampToValueAtTime(to,t+time)
      source.onended=()=>level.disconnect()
      source.start(t)
      source.stop(t+time)
    }
  }
  return {wake,play,get on(){return on},set(value){on=value;if(value)wake();else audio?.suspend().catch(()=>{})},dispose(){audio?.close().catch(()=>{});audio=null}}
}
