// Halo's Assistant page: the owner's control over AI helpers. No AI is included or contacted here. It gives a helper that
// the owner runs a key for one window, shows who has access, and takes it back. The key is shown once and kept nowhere.
{
const link=Halo.link,kit=Halo.kit
const {set,attr,off,button,label,box,saying,held,words,send,follow,keyed,pager,begin,away}=kit
kit.css(`
#appTree #halo article.hp.hp-ai{align-items:center;justify-content:center}
#appTree #halo .hp.hp-ai>*{max-width:100%}
.hp-ai .hp-body{display:flex;flex-direction:column;gap:5px;align-items:center;width:100%}
.hp-lead{font:14px/19px system-ui;color:#e9f9ff;overflow-wrap:anywhere}
.hp-lead small{display:block;font-size:12px;line-height:16px;color:#9fc9d3}
#appTree #halo .hp.hp .hp-pill{display:flex;align-items:center;gap:7px;padding:0 0 0 13px;border:1px solid #72e8fa66;border-radius:21px;background:#071820;min-height:42px}
#appTree #halo .hp.hp .hp-pill.strong{border-color:#ffb373;background:#24160c}
.hp-pill b,#appTree .hp-pill b{display:block;width:auto;height:auto;font:600 13px/17px system-ui;color:#c9f8ff;background:none;white-space:nowrap}
#appTree .hp-pill.strong b{color:#ffd0a5}
#appTree .hp .hp-pill span{max-width:190px}
.hp-pill small{display:block;max-width:190px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:11px;line-height:14px;color:#9fc9d3;text-align:left}
#appTree #halo .hp.hp .hp-pill button{border-radius:20px}
.hp-ai .hp-pills{flex-wrap:wrap}
#appTree #halo .hp.hp-ai .hp-pills>*{max-width:none;flex-direction:row}
#appTree #halo .hp.hp-ai :is(.hp-lead,.hp-idea,.hp-code){padding:4px 12px;border-radius:12px;background:#040a12e0}
.hp-idea{max-height:110px;padding-block:0!important;border:solid #040a12;border-width:4px 0;overflow:hidden;font:13px/17px system-ui;color:#f1fbff;overflow-wrap:anywhere}
.hp-code{display:grid;grid-template-columns:auto minmax(0,1fr);gap:2px 12px;text-align:left;font:13px/20px ui-monospace,Menlo,monospace;color:#ffd0a5}
.hp-code code{overflow-wrap:anywhere;-webkit-user-select:all;user-select:all;touch-action:auto}
.hp-code i{font:12px/20px system-ui;color:#9fc9d3}
#haloHelpers{position:absolute;z-index:3;left:54px;top:46px;max-width:calc(100% - 120px);pointer-events:auto}
#haloHelpers[hidden]{display:none}
:is(#stage.wide,#stage.bare,#dock.open) #haloHelpers{left:calc(50% + 36px);top:auto;bottom:calc(max(5px,env(safe-area-inset-bottom)) + 16px);max-width:calc(50% - 84px)}
#dock.open #haloHelpers.haloHelpers{max-width:calc(50% - 42px)}
#stage.bare.aside #haloHelpers{left:auto;right:76px}
#haloHelpers button{display:flex;align-items:center;gap:7px;max-width:100%;min-height:40px;padding:0 13px;border-radius:20px;border:1px solid #72e8fa88;background:#061016f2;color:#c9f8ff;font:600 12.5px/1 system-ui}
#haloHelpers span{overflow:hidden;text-overflow:ellipsis;white-space:pre;line-height:1.4}#haloHelpers span+span{flex:none;margin-left:-7px}
#haloHelpers button:before{content:'';flex:none;width:8px;height:8px;border-radius:50%;background:currentColor}
#haloHelpers button.strong{border-color:#ffb373;color:#ffc896}
#haloHelpers button.aim{border-color:#ffb373;box-shadow:0 0 12px #ffb37355}
#shade:not([hidden])~#dock:has(#haloHelpers:not([hidden])){z-index:31}
#shade:not([hidden])~#dock:has(#haloHelpers:not([hidden])) #apps{visibility:hidden}
`)
const LEVEL={observe:['View only','Sees this one window, and nothing else.'],suggest:['Can suggest','Sees this window and may put suggestions to you.'],
 control:['Can click','Sees, clicks and scrolls in this window. Somebody has to say yes at the PC.']}
const ORDER=Object.keys(LEVEL),MINUTES=[5,10,15,30,60]
const can=g=>LEVEL[g.level]?.[0]||g.level
const left=g=>{const s=Math.ceil((g.expires-link.now())/1000);return s>90?Math.round(s/60)+' min left':Math.max(0,s)+' s left'}
// The PC does not say when a grant's time is over, so that is worked out here.
const helpers=()=>(link.state.ai?.grants||[]).filter(g=>g.expires>link.now()).sort((a,b)=>ORDER.indexOf(b.level)-ORDER.indexOf(a.level))
const ideas=()=>{const live=new Map(helpers().map(g=>[g.id,g]));return(link.state.ai?.suggestions||[]).filter(s=>s.state==='open'&&live.has(s.grant)).map(s=>({...s,from:live.get(s.grant).name}))}
const consent=()=>link.state.consent||{id:null,what:null,state:'none'}
const NONE='Splice XR includes no AI and contacts none. You run your own helper and give it a key here.'

// A yes at the PC for clicking. The key can be collected once, so it is asked for once.
let waiting=null // {id, before: the question before it, name}
const answer=()=>{ // what became of that question
 if(!waiting)return null
 const c=consent()
 return c.id===waiting.id?c.state:c.id===waiting.before?'waiting':link.live?'gone':'waiting'
}

Halo.pages.Assistant=({row})=>{
 if(link.demo)return false
 begin(row);row.classList.add('hp-ai')
 const body=box(row,'hp-body'),say=saying(row)
 let update=()=>{},made=null,collecting=false,later,told='',at=null
 function go(view,...more){
  const inside=body.contains(document.activeElement);clearTimeout(later);at=view;told=null
  body.replaceChildren();update=()=>{};update=view(...more)||update;run()
  if(inside)[...body.querySelectorAll('button')].find(b=>!b.closest('[hidden]'))?.focus({preventScroll:true})
 }
 const calmly=f=>{clearTimeout(later);if(!row.isConnected)return;held(row)?later=setTimeout(()=>calmly(f),300):f()} // never under a hand
 function note(t){ // the state of things. What an action said stays until this changes
  if(t===told)return;if(t||say.textContent===told)set(say,t);told=t
 }
 function run(){
  update()
  const c=consent(),mine=answer()
  if(mine==='allowed'&&!collecting&&link.live)collect()
  else if(mine==='denied'||mine==='failed'){waiting=null;set(say,'Nobody said yes at the PC, so nothing was given.')}
  else if(mine==='gone'&&!collecting){waiting=null;set(say,'That question is gone. Nothing was collected, so look below before you ask again.')}
  note(away()||(c.state==='waiting'?c.what==='ai.enable'||c.what==='ai.control'?'Answer on your PC. No answer within 30 seconds means no.':'Another question is open on your PC. Answer that first.':
   c.what==='ai.enable'&&c.state==='denied'&&!link.state.ai?.enabled?'The PC did not say yes.':''))
 }
 async function collect(){
  collecting=true;const mine=waiting;waiting=null
  try{const got=await link.call('ai/collect',{consent:mine.id});show(got,mine.name)}
  catch(e){set(say,'The key did not arrive. '+(e.code==='offline'?'If '+mine.name+' is listed, stop it and add it again.':words(e)))}
  finally{collecting=false}
 }
 const show=(got,name)=>{made={...got,name};calmly(()=>go(key))}

 // Who has access now
 function main(){
  const lead=box(body,'hp-lead'),head=box(lead,'','span'),small=box(lead,'','small')
  const pills=box(body,'hp-row hp-list hp-pills');pills.setAttribute('role','group');pills.setAttribute('aria-label','Helpers with access')
  const tools=box(body,'hp-row')
  const allow=button(tools,'Allow AI helpers',b=>{set(say,'');send(b,'ai/enable',{},say)});allow.classList.add('go')
  const add=button(tools,'Add a helper',()=>{set(say,'');go(grant)},'more');add.classList.add('go')
  const idea=button(tools,'',()=>{set(say,'');go(suggestions)});idea.classList.add('hot')
  const all=button(tools,'Stop all',b=>{set(say,'');send(b,'ai/revoke',{},say)},'stop'),none=button(tools,'Switch off',async b=>{
   const{data}=await send(b,'ai/disable',{},say);if(data)set(say,'AI helpers are off. Every key has stopped working.')})
  return()=>{
   const ai=link.state.ai,on=!!ai?.enabled,list=on?helpers():[],asking=consent().state==='waiting',no=!link.can('ai'),n=ideas().length
   const why=link.live&&no?link.why('ai')||'Not offered on this PC.':''
   set(head,why?'AI helpers are not available':!ai?'Asking your PC…':on?list.length?'':'No helper has access':asking&&consent().what==='ai.enable'?'Asking at the PC…':'AI helpers are off')
   set(small,why||(on&&list.length?'':NONE));lead.hidden=on&&!!list.length
   keyed(pills,list,g=>{
    const p=document.createElement('div');p.className='hp-pill';const t=box(p,'','span');box(t,'','b');box(t,'','small')
    button(p,'Stop',b=>{set(say,'');send(b,'ai/revoke',{grant:p.dataset.k},say)});return p
   },(p,g)=>{
    p.classList.toggle('strong',g.level==='control');set(p.querySelector('b'),g.name+' | '+can(g))
    const w=link.state.windows?.windows?.find(w=>w.id===g.window)
    set(p.querySelector('small'),left(g)+(g.actions?' · '+g.actions+(g.actions===1?' action':' actions'):'')+(w?' · '+w.title:link.state.windows?.windows?' · window closed':''))
    const b=p.querySelector('button');attr(b,'aria-label','Stop '+g.name);off(b,!link.live)
   })
   const hands=held(tools),see=(b,yes)=>{if(!hands)b.hidden=!yes;off(b,!yes||!link.live)}
   see(allow,!on&&!no&&!!ai);if(asking)off(allow,true)
   see(add,on);if(list.length>=3||waiting||collecting)off(add,true)
   see(idea,n>0);if(n)label(idea,n===1?'1 suggestion':n+' suggestions')
   see(all,list.length>0);see(none,on)
  }
 }
 // A new helper: which window, how far, how long
 function grant(){
  let window=null,level='observe',minutes=15
  const windows=pager(body,'Window',3,x=>button(document.createDocumentFragment(),x.title,()=>{window=x.id;run()}),(b,x)=>{label(b,x.title);b.title=x.title;attr(b,'aria-pressed',x.id===window)})
  const how=box(body,'hp-row'),levels=box(how,'hp-row');levels.setAttribute('role','group');levels.setAttribute('aria-label','What it may do')
  const picks=ORDER.map(k=>[k,button(levels,LEVEL[k][0],()=>{level=k;run()})])
  const time=box(how,'hp-row'),step=d=>{minutes=MINUTES[Math.max(0,Math.min(MINUTES.length-1,MINUTES.indexOf(minutes)+d))];run()}
  const less=button(time,'',()=>step(-1),'less','Less time'),shown=box(time,'hp-vol','output'),more=button(time,'',()=>step(1),'more','More time')
  const last=box(body,'hp-row'),name=box(last,'','input');name.type='text';name.maxLength=30;name.value='Helper';name.autocomplete='off';name.spellcheck=false;name.setAttribute('aria-label','Name of the helper')
  const give=button(last,'Give access',async b=>{
   const n=name.value.replace(/\s+/g,' ').trim();if(!n){set(say,'Give it a name first.');return}
   const before=consent().id,{data}=await send(b,'ai/grant',{name:n,level,window,minutes},say)
   if(!data)return
   if(data.consent){waiting={id:data.consent,before,name:n};if(row.isConnected)go(main)}
   else show(data,n)
  });give.classList.add('go')
  button(last,'Back',()=>{set(say,'');go(main)},'back')
  const hint=box(body,'hp-tag')
  return()=>{
   const all=link.state.windows?.windows||[];if(window&&link.live&&!all.some(w=>w.id===window))window=null
   windows.set(all)
   for(const[k,b]of picks)attr(b,'aria-pressed',k===level)
   set(shown,minutes+' min');off(less,minutes===MINUTES[0]);off(more,minutes===MINUTES.at(-1))
   off(give,!window||!link.live||!link.state.ai?.enabled||consent().state==='waiting')
   set(hint,!all.length?'There is no open window on your PC to choose.':window?LEVEL[level][1]:'Choose the one window it may see.')
  }
 }
 // The key, once
 function key(){
  if(!made)return main()
  const born=Date.now()
  const{name}=made,id=made.grant,text=JSON.stringify({grant:made.grant,key:made.key})
  set(box(body,'hp-lead'),'Key for '+name);const code=box(body,'hp-code')
  set(box(code,'','i'),'Grant');set(box(code,'','code'),made.grant);set(box(code,'','i'),'Key');set(box(code,'','code'),made.key)
  box(body,'hp-tag').textContent='Shown only now. It is gone when you leave this page. Give it to your helper only.'
  const tools=box(body,'hp-row'),copy=button(tools,'Copy',async()=>{
   try{await navigator.clipboard.writeText(text);set(say,'Copied. Paste it into your helper.')}
   catch{set(say,'This browser did not copy it. Tap Copy with your finger, or select the text.')}
  },'clip');copy.classList.add('go')
  button(tools,'Done',()=>{set(say,'');go(main)})
  button(tools,'Stop',async b=>{const{data}=await send(b,'ai/revoke',{grant:id},say);if(data)go(main)},'stop','Stop '+name)
  made=null
  return()=>{if(link.live&&link.state.ai&&!helpers().some(g=>g.id===id)&&Date.now()-born>4000)calmly(()=>{if(at===key){set(say,name+' has no access any more.');go(main)}})}
 }
 function suggestions(){
  let n=0,now=null;const from=box(body,'hp-tag'),text=box(body,'hp-idea'),tools=box(body,'hp-row')
  const back=button(tools,'',()=>{n--;now=null;run()},'left','Earlier suggestion'),reply=accept=>async b=>{const{data}=await send(b,'ai/answer',{id:now.id,accept},say);if(data)set(say,accept?'Accepted. That only says yes: nothing was done on your PC.':'Dismissed.')}
  const yes=button(tools,'Accept',reply(true)),no=button(tools,'Dismiss',reply(false)),on=button(tools,'',()=>{n++;now=null;run()},'right','Next suggestion')
  const more=button(tools,'More',()=>{const down=text.scrollTop+85;text.scrollTop=down>=text.scrollHeight-25?0:down},null,'Read on') // a pinch cannot scroll
  yes.classList.add('go');button(tools,'Back',()=>{set(say,'');go(main)},'back')
  return()=>{
   const list=ideas(),same=list.findIndex(s=>s.id===now?.id)
   if(same<0&&now&&held(tools)){off(yes,true);off(no,true);return} // answered elsewhere: another one must not slide under the hand
   if(!list.length){now=null;set(from,'');set(text,'No open suggestions.')}
   else{n=same>=0?same:Math.max(0,Math.min(n,list.length-1));now=list[n];set(from,now.from+' suggests'+(list.length>1?' · '+(n+1)+' of '+list.length:''));if(text.textContent!==now.text){set(text,now.text);text.scrollTop=0}}
   if(!held(tools))more.hidden=text.scrollHeight<=text.clientHeight+2
   for(const b of[yes,no])off(b,!now||!link.live)
   if(!held(tools))back.hidden=on.hidden=list.length<2
   off(back,n<=0);off(on,n>=list.length-1)
  }
 }
 go(main);follow(row,['ai','consent','windows'],run,true);return true
}

// Outside the panel: who has access, for as long as somebody has.
let chip,who,what
function open(){
 if(shade)setShade(false)
 if(session)renderHalo('Assistant');else browseApps('Assistant')
}
function sign(){
 const list=helpers()
 if(!chip){
  if(!list.length)return
  const dock=document.getElementById('dock');chip=document.createElement('div');chip.id='haloHelpers';chip.className='haloHelpers';chip.setAttribute('role','status')
  const b=document.createElement('button');b.type='button';b.onclick=open;who=document.createElement('span');what=document.createElement('span');b.append(who,what);chip.append(b);dock.append(chip)
 }
 chip.hidden=!list.length;if(!list.length)return
 const g=list[0],b=chip.firstChild,rest=list.length>1?' +'+(list.length-1):''
 b.classList.toggle('strong',g.level==='control');set(who,g.name);set(what,' | '+can(g)+rest)
 attr(b,'aria-label','AI helpers with access: '+list.map(g=>g.name+', '+can(g).toLowerCase()).join('. ')+'. Open the Assistant page')
}
if(!link.demo){link.on('ai',sign);link.on('status',sign);setInterval(sign,1000)}
}
