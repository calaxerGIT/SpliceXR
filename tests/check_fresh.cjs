// Run the page's real response checks without a camera, server or decoder.
const assert=require('node:assert/strict')
const html=require('node:fs').readFileSync(__dirname+'/../senders/room/index.html','utf8')
const code=html.slice(html.indexOf('const lanes='),html.indexOf('if(REAL){',html.indexOf('const lanes=')))
const {taken,anew,follow,s}=Function(`
 const s={},S=[s],cur=0,document={hidden:false},sky=null,shade=false,light=false,solo=false
 const createImageBitmap=async()=>({close(){}})
 const fetch=async()=>{s.gone=true;return new Response('simulated')}
 const frame=()=>{},setTimeout=f=>{queueMicrotask(f);return 1}
 ${code}
 return {taken,anew,follow,s}
`)()
;(async()=>{
 await follow(s,0)
 assert.notEqual(s.flow,false)
 s.gone=false
 for(const [num,fresh] of [[42,true],[null,false],[42,false],[42,false],[43,true]]){
  anew(s)
  const res=new Response('jpeg',{headers:num?{Frame:String(num)}:{}})
  assert(await taken(s,res,s.vid))
  assert.equal(s.fresh,fresh)
 }
 console.log('Simulated startup and preview/full freshness passed')
})().catch(e=>{console.error(e);process.exitCode=1})

// Mock canvas operations while executing the merged viewer's real drawing functions.
function section(start,end){
 const a=html.indexOf(start),b=html.indexOf(end,a)
 assert(a>=0&&b>a)
 return html.slice(a,b)
}
Function('assert',`
 const copies=[],big={style:{},getContext:()=>({drawImage:p=>copies.push(['solo',p.id])})}
 const g={canvas:{},setTransform(){},drawImage:p=>copies.push(['room',p.id])}
 const S=[{g,e:{style:{}}}],cur=0,room={clientWidth:852,clientHeight:393}
 let solo=true,sz=1,sx=0,sy=0,shade=false,bare=true,fit=false
 const stage={classList:{toggle(){}}}
 function typebox(){}
 ${section('function drawRoomFrame','function typebox')}
 ${section('function sharp()', 'function under()')}
 ${section('let painted=', 'const local=')}
 const pic=id=>({id,width:1280,height:720,close(){}})
 frame(S[0],pic(1))
 sz=2;paint()
 frame(S[0],pic(2))
 assert.deepEqual(copies,[['solo',1],['solo',2]])
 solo=false;sharp();sharp()
 assert.deepEqual(copies,[['solo',1],['solo',2],['room',2]])
`)(assert)
console.log('Solo, zoom and room restore passed')
