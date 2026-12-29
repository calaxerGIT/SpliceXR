"""Cover to hide: made-up camera pictures go through the page's own detection. Run from senders with Playwright
Chromium (CHROMIUM=path). The pictures copy what a phone camera does: automatic exposure, noise, a rolling shutter."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

DRIVER = """
window.film=(name,fps,seed,off)=>{
 const old=$('cam'),v=document.createElement('canvas');v.id='cam';v.width=320;v.height=240;old.replaceWith(v);v.className=old.className
 const time={now:0};Object.defineProperties(v,{readyState:{get:()=>2},videoWidth:{get:()=>v.width},videoHeight:{get:()=>v.height},currentTime:{get:()=>time.now}})
 const track={muted:false,stop(){}},feed=()=>({getVideoTracks:()=>[track],getTracks:()=>[track]})
 stream=feed();facing='user';wanted=true;finder={detectForVideo:()=>({landmarks:[]})}
 gestureSet.set('cover',!off)
 const g=v.getContext('2d',{willReadFrequently:true}),W=320,H=240,rnd=()=>(seed=seed*16807%2147483647)/2147483647
 // The room in linear light: a wall, a window, a shelf, a lamp, a face. Each has its own share of two lamps and the phone's own glow.
 const things=[[0,0,320,240,.25,.2,.002],[20,20,80,90,.9,.5,.001],[210,10,90,60,.5,.9,.001],[215,90,80,120,.08,.1,.001],[110,60,95,130,.5,.42,.05],[125,100,20,10,.06,.05,.004],[170,100,20,10,.06,.05,.004],[0,190,110,50,.12,.05,.002],[60,140,30,40,.7,.3,.003]]
 for(const o of things){o[4]*=.6+.8*rnd();o[5]*=.6+.8*rnd()}
 const angle=(rnd()<.5?-1:1)*(15+60*rnd())*Math.PI/180 // the hand comes in slanted
 let t=1000,gain=null,shown=null,most=0,hidAt=0
 // s: lampA, lampB, glow, cover 0..1 (how far the edge of the hand has come), leak (red light through skin), hand (light on the hand), ae (exposure speed), wobble
 function frame(s){
  const amount=(o,q)=>o[4]*q.a+o[5]*q.b+o[6]*q.glow,light=o=>amount(o,s)
  let mean=things.reduce((n,o)=>n+light(o)*o[2]*o[3],0)/things.reduce((n,o)=>n+o[2]*o[3],0)
  const edge=s.cover*1.3-.15,c=Math.max(0,Math.min(1,edge));mean=mean*(1-c)+s.hand*c+s.leak*.35*c
  const want=Math.min(s.most||60,.2/Math.max(1e-4,mean));gain=gain===null?want:gain*Math.exp(Math.log(want/gain)*Math.min(1,s.ae/fps));const e=gain*(s.wobble||1)
  const tone=x=>255*Math.pow(Math.max(0,Math.min(1,x*e)),1/2.2),grey=x=>{const n=tone(x);return `rgb(${n},${n*.96},${n*.9})`}
  for(const o of things){g.fillStyle=grey(light(o));g.fillRect(o[0]+(s.dx||0),o[1],o[2],o[3])}
  if(s.split!==undefined)for(const o of things){const y=Math.max(o[1],s.split);if(o[1]+o[3]>y){g.fillStyle=grey(amount(o,s.next));g.fillRect(o[0],y,o[2],o[1]+o[3]-y)}}
  if(s.cover>0){const L=W*Math.abs(Math.cos(angle))+H*Math.abs(Math.sin(angle)),x=edge*L,blur=s.cover>=1?0:35,skin=(k)=>{const r=tone(s.hand*k+s.leak*k),q=tone(s.hand*.65*k+s.leak*.012*k),b=tone(s.hand*.5*k+s.leak*.008*k);return `${r},${q},${b}`}
   g.save();g.translate(W/2,H/2);g.rotate(angle);g.translate(-L/2,-L/2)
   const f=g.createLinearGradient(0,0,Math.max(1,x+blur),0);f.addColorStop(0,`rgba(${skin(1)},1)`);f.addColorStop(Math.max(0,Math.min(1,(x-blur)/Math.max(1,x+blur))),`rgba(${skin(.8)},1)`);f.addColorStop(1,`rgba(${skin(.7)},${s.cover>=1?1:0})`);g.fillStyle=f;g.fillRect(0,0,Math.max(0,x+blur),L);g.restore()}
  // sensor noise grows with the gain
  const im=g.getImageData(0,0,W,H),n=s.noise||Math.min(26,1.5+gain*.35);for(let i=0;i<im.data.length;i+=4){const z=(rnd()+rnd()-1)*n;im.data[i]+=z;im.data[i+1]+=z;im.data[i+2]+=z}g.putImageData(im,0,0)
  time.now+=1/fps;t+=1000/fps;watch(t);if(veil&&!veil.hidden)most=Math.max(most,parseInt(veil.lastChild.style.width)/180);if(shade&&!hidAt)hidAt=t}
 const day={a:1,b:.6,glow:1,cover:0,leak:0,hand:.03,ae:2.5},eve={...day,a:.03,b:.02,hand:.0008,most:5,noise:12},black={...day,a:0,b:0,hand:.0002}
 const run=(ms,s)=>{const n=Math.round(ms*fps/1000);for(let i=1;i<=n;i++)frame(typeof s==='function'?s(i/n):s)}
 const slide=(s,ms,from=0,to=1)=>run(ms,k=>({...s,cover:from+(to-from)*k})),put=s=>({...s,cover:1})
 const glow={...day,leak:.5,hand:.02},say=x=>({hid:shade,most,after:hidAt&&Math.round(hidAt),...x})
 if(name.startsWith('cover')){
  const s={'cover bright':day,'cover dim':eve,'cover red glow':glow}[name];run(3000,s);slide(s,220);const from=t;run(1000,put(s));const early=shade;run(700,put(s));return say({early,took:hidAt-from})}
 if(name==='quick cover'){run(3000,day);slide(day,140);run(1700,put(day))}
 if(name==='uncover in time'){run(3000,day);slide(day,220);run(800,put(day));const peak=most;slide(day,200,1,0);run(2500,day);return say({peak,left:veil&&!veil.hidden})}
 if(name==='dark room')run(6000,black)
 if(name==='dark room, covered'){run(4000,{...black,glow:.1});slide({...black,glow:.1},220);run(2500,put({...black,glow:.1}))}
 if(name.startsWith('light off')){const end=name.includes('pitch')?{...black,glow:0}:black
  for(let n=0;n<1;n++){run(3000,day);if(name.includes('rolling'))frame({...day,split:60+rnd()*120,next:end})
   if(name.includes('fading'))run(350,k=>({...day,a:(1-k),b:.6*(1-k),glow:end.glow}))
   if(name.includes('one by one')){run(60+250*rnd(),{...day,a:0});run(150*rnd(),{...day,a:0,b:.3})}
   run(4000,end)}}
 if(name==='light on'){run(3000,black);run(3000,day)}
 if(name==='lamp off'){run(3000,day);run(4000,{...day,a:0})}
 if(name==='slow dimming'){run(3000,day);run(3000,k=>({...day,a:(1-k),b:.6*(1-k),glow:0}));run(2500,{...black,glow:0})}
 if(name.startsWith('face down')){run(3000,day);slide(day,+name.split(' ')[2]);run(3000,put({...day,hand:.0002}))}
 if(name==='hand passing')for(let i=0;i<4;i++){run(2600,day);slide(day,180);run(250,put(day));slide(day,180,1,0)}
 if(name==='hand near')for(let i=0;i<4;i++){run(2600,day);slide(day,300,0,.7);run(1500,{...day,cover:.7});slide(day,300,.7,0)}
 if(name==='exposure hunting'){run(3000,day);run(5000,k=>({...day,wobble:2**(3*Math.sin(k*40))}))}
 if(name==='exposure jump'){run(3000,day);run(1500,{...day,wobble:.004});run(2000,day)}
 if(name==='starting'){run(700,{...day,wobble:.002});run(600,k=>({...day,wobble:.002+k}));run(3000,day)}
 if(name==='starting covered'){run(4000,put(day))}
 if(name==='switching'){run(3000,day);stream=feed();run(3000,{...black,glow:0})}
 if(name==='stopping'){run(3000,day);slide(day,220);run(300,put(day));track.muted=true;run(2500,put(day));return say({left:!!veil&&!veil.hidden})}
 if(name==='frozen'){run(3000,day);slide(day,220);run(300,put(day));for(let i=0;i<60;i++)watch(t+=33)}
 if(name==='away'){run(3000,day);t+=30000;run(3000,put(day))}
 if(name==='back camera'){facing='environment';run(3000,day);slide(day,220);run(2000,put(day))}
 if(name==='hands off'){wanted=false;run(3000,day);slide(day,220);run(2000,put(day))}
 if(name==='touch only'){firm=true;run(3000,day);slide(day,220);run(2000,put(day))}
 if(name==='stays hidden'){run(3000,day);slide(day,220);run(1700,put(day));const a=shade;run(500,put(day));slide(day,220,1,0);run(3000,day);const b=shade;$('unshade').click();const c=shade;run(4000,day);return say({a,b,c,d:shade})}
 if(name==='tap while covered'){run(3000,day);slide(day,220);run(1700,put(day));const a=shade;$('unshade').click();run(4000,put(day));return say({a,d:shade})}
 if(name==='shot'){run(3000,day);slide(day,220);run(850,put(day));document.getElementById('cam').replaceWith(old);can=()=>true;veiled(.7);wanted=false;coverFrame=()=>{}}
 if(name==='cost'){run(500,day);const a=performance.now();for(let i=0;i<200;i++)lookAt(v,i);return {ms:(performance.now()-a)/200}}
 return say({made:!!tiny})
}
"""
FIRES = ["cover bright", "cover dim", "cover red glow", "quick cover"]
NEVER = ["uncover in time", "dark room", "dark room, covered", "light off", "light off rolling", "light off pitch", "light off pitch rolling",
         "light off pitch fading", "light off pitch one by one", "light on", "lamp off", "slow dimming", "face down 2000", "face down 2500",
         "face down 3000", "face down 4000", "hand passing", "hand near", "exposure hunting", "exposure jump", "starting",
         "starting covered", "switching", "stopping", "frozen", "away", "back camera", "hands off", "touch only"]
html = Path("room/index.html").read_text().replace("function watch(now){", DRIVER + "\nfunction watch(now){", 1)
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    context = browser.new_context(viewport={"width": 852, "height": 393}, service_workers="block")
    bad = []

    def film(name, fps=30, seed=11, off=False, shot=None):
        page = context.new_page()
        errors, sent = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))

        def answer(route):
            if route.request.url == "http://127.0.0.1/":
                return route.fulfill(content_type="text/html", body=html)
            if route.request.method != "GET":
                sent.append(route.request.url)
            route.fulfill(status=404)
        page.route("**/*", answer)
        page.goto("http://127.0.0.1/")
        got = page.evaluate("a=>film(...a)", [name, fps, seed, off])
        kept = page.evaluate("JSON.stringify([{...localStorage},{...sessionStorage}])")
        if shot:
            page.screenshot(path=shot)
        assert not errors, errors
        assert not sent and len(kept) < 300, (sent, kept)
        page.close()
        return got

    for fps in (30, 15):
        for seed in (11, 97, 4242, 5150, 77777):
            for name in FIRES + NEVER:
                got = film(name, fps, seed)
                good = got["hid"] == (name in FIRES) and not got.get("early") and not got.get("left") and (name != "uncover in time" or got["peak"] > .4)
                if seed == 11 or not good:
                    print("ok  " if good else "BAD ", fps, seed, name, {k: v for k, v in got.items() if k not in ("made", "after")})
                bad += [] if good else [(fps, seed, name)]
    got = film("stays hidden")
    assert [got[k] for k in "abcd"] == [True, True, False, False], got
    got = film("tap while covered")
    assert got["a"] and not got["d"], got
    got = film("quick cover", off=True)
    assert not got["hid"] and not got["made"] and not got["most"], "it looked at the camera while switched off"
    film("shot", shot=os.getenv("SHOT", "/tmp/cover.png"))
    print("one look takes", round(film("cost")["ms"], 2), "ms here")
    browser.close()
assert not bad, bad
print("Cover to hide passed")
