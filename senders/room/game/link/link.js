// Two devices, one game. Both run the same rules, so only what the players do has to travel: a list of [tick, command] that both sides
// keep whole. Each side shows its latest state to the other over a channel that may drop or repeat things, and fills in what the other lacks.
// Nothing here knows the page or where the channel comes from.
// channel: {presence({g}), onPeers(fn)}; fn gets {peers: [{peer, sameTab, presence}]}
import {command,createGame,idle,step} from '../rules/index.js'

const ROOM=2200
const id=()=>Array.from(crypto.getRandomValues(new Uint32Array(2)),n=>n.toString(36)).join('')
const seed=()=>crypto.getRandomValues(new Uint32Array(1))[0]
const whole=n=>Number.isSafeInteger(n) && n>=0
const text=v=>typeof v==='string' && v.length>0 && v.length<40
const match=m=>m && text(m.id) && whole(m.seed) && whole(m.rev) && whole(m.c) && Array.isArray(m.seats) && m.seats.length===2 && m.seats.every(s=>s===null || text(s))
const spots=p=>p===null || Array.isArray(p) && p.length===4 && p.every(s=>s && ['x','y','z'].every(k=>Number.isFinite(s[k])))
const entry=e=>Array.isArray(e) && whole(e[0]) && e[1] && typeof e[1]==='object' && typeof e[1].type==='string'
const read=(store,KEEP)=>{ try { const k=JSON.parse(store().getItem(KEEP)); return k && text(k.me) && match(k.match) && k.places?.length===2 && k.places.every(spots) && Array.isArray(k.log) && k.log.every(entry) ? k : null } catch { return null } }

/** A number for the whole state, to notice when the two games are no longer the same. */
export function sum(game) {
  let h=game.rng|0
  const mix=v=>{ h=Math.imul(h^Math.round(v*1000),0x5bd1e995); h^=h>>>13 }
  mix(game.tick); mix(game.turn)
  for (const u of game.units) { mix(u.x); mix(u.y); mix(u.z); mix(u.health) }
  for (const b of game.bases) mix(b.health)
  return h>>>0
}

/** key: where the game is kept on this device. every: ms between two messages. */
export function link(channel, {teams, size=4, changed=()=>{}, key='', every=80} = {}) {
  const KEEP='splice-sky-live'+key
  let here=read(()=>sessionStorage,KEEP), old=here ? null : read(()=>localStorage,KEEP)
  let me=here?.me ?? id(), game=here?.match ?? null, places=here?.places ?? [null,null], log=here?.log ?? []
  let others=[], claim=null, done=0, put=false, at=0, sent=0, timer=0, fresh=!!game, broken=false, marks=new Map(), kept=0, ended=false
  const side=()=>game ? game.seats.indexOf(me) : -1
  const rival=()=>game && others.find(o=>o.me===game.seats[1-side()] && o.match?.id===game.id) || null
  function keep() {
    clearTimeout(kept)
    kept=setTimeout(()=>{
      const all=JSON.stringify({me,match:game,places,log})
      try { sessionStorage.setItem(KEEP,all) } catch {}
      try { if (game && !ended) localStorage.setItem(KEEP,all); else localStorage.removeItem(KEEP) } catch {}
    },300)
  }
  function show() {                            // at most once in `every` ms, always the newest state
    if (timer) return
    timer=setTimeout(()=>{
      timer=0
      sent=performance.now()
      const from=Math.min(rival()?.n ?? 0,log.length), part=[]
      for (let n=from, room=ROOM;n<log.length && (room-=JSON.stringify(log[n]).length+1)>0;n++) part.push(log[n])
      Promise.resolve(channel.presence({g:{v:1,me,match:game,claim,places,n:log.length,at,from,part,mark:[...marks].at(-1) ?? null}})).catch(()=>{})
    },Math.max(0,every-(performance.now()-sent)))
  }
  function take(next,with_) {                  // a game to play from now on
    game=next
    places=with_?.places?.every(spots) ? [...with_.places] : [null,null]
    log=[]
    done=at=0
    put=ended=broken=false
    marks=new Map()
    claim=null
    fresh=true
    keep()
  }
  function hear({peers}) {
    others=peers.filter(p=>!p.sameTab && p.presence?.g?.v===1 && text(p.presence.g.me)).map(p=>p.presence.g).filter(g=>(g.match===null || match(g.match)) && Array.isArray(g.places) && g.places.length===2 && g.places.every(spots) && whole(g.n) && whole(g.from) && whole(g.at) && Array.isArray(g.part))
    for (const o of others) {
      const m=o.match
      if (m?.seats.includes(me) && m.seats.includes(o.me) && (!game || m.id!==game.id && (m.rev>game.rev || m.rev===game.rev && m.id>game.id && game.seats.includes(o.me)))) take(m,o)
      if (!game) continue
      if (o.claim?.id===game.id && side()>=0 && o.claim.seat===1-side() && o.me!==me && !rival() && game.seats[1-side()]!==o.me) {       // a free seat, or one whose player is gone
        const seats=[...game.seats]
        seats[1-side()]=o.me
        game={...game,seats,c:game.c+1}
        keep()
      }
      if (m?.id!==game.id || !m.seats.includes(o.me)) continue
      if (m.c>game.c && m.seats.includes(me)) game=m
      if (o.me!==game.seats[1-side()]) continue
      for (const t of [0,1]) if (!places[t] && o.places[t]) { places[t]=o.places[t]; keep() }
      if (o.from<=log.length) for (const e of o.part.slice(log.length-o.from)) { if (!entry(e)) break; log.push(e); keep() }
      if (Array.isArray(o.mark) && marks.has(o.mark[0]) && marks.get(o.mark[0])!==o.mark[1]) broken=true
    }
    show()
    changed()
  }
  const stop=channel.onPeers(hear)
  function settle(state) {                     // both teams stand: the first turn begins
    if (put || state.phase!=='setup' || !places[0] || !places[1]) return
    put=true
    for (const team of [0,1]) if (!state.placed[team] && !command(state,{type:'deploy',team,places:places[team],ready:true}).ok) broken=true
  }
  /** Carries out what is due at this tick. True when the game may go one step on. */
  function may(state) {
    settle(state)
    while (log[done]?.[0]===state.tick && state.phase==='aim') if (!command(state,log[done++][1]).ok) broken=true
    const next=log[done]
    if (next && next[0]<state.tick) { broken=true; return false }
    if (next) return true
    if (idle(state)) return false
    if (state.phase!=='aim' || state.units.find(u=>u.id===state.active).team===side()) return true
    const o=rival()
    return !!o && o.n<=log.length && state.tick<o.at      // no further than the other side has been
  }
  show()
  return {
    get side(){return side()}, get match(){return game}, get broken(){return broken}, get here(){return !!rival()},
    get ready(){return !!game && side()>=0 && !!game.seats[1-side()]},
    get placed(){return places}, get old(){return old},
    /** Games in this room that have a free seat: [{id, seat}] */
    get open(){return others.filter(o=>o.match).flatMap(o=>{
      const mine=o.match.seats.indexOf(o.me), other=o.match.seats[1-mine]
      return mine<0 || other!==null && others.some(p=>p.me===other) ? [] : [{id:o.match.id,seat:1-mine}]
    })},
    host() { take({id:id(),seed:seed(),rev:1,c:0,seats:[me,null]}); fresh=false; show(); changed() },
    join({id,seat}) { game=null; claim={id,seat}; show(); changed() },
    resume() { if (!old) return; me=old.me; game=old.match; places=old.places; log=old.log; old=null; fresh=true; show(); keep(); changed() },
    leave() { game=claim=null; places=[null,null]; log=[]; keep(); show(); changed() },
    again() { take({...game,id:id(),seed:seed(),rev:game.rev+1}); show(); changed() },
    /** True once when there is a new game to show. */
    get news(){ return fresh },
    /** The game as it is now, after everything that has happened in it. */
    start() {
      fresh=put=false
      done=0
      const state=createGame({seed:game.seed,first:game.seed&1,size,teams,squad:true,setup:true})
      while (may(state)) step(state)
      at=state.tick
      return state
    },
    may,
    lag(state) { const o=rival(), last=log.at(-1)?.[0] ?? 0; return Math.max(last,o && o.n<=log.length && state.phase==='aim' ? o.at : 0)-state.tick },
    get even(){return done===log.length},
    place(list) { places[side()]=list; keep(); show() },
    say(tick,cmd) { log.push([tick,cmd]); done=log.length; at=tick; keep(); show() },
    now(tick) { if (tick!==at) { at=tick; show() } },
    mark(state) { marks.set(state.turn,sum(state)); if (marks.size>4) marks.delete(marks.keys().next().value) },
    over() { ended=true; keep() },
    dispose() { stop?.(); clearTimeout(timer) }
  }
}
