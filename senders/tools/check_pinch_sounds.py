"""Which sound a pinch makes, and when there must be none. Run from senders with Playwright Chromium (CHROMIUM=path)."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

# Hands move in real time here, because the sounds do too.
DRIVER = """
window.play=async name=>{window.spliceControl='s';window.spliceApps=true;handed=2;active=true;facing='user'
 Object.defineProperties($('cam'),{videoWidth:{value:852},videoHeight:{value:393}})
 const hand=(x,c,side)=>{const m=Array.from({length:21},()=>({x:1-x/852,y:.5,z:0}));m[0].y+=.16;m[5].x-=.04;m[17].x+=.04;m[20].y+=.15;const g=c?.005:.04;m[4].x-=g;m[8].x+=g;if(side)m.side={score:.9,categoryName:side};return m}
 const step=async(ms,...h)=>{const end=performance.now()+ms;do{readHands(h.map(a=>hand(...a)),performance.now());await new Promise(f=>setTimeout(f,30))}while(performance.now()<end)}
 openOne(0);S[cur].live=S[cur].g.canvas
 await step(500,[426,false]);NOTES.length=0
 if(name==='shade'){await step(600,[426,true]);setShade(true);await step(500,[426,true])}
 else if(name==='hold'){await step(1200,[426,true]);await step(150,[426,false])}
 else if(name==='let go'){await step(750,[426,true]);await step(150,[426,false])}
 else if(name==='lost'){await step(650,[426,true]);await step(400)}
 else if(name==='moved'){await step(650,[426,true]);await step(200,[446,true]);await step(100,[446,false])}
 else if(name==='drag'){await step(265,[426,true]);for(let i=0;i<10;i++)await step(1,[426+i*14,true]);await step(100,[552,false])}
 else if(name.startsWith('right click')){ // a left pinch, held until its ring is well filled, and a right one
  const l=c=>[300,c,'Left'],r=(c,x=560)=>[x,c,'Right']
  await step(400,l(false),r(false));NOTES.length=0;await step(name.endsWith('early')?400:650,l(true),r(false))
  if(name.endsWith('held too long'))await step(400,l(true),r(true))
  else if(name.endsWith('zoom'))for(let i=0;i<6;i++)await step(1,[300-i*14,true,'Left'],r(true,560+i*14))
  else await step(120,l(true),r(true))
  await step(150,l(true),r(false));await step(150,l(false),r(false))}
 else if(name==='open hand')await step(600,[426,false])
 else{await step(120,[426,true]);await step(150,[426,false])}
 await new Promise(f=>setTimeout(f,150));return{notes:NOTES.map(n=>n[0]),most:MOST,type:navigator.audioSession.type,contexts:CONTEXTS,state:ears?.state??null}}
"""
AUDIO = """window.NOTES=[];window.CONTEXTS=0;window.MOST=0;let on=0
Object.defineProperty(navigator,'audioSession',{value:{type:'auto'}})
const A=AudioContext;window.AudioContext=class extends A{constructor(...a){super(...a);CONTEXTS++}}
const f=AudioParam.prototype.setValueAtTime;AudioParam.prototype.setValueAtTime=function(v,t){this.first??=v;return f.call(this,v,t)}
const s=OscillatorNode.prototype.start;OscillatorNode.prototype.start=function(t){NOTES.push([this.frequency.first,t]);MOST=Math.max(MOST,++on);this.addEventListener('ended',()=>on--);return s.call(this,t)}"""
CLICK, STEPS, DONE, CANCEL = 1500, [620, 740, 880, 1050], 1250, 520
WANT = {"tap": [CLICK], "hold": STEPS+[DONE], "let go": STEPS[:3]+[CANCEL], "lost": STEPS[:2]+[CANCEL], "moved": STEPS[:2]+[CANCEL, CLICK],  # the ring is lost, and letting go still clicks
        "right click": STEPS[:2]+[DONE], "right click early": STEPS[:1]+[DONE], "right click held too long": STEPS[:2]+[CANCEL], "right click, then zoom": STEPS[:2]+[CANCEL],
        "drag": [], "open hand": [], "shade": STEPS[:2], "switch off": [], "no finger yet": []}
html = Path("room/index.html").read_text().replace("function watch(now){", DRIVER + "\nfunction watch(now){", 1)
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"), args=["--autoplay-policy=user-gesture-required"])
    for name, want in WANT.items():
        page = browser.new_context(viewport={"width": 852, "height": 393}, has_touch=True, service_workers="block").new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.add_init_script(AUDIO)
        if name == "switch off":
            page.add_init_script("localStorage.setItem('splice-gestures','{\"ticks\":false}')")
        page.route("**/*", lambda r: r.fulfill(content_type="text/html", body=html) if r.request.url == "http://127.0.0.1/"
                   else r.fulfill(json={}) if r.request.url.endswith("/mouse") else r.fulfill(status=404))
        page.goto("http://127.0.0.1/")
        if name != "no finger yet":
            page.touchscreen.tap(150, 20)
            page.wait_for_timeout(300)
        got = page.evaluate("n=>play(n)", name)
        print(name, got)
        assert not errors, errors
        assert got["notes"] == want, (name, got, want)
        silent = name in ("switch off", "no finger yet")
        assert got["most"] <= 2 and got["contexts"] == (0 if silent else 1) and got["type"] == ("auto" if silent else "ambient"), got
        page.close()
    browser.close()
print("Pinch sounds passed")
