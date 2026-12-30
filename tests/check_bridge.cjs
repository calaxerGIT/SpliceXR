// senders/room/halo-bridge.js with a pretend page and a pretend PC: node tests/check_bridge.cjs
const assert=require('node:assert/strict'),{create}=require('../senders/room/halo-bridge.js')
const {Gaze}=require('../senders/room/tracking.js')
const turn=async()=>{for(let i=0;i<20;i++)await new Promise(setImmediate)}
class Page extends EventTarget{
 constructor(more={}){super()
  Object.assign(this,{spliceHalo:1,spliceControl:'token',innerWidth:800,innerHeight:400,AbortController,TextDecoder,CustomEvent,
   JSON,clock:0,timers:new Map(),n:0,sent:[],events:[],streams:[],rand:1,answers:{},...more})
  this.Date={now:()=>this.clock};this.Math={random:()=>this.rand*.999999}
  this.document=Object.assign(new EventTarget(),{hidden:false})
  const dispatch=this.dispatchEvent.bind(this)
  this.dispatchEvent=e=>{if(e.type.startsWith('splice:'))this.events.push([e.type.slice(7),e.detail]);return dispatch(e)}
  this.halo=create(this,this.options)}
 setTimeout(f,ms=0){this.timers.set(++this.n,{f,at:this.clock+ms,ms});return this.n}
 clearTimeout(n){this.timers.delete(n)}
 async pass(ms){const end=this.clock+ms;for(;;){await turn();const next=[...this.timers].filter(([,t])=>t.at<=end).sort((a,b)=>a[1].at-b[1].at)[0]
  if(!next)break;this.timers.delete(next[0]);this.clock=next[1].at;next[1].f()}this.clock=end;await turn()}
 async fetch(url,o){
  const route=url.replace('/halo/v1/',''),body=JSON.parse(o.body);this.sent.push({url,route,body,o})
  const say=(status,b)=>new Response(b===undefined?null:JSON.stringify(b),{status}),ok=data=>say(200,{ok:true,data})
  const own=this.answers[route];if(own!==undefined){const a=typeof own==='function'?await own(body,o):own
   if(a instanceof Error)throw a;return Array.isArray(a)?say(...a):ok(a)}
  if(route==='hello')return ok({version:1,boot:this.boot||'b1',topics:['media','devices','workspaces','health']})
  if(route==='events'){let c;const s=new ReadableStream({start:k=>c=k});o.signal.addEventListener('abort',()=>{try{c.error(o.signal.reason)}catch{}})
   const line=x=>c.enqueue(new TextEncoder().encode(typeof x==='string'?x:JSON.stringify(x)+'\n'))
   this.streams.push({line,end:()=>c.close(),signal:o.signal});line({topic:'hello',version:1,boot:this.boot||'b1'});return new Response(s)}
  return ok({})}
 of(name){return this.events.filter(e=>e[0]===name).map(e=>e[1])}
 count(route){return this.sent.filter(s=>s.route===route).length}
 hide(h){this.document.hidden=h;this.document.dispatchEvent(new Event('visibilitychange'))}
 get last(){return this.streams.at(-1)}
}
const refused=(code,status=403)=>[status,{ok:false,error:{code,message:'no',retry:false}}]
const song=(more={})=>({id:'s1',app:'Spotify',current:true,title:'A',artist:'B',album:'C',state:'playing',art:null,can:{next:true},position:1,at:1,...more})
const up=async(more)=>{const p=new Page(more);p.halo.start();await turn();return p}
const tests=[],test=(name,f)=>tests.push([name,f])

test('says it is live and sends the page token, to its own address only',async()=>{const p=await up()
 assert.deepEqual(p.of('connection').map(c=>c.state),['connecting','live'])
 for(const s of p.sent){assert.ok(s.url.startsWith('/halo/v1/'));assert.equal(s.o.method,'POST');assert.equal(s.o.headers['X-Splice-Control'],'token');assert.equal(s.o.redirect,'error')}
 assert.deepEqual(p.sent[1].body,{topics:['media','devices','workspaces','health'],viewer:p.halo.viewer})})
test('without Halo nothing is sent, commands say so, and gaze still works',async()=>{for(const off of[{spliceHalo:null},{spliceHalo:undefined},{spliceControl:null}]){
 const p=await up(off);await p.pass(60000);p.hide(true);p.hide(false);p.dispatchEvent(new Event('online'));await turn()
 assert.equal(p.halo.connection.state,'off');await assert.rejects(p.halo.launch('x'),{code:'unavailable'})
 p.halo.gaze({x:.5,y:.5});assert.deepEqual(p.of('gaze'),[{x:400,y:200}]);assert.equal(p.sent.length,0)}})
test('devices: the whole list, only the asked fields, told on change',async()=>{const p=await up()
 const pc={id:'pc',kind:'windows',online:true,slots:[0,1,2],apps:true},linux={id:'linux',kind:'linux',online:false,slots:[3],apps:false}
 p.last.line({topic:'devices',seq:1,data:{devices:[pc,linux]}});p.last.line({topic:'devices',seq:2,data:{devices:[pc,linux]}});await turn()
 assert.deepEqual(p.of('devices'),[[{id:'pc',name:'PC',slots:[0,1,2],online:true},{id:'linux',name:'Linux',slots:[3],online:false}]])
 p.last.line({topic:'devices',data:{error:'OSError'}});p.last.line({topic:'devices',seq:3,data:{devices:[pc,{...linux,online:true,name:'Box'}]}});await turn()
 assert.equal(p.of('devices').length,2);assert.equal(p.of('devices')[1][1].name,'Box');assert.deepEqual(p.halo.get('devices'),p.of('devices')[1])})
test('other topics pass through; lines may come in pieces',async()=>{const p=await up(),s=JSON.stringify({topic:'workspaces',seq:4,data:{active:'é'}})+'\n'
 const b=new TextEncoder().encode(s),cut=b.indexOf(0xc3)+1,c=p.last;c.line(s.slice(0,9));await turn();c.line(s.slice(9));c.line({topic:'beat'});await turn()
 assert.deepEqual(p.of('workspaces'),[{active:'é'}]);assert.equal(p.of('beat').length,0);assert.ok(cut)})
test('media: shape, artwork once, a revision that ignores position',async()=>{const p=await up();p.answers['media/art']={url:'data:image/png;base64,AA=='}
 const say=(...sessions)=>{p.last.line({topic:'media',data:{sessions}});return turn()}
 await say(song({art:'t1'}));let m=p.of('media');assert.equal(m.length,2)
 assert.deepEqual([m[0].title,m[0].artist,m[0].playing,m[0].artUrl],['A','B',true,null]);assert.equal(m[1].artUrl,'data:image/png;base64,AA==');assert.equal(m[0].revision,m[1].revision)
 await say(song({art:'t1',position:50}));assert.equal(p.halo.get('media').revision,m[0].revision);assert.equal(p.count('media/art'),1)
 await say(song({art:'t1',state:'paused'}));assert.notEqual(p.halo.get('media').revision,m[0].revision);assert.equal(p.halo.get('media').playing,false)
 await say(song({current:false,state:'paused'}),song({id:'s2',current:false,title:'Z'}));assert.equal(p.halo.get('media').title,'Z')
 await say();assert.deepEqual([p.halo.get('media').title,p.halo.get('media').playing,p.halo.get('media').artUrl],['',false,null])
 p.last.line({topic:'media',data:{error:'KeyError'}});await turn();assert.equal(p.halo.get('media').error,'KeyError')})
test('artwork that is not a picture is not used, and late artwork does not replace the next song',async()=>{const p=await up();let give
 p.answers['media/art']=()=>new Promise(f=>give=f)
 p.last.line({topic:'media',data:{sessions:[song({art:'t1'})]}});await turn();p.last.line({topic:'media',data:{sessions:[song({title:'N'})]}});await turn()
 give({url:'data:image/png;base64,AA=='});await turn();assert.equal(p.halo.get('media').title,'N');assert.equal(p.halo.get('media').artUrl,null)
 p.answers['media/art']={url:'https://example.com/a.png'};p.last.line({topic:'media',data:{sessions:[song({art:'t2'})]}});await turn();assert.equal(p.halo.get('media').artUrl,null)})
test('media commands go to the shown player, and a stale revision is not sent',async()=>{const p=await up()
 await assert.rejects(p.halo.media('next'),{code:'not_found'})
 p.last.line({topic:'media',data:{sessions:[song()]}});await turn();const {revision}=p.halo.get('media')
 await p.halo.media('next',{revision});await p.halo.media('volume',{value:.4,session:'s9'})
 await assert.rejects(p.halo.media('next',{revision:'old'}),{code:'conflict'})
 assert.deepEqual(p.sent.filter(s=>s.route==='media/command').map(s=>s.body),[{session:'s1',action:'next'},{session:'s9',action:'volume',value:.4}])})
test('commands: right routes, sent once, errors with their code',async()=>{const p=await up(),h=p.halo
 await h.launch('a');await h.select(2,'left');await h.select(null);await h.workspaces.activate('w');await h.workspaces.list();await h.workspaces.save({name:'n'})
 assert.deepEqual(p.sent.slice(2).map(s=>[s.route,s.body]),[['apps/launch',{id:'a'}],['input/select',{viewer:h.viewer,slot:2,hand:'left'}],['input/select',{viewer:h.viewer,slot:null}],
  ['workspaces/activate',{id:'w'}],['workspaces',{}],['workspaces/save',{name:'n'}]])
 assert.match(h.viewer,/^[a-z0-9]{6,20}$/)
 p.answers['apps/launch']=Error('network');await assert.rejects(h.launch('a'),{code:'no_answer',retry:false})
 p.answers['apps/launch']=[429,{ok:false,error:{code:'slow_down',message:'Wait',retry:true}}];await assert.rejects(h.launch('a'),{code:'slow_down',retry:true,status:429})
 p.answers['apps/launch']=refused('not_approved');await assert.rejects(h.launch('a'),{code:'not_approved'})
 await p.pass(4000);assert.equal(p.count('apps/launch'),4);assert.equal(h.connection.state,'live')
 for(const bad of['../mouse','events','/x','a?b',null])await assert.rejects(h.call(bad),{code:'bad_request'})})
test('a command without an answer ends after a while and is not sent again',async()=>{const p=await up()
 p.answers['apps/launch']=(b,o)=>new Promise((_,no)=>o.signal.addEventListener('abort',()=>no(Error('aborted'))))
 const done=assert.rejects(p.halo.launch('a'),{code:'no_answer'});for(let i=0;i<5;i++){p.last.line({topic:'beat'});await p.pass(4000)}
 await done;assert.equal(p.count('apps/launch'),1)})
test('a refused command stops the page only if the PC refuses the whole page',async()=>{const p=await up()
 p.answers['apps/launch']=refused('forbidden');await assert.rejects(p.halo.launch('a'),{code:'forbidden'});await turn();assert.equal(p.halo.connection.state,'live')
 p.answers.hello=refused('forbidden');await assert.rejects(p.halo.launch('a'));await turn();assert.equal(p.halo.connection.state,'stopped');assert.ok(p.last.signal.aborted)})
test('401 and 403 stop it for good, by event, until start()',async()=>{for(const [route,a] of[['hello',refused('forbidden')],['hello',[401]],['hello',[403]],['events',refused('forbidden')]]){
 const p=await up({answers:{[route]:a}});assert.equal(p.halo.connection.state,'stopped');assert.equal(p.halo.connection.status,a[0])
 const n=p.sent.length;await p.pass(300000);p.hide(true);await p.pass(9000);p.hide(false);p.dispatchEvent(new Event('online'));await turn();assert.equal(p.sent.length,n)
 delete p.answers[route];p.halo.start();await turn();assert.equal(p.halo.connection.state,'live')}})
test('an older PC without Halo routes is off, another version is stopped',async()=>{
 let p=await up({answers:{hello:[404]}});await p.pass(99999);assert.equal(p.halo.connection.state,'off');assert.equal(p.sent.length,1)
 p=await up({answers:{hello:{version:2,boot:'x',topics:['media']}}});assert.equal(p.halo.connection.state,'stopped')})
test('reconnects with growing, jittered waits up to 30 s, then starts small again',async()=>{for(const rand of[0,1]){
 const p=await up({rand,answers:{hello:Error('down')}}),waits=[]
 for(let i=0;i<9;i++){assert.equal(p.halo.connection.state,'waiting');const t=[...p.timers.values()];assert.equal(t.length,1);waits.push(Math.round(t[0].ms));await p.pass(t[0].ms+1)}
 assert.deepEqual(waits,[500,1000,2000,4000,8000,16000,30000,30000,30000].map(n=>rand?n:n/2))
 delete p.answers.hello;await p.pass([...p.timers.values()][0].ms+1);assert.equal(p.halo.connection.state,'live')
 await p.pass(6000);p.last.line({topic:'beat'});await turn();p.last.end();await turn();assert.equal(Math.round([...p.timers.values()][0].ms),rand?500:250)}})
test('a stream that ends at once does not bring the short wait back',async()=>{const p=await up();for(let i=0;i<4;i++){p.last.end();await turn();const[t]=p.timers.values();assert.ok(t.ms>=499*2**i,t.ms);await p.pass(t.ms+1)}})
test('silence and nonsense on the line lead to a new connection',async()=>{const p=await up();await p.pass(14000);p.last.line({topic:'beat'});await p.pass(14000);assert.equal(p.streams.length,1)
 await p.pass(3000);assert.equal(p.streams.length,2);assert.ok(p.streams[0].signal.aborted);p.last.line('{nonsense\n');await turn();assert.equal(p.halo.connection.state,'waiting')})
test('after a reconnect the same values are no news, after a restart of the PC they are',async()=>{const p=await up(),v={topic:'workspaces',data:{active:1}}
 p.last.line(v);await turn();p.last.end();await p.pass(600);p.last.line(v);await turn();assert.equal(p.of('workspaces').length,1)
 p.boot='b2';p.last.end();await p.pass(1200);p.last.line(v);await turn();assert.equal(p.of('workspaces').length,2)})
test('a hidden page lets go after a moment and comes back at once',async()=>{const p=await up();p.hide(true);await p.pass(2000);p.hide(false);await p.pass(5000);assert.equal(p.streams.length,1)
 p.last.line({topic:'beat'});p.hide(true);await p.pass(3001);assert.ok(p.last.signal.aborted);assert.equal(p.halo.connection.state,'paused');await p.pass(300000);assert.equal(p.sent.length,2)
 p.hide(false);await turn();assert.equal(p.halo.connection.state,'live');assert.equal(p.streams.length,2)
 p.dispatchEvent(new Event('pagehide'));assert.ok(p.last.signal.aborted);p.dispatchEvent(new Event('pageshow'));await turn();assert.equal(p.streams.length,3)})
test('hidden while it waits: no attempts',async()=>{const p=await up({answers:{hello:Error('down')}});p.hide(true);await p.pass(100000);assert.ok(p.sent.length<=4);assert.equal(p.halo.connection.state,'paused')})
test('only chosen topics, and stop()',async()=>{const p=new Page();p.halo.start({topics:['media','nothing']});await turn();assert.deepEqual(p.sent[1].body,{topics:['media'],viewer:p.halo.viewer})
 p.halo.stop();assert.equal(p.halo.connection.state,'stopped');assert.ok(p.last.signal.aborted);await p.pass(60000);assert.equal(p.sent.length,2)})
test('gaze from the tracking module, null on loss, nothing of it in any request',async()=>{const p=await up(),g=new Gaze()
 for(const x of[.1,.5,.9])for(const y of[.1,.5,.9])g.add({x,y},Array(9).fill({x:x*.2,y:y*.1}))
 assert.ok(g.calibrate().ok);p.halo.gaze(g.update({x:.1,y:.05,confidence:1},100));let[e]=p.of('gaze')
 assert.deepEqual(Object.keys(e),['x','y']);assert.ok(Math.abs(e.x-400)<8&&Math.abs(e.y-200)<8,JSON.stringify(e))
 p.halo.gaze(g.update(null,2000));p.halo.gaze(null);assert.deepEqual(p.of('gaze').slice(1),[null])
 p.halo.gaze({x:.2,y:.2});await p.pass(600);assert.equal(p.of('gaze').at(-1),null) // the caller went quiet
 p.halo.gaze({x:.2,y:.2,confidence:.1});p.halo.gaze({x:NaN,y:0});assert.equal(p.of('gaze').at(-1),null);assert.equal(p.sent.length,2)})
;(async()=>{for(const[name,f]of tests){await f();console.log('ok',name)}console.log(tests.length+' passed')})().catch(e=>{console.error(e);process.exit(1)})
