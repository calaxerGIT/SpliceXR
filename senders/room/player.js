// Runs next to YouTube's own player, in a frame with an address of its own, so that YouTube's script cannot reach
// the phone page. It passes on a few fixed orders from that page, and tells it how the video is doing.
// The player itself is left as YouTube makes it: its own buttons, its branding, its ads.
{
const home=document.body.dataset.page,tell=m=>parent.postMessage(m,home)
const ID=/^[A-Za-z0-9_-]{11}$/
let player=null,ready=false,next=null,wait=null
function create(){
 const v=next;next=null
 player=new YT.Player('player',{width:'100%',height:'100%',videoId:v.id,
  playerVars:{autoplay:1,mute:v.mute?1:0,playsinline:1,start:v.at||0,origin:location.origin},
  events:{
   onReady(){ready=true;if(next)load(next);tell({is:'ready'})},
   onStateChange(){report()},
   onAutoplayBlocked(){tell({is:'blocked'})},
   onError(e){tell({is:'error',code:Number(e.data)||0})}}})}
function load(v){
 next=null;v.mute?player.mute():player.unMute()
 player.loadVideoById({videoId:v.id,startSeconds:v.at||0})}
function report(){
 if(!ready)return
 tell({is:'now',state:player.getPlayerState(),at:player.getCurrentTime()||0,length:player.getDuration()||0,muted:!!player.isMuted()})}
const orders={
 play(){player.playVideo()},pause(){player.pauseVideo()},mute(){player.mute()},
 unmute(){player.unMute()},
 seek(m){if(Number.isFinite(m.to)&&m.to>=0)player.seekTo(m.to,true)}}
addEventListener('message',e=>{
 if(e.source!==parent||e.origin!==home||!e.data)return
 const m=e.data
 if(m.do==='load'){
  if(!ID.test(m.id))return
  next={id:m.id,at:Number.isInteger(m.at)&&m.at>0?m.at:0,mute:!!m.mute}
  if(ready)load(next);else if(!player&&window.YT?.Player)create()
 }else if(ready&&Object.hasOwn(orders,m.do)){orders[m.do](m);report()}})
window.onYouTubeIframeAPIReady=()=>{clearTimeout(wait);if(next&&!player)create()}
const script=document.createElement('script');script.src='https://www.youtube.com/iframe_api'
script.onerror=()=>tell({is:'missing'});document.head.append(script)
wait=setTimeout(()=>tell({is:'missing'}),12000)
setInterval(report,250)
tell({is:'here'})
}
