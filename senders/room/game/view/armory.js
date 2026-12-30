import {wrist} from './map.js'
import {createGame} from '../rules/index.js'
import {ALWAYS,PRICES,SLOTS,TOP,WEAPONS} from '../rules/settings.js'

// The armory: weapons are unlocked and upgraded with the points of finished games, and picked before each game.
// Kept on this phone only. Anything unreadable in the store starts over.
const KEY='splice-sky-armory', ALL=Object.keys(WEAPONS), big=n=>!!WEAPONS[n].station
const whole=n=>Number.isSafeInteger(n) && n>=0
function load() {
  let kept={}
  try { kept=JSON.parse(localStorage.getItem(KEY))||{} } catch {}
  const levels={}
  for (const n of ALL) {
    const v=kept.levels?.[n]
    levels[n]=whole(v) && v<=TOP ? v : 0
    if (ALWAYS.includes(n) || !PRICES.unlock[n]) levels[n]||=1
  }
  const picks=(Array.isArray(kept.picks) ? [...new Set(kept.picks)] : ['grenade']).filter(n=>levels[n] && !big(n) && !ALWAYS.includes(n)).slice(0,SLOTS)
  return {points:whole(kept.points) ? kept.points : 0,levels,picks}
}

export function armory(root, skin, {start,back,rival}) {
  const {words}=skin, my=load(), panel=document.createElement('section'), cards={}
  panel.className='armory'
  const make=(tag,parent,text='',kind='')=>{
    const e=document.createElement(tag)
    e.textContent=text
    e.className=kind
    parent.append(e)
    return e
  }
  const press=(parent,run,kind='')=>{
    const b=make('button',parent,'',kind)
    b.onclick=run
    return b
  }
  const head=make('div',panel,'','top'), title=make('b',head,words.armory.title), purse=make('span',head,'','purse')
  const foe=press(head,()=>{foe.textContent=rival()}), leave=press(head,()=>back()), go=press(head,()=>start(),'start')
  make('small',title,words.armory.hint(SLOTS))
  leave.textContent=words.armory.back
  go.textContent=words.armory.start
  // A map draft only affects the next match after it is accepted.
  let seed=null
  const text=words.editor
  const edit=press(head,()=>{
    head.hidden=grid.hidden=true
    editor.hidden=false
    field.value=String(seed ?? roll())
    preview()
    field.focus()
  },'edit')
  edit.textContent=text.open
  const grid=make('div',panel,'','cards')
  const editor=make('div',panel,'','editor')
  editor.hidden=true
  const survey=wrist(editor,{colours:skin.map,css:skin.teams.map(t=>t.css),label:text.legend})
  const tools=make('div',editor,'','tools')
  make('b',tools,text.open)
  const field=make('input',make('label',tools,text.seed))
  field.inputMode='numeric'
  field.maxLength=10
  const hint=make('small',tools,text.legend)
  hint.setAttribute('role','status')
  const roll=()=>crypto.getRandomValues(new Uint32Array(1))[0]
  const next=press(tools,()=>{field.value=String(roll());preview()})
  next.textContent=text.roll
  const show=press(tools,preview)
  show.textContent=text.preview
  const cancel=press(tools,closeEditor)
  cancel.textContent=words.armory.back
  const use=press(tools,()=>{
    seed=Number(field.value)
    edit.textContent=text.chosen(seed)
    closeEditor()
  },'use')
  use.textContent=text.apply
  function preview() {
    const valid=/^[0-9]+$/.test(field.value) && Number(field.value)<=4294967295
    field.setAttribute('aria-invalid',!valid)
    use.disabled=!valid
    hint.textContent=valid ? text.legend : text.invalid
    if (!valid) return
    const draft=createGame({seed:Number(field.value),size:4})
    survey.draw(draft.terrain)
    survey.tick(draft,performance.now(),0)
  }
  function closeEditor() {
    editor.hidden=true
    head.hidden=grid.hidden=false
    edit.focus()
  }
  field.oninput=()=>{ use.disabled=true; hint.textContent=text.changed }
  field.onkeydown=e=>{ if (e.key==='Enter') { e.preventDefault(); preview() } }
  editor.onkeydown=e=>{ if (e.key==='Escape') { e.preventDefault(); closeEditor() } }
  const save=()=>{
    try { localStorage.setItem(KEY,JSON.stringify(my)) } catch {}
    draw()
  }
  const price=n=>my.levels[n]===0 ? PRICES.unlock[n] : PRICES.upgrade[my.levels[n]-1]
  for (const n of ALL) {
    const card=make('div',grid,'','card'), name=make('div',card,'','name')
    name.innerHTML=skin.icons[n]
    make('b',name,words.weapons[n])
    const level=make('span',name,'','level')
    make('p',card,words.armory.about[n])
    const perk=make('p',card,'','perk'), row=make('div',card,'','row')
    const pick=press(row,()=>{
      if (my.picks.includes(n)) my.picks=my.picks.filter(p=>p!==n)
      else my.picks=[...my.picks,n].slice(-SLOTS)          // the oldest choice makes room
      save()
    })
    const buy=press(row,()=>{
      const cost=price(n)
      if (!cost || cost>my.points) return
      my.points-=cost
      my.levels[n]++
      if (my.levels[n]===1 && my.picks.length<SLOTS) my.picks.push(n)
      save()
    })
    pick.dataset.pick=buy.dataset.buy=n
    cards[n]={card,level,perk,pick,buy}
  }
  function draw() {
    purse.textContent=words.armory.points(my.points)
    for (const [n,{card,level,perk,pick,buy}] of Object.entries(cards)) {
      const have=my.levels[n], on=ALWAYS.includes(n) || my.picks.includes(n), cost=price(n)
      card.classList.toggle('locked',!have)
      level.textContent='■'.repeat(have)+'□'.repeat(TOP-have)
      level.setAttribute('aria-label',words.armory.level(have,TOP))
      perk.textContent=words.armory.next(Math.min(TOP,Math.max(2,have+1)),words.armory.tiers[n][Math.min(1,Math.max(0,have-1))])
      pick.textContent=big(n) ? words.armory.map : ALWAYS.includes(n) ? words.armory.always : !have ? words.armory.locked : on ? words.armory.packed : words.armory.pack
      pick.disabled=big(n) || ALWAYS.includes(n) || !have
      pick.setAttribute('aria-pressed',on)
      buy.textContent=!cost ? words.armory.top : (have ? words.armory.upgrade : words.armory.unlock)+' '+cost
      buy.disabled=!cost || cost>my.points
      for (const button of [buy,pick]) button.setAttribute("aria-label",button.textContent+" · "+words.weapons[n])
    }
  }
  draw()
  root.append(panel)
  return {
    get seed(){return seed},
    get open(){return !panel.hidden},
    show(canLeave,foeName){foe.textContent=foeName;root.classList.add('packing');leave.hidden=!canLeave;panel.hidden=false;draw()},
    hide(){seed=null; edit.textContent=text.open; panel.hidden=true;root.classList.remove('packing')},
    loadout:()=>Object.fromEntries([...ALWAYS,...my.picks,...ALL.filter(big)].map(n=>[n,my.levels[n]])),
    earn(points){my.points+=points;save()}
  }
}
