"""Low light glow: a simulated dark room, camera and hand tracker. Run from senders with Playwright Chromium (CHROMIUM=path)."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

# The simulated camera shows a room of brightness `room` (0 to 255) that the glow itself brightens by `own`. The
# simulated tracker sees a hand only while `hand` is set and the glow is at least `need`, 200 ms late like a real one.
DRIVER = """
window.sim={room:15,own:30,need:.4,hand:true,t:0,move:0,noise:0,flicker:0,track:true,log:[]}
const pose=()=>{const m=Array.from({length:21},()=>({x:.5,y:.5,z:0}));m[0].y+=.16;m[5].x-=.04;m[17].x+=.04;m[20].y+=.15;m[4].x-=.05;m[8].x+=.05;return m}
window.setup=(o={})=>{halt=true;sim.t=performance.now();Object.assign(sim,o);const cam=$('cam'),pic=document.createElement('canvas');pic.width=64;pic.height=48;const c=pic.getContext('2d'),real=glowEye.drawImage
 Object.defineProperties(cam,{videoWidth:{value:640},videoHeight:{value:480},readyState:{value:4},currentTime:{get:()=>sim.track?sim.t/1000:0}})
 glowEye.drawImage=(from,...r)=>{if(from!==cam)throw Error('not the camera');sim.looks=(sim.looks||0)+1;const b=Math.min(255,sim.room+sim.own*glow.level)
  c.fillStyle=`rgb(${b},${b},${b})`;c.fillRect(0,0,64,48);if(sim.move){sim.at=((sim.at||0)+17)%40;c.fillStyle=`rgb(${b+sim.move},${b+sim.move},${b+sim.move})`;c.fillRect(sim.at,5,24,40)}
  real.call(glowEye,pic,...r)}
 finder={detectForVideo:()=>{const late=sim.log.findLast(a=>a.t<=sim.t-200)?.level||0,ok=sim.hand&&late>=sim.need&&!(sim.flicker&&(sim.n=(sim.n||0)+1)%sim.flicker===0);return{landmarks:ok?[pose()]:[],worldLandmarks:[],handedness:[[{score:.9,categoryName:'Left'}]]}}}
 wanted=true;stream={getTracks:()=>[],getVideoTracks:()=>[]};facing='user';handed=2}
window.hidePage=v=>{Object.defineProperty(document,'hidden',{value:v,configurable:true});document.dispatchEvent(new Event('visibilitychange'))}
// Runs the page's own per-frame work on a made-up clock and returns what the glow did
window.go=(ms,frame=33)=>{const r={top:0,low:1,ups:0,downs:0,fastUp:0,fastDown:0,pixel:0,paints:0,turns:0},from=sim.t;let dir=0,a=null;sim.looks=0
 for(const end=sim.t+ms;sim.t<end;){const was=glow.level,key=glow.drawn;sim.t+=frame;watch(sim.t);sim.log.push({t:sim.t,level:glow.level});if(sim.log.length>400)sim.log.shift()
  const d=glow.level-was;if(key!==glow.drawn){r.paints++
   const now=glowPic.hidden?null:glowPic.getContext('2d').getImageData(0,0,glowPic.width,glowPic.height).data,dt=.066 // the glow works every second frame
   if(a&&now&&a.length===now.length)for(let i=3;i<now.length;i+=4)r.pixel=Math.max(r.pixel,Math.abs(now[i]-a[i])/255/dt);a=now
   r[d>0?'fastUp':'fastDown']=Math.max(r[d>0?'fastUp':'fastDown'],Math.abs(d)/dt)}
  if(d){const n=Math.sign(d);if(dir&&n!==dir)r.turns++;dir=n;r[d>0?'ups':'downs']++}
  r.top=Math.max(r.top,glow.level);r.low=Math.min(r.low,glow.level)}
 return{...r,looks:sim.looks/(sim.t-from)*1000,end:glow.level,mode:glow.mode,seen:glow.share>.85,shown:!glowPic.hidden}}
window.poke=f=>eval(f);window.glowPicture=()=>glowPic
"""
INIT = "window.halt=false;const raf=requestAnimationFrame.bind(window);window.requestAnimationFrame=f=>halt?0:raf(f);Element.prototype.requestFullscreen=undefined"
source = Path("room/index.html").read_text()
html = source.replace("function watch(now){", DRIVER + "\nfunction watch(now){", 1)
SHOTS = os.getenv("SHOTS")

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"), args=["--use-fake-ui-for-media-stream"])
    errors = []

    def fresh(size=(844, 390), body=html, calm=False, **sim):
        page = browser.new_context(viewport={"width": size[0], "height": size[1]}, has_touch=True, service_workers="block",
                                   reduced_motion="reduce" if calm else "no-preference").new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/*", lambda r: r.fulfill(content_type="text/html", body=body) if r.request.url == "http://127.0.0.1/" else r.fulfill(status=404))
        page.add_init_script(INIT)
        page.goto("http://127.0.0.1/")
        page.evaluate("o=>setup(o)", sim)
        return page

    def go(page, seconds, **sim):
        return page.evaluate("([ms,o])=>{Object.assign(sim,o);return go(ms)}", [seconds * 1000, sim])

    # never without need
    page = fresh(room=130, hand=False)
    got = go(page, 30)
    assert got["top"] == 0 and not got["shown"] and got["paints"] <= 1 and 2 <= got["looks"] <= 4, got
    page = fresh(need=0)
    got = go(page, 60)
    assert got["top"] == 0 and not got["shown"], got
    print("bright room, and a dark one with a hand already seen: no glow")

    # rises until a hand is seen, stops, then finds the least that works
    for need in (.15, .4, .8):
        page = fresh(need=need)
        waited = go(page, 1.4)
        assert waited["top"] == 0, waited
        rise = go(page, 1.4 + need / .2 + .8)
        assert rise["seen"] and need <= rise["top"] < need + .15 and not rise["downs"], (need, rise)
        first = go(page, 60)
        calm = go(page, 60)
        print(f"hand needs {need}: rose to {rise['top']:.2f}, settled at {calm['end']:.2f}, {calm['turns']} turns in the next minute")
        assert first["seen"] and need <= calm["end"] <= need + .07 and calm["turns"] <= 3 and calm["top"] <= need + .1, (first, calm)
        assert max(g["fastUp"] for g in (rise, first, calm)) <= .21 and max(g["fastDown"] for g in (rise, first, calm)) <= .11
        later = go(page, 240)
        assert later["turns"] <= 6 and later["seen"], later
    # an unsteady tracker does not make it flicker
    page = fresh(need=.4, flicker=9)
    go(page, 30)
    got = go(page, 60)
    assert got["turns"] <= 4 and .4 <= got["low"] + .07 and got["top"] < .6, got

    # its own light is not a bright room, even when it is strong
    page = fresh(need=.6, own=160)
    go(page, 60)
    got = go(page, 60)
    assert got["seen"] and got["end"] >= .6 and got["turns"] <= 4, got
    page = fresh(hand=False, own=230)
    go(page, 90)
    got = go(page, 60)
    assert got["turns"] <= 4, got

    # a hand lowered, then nobody, then somebody again
    page = fresh(need=.4)
    go(page, 25)
    lost = go(page, 1, hand=False)
    assert lost["end"] > .35 and not lost["ups"], lost
    away = go(page, 20)
    assert away["top"] < .75 and away["end"] <= .13 and away["mode"] == "idle", away
    still = go(page, 60)
    assert still["top"] <= .13 and still["paints"] == 0, still
    back = go(page, 8, hand=True, move=40)
    assert back["seen"] and .4 <= back["end"] < .56, back
    # nobody at all: full for some seconds, then faint, and longer pauses between tries
    page = fresh(hand=False)
    got = go(page, 14)
    assert got["top"] == 1 and got["end"] < .95, got
    got = go(page, 60)
    assert got["end"] <= .13 and got["mode"] == "idle", got
    # the lamp goes on: gone, without coming back
    page = fresh(need=.4)
    go(page, 15)
    got = go(page, 10, room=140, need=0)
    assert got["end"] == 0 and not got["ups"] and go(page, 20)["top"] == 0, got
    print("lowered, idle, return and lamp on passed")

    # everything that has to clear it
    ends = {
        "back camera": ("facing='environment'", "facing='user'"),
        "lock button": ("firm=true", "firm=false"),
        "hide everything": ("setShade(true)", "setShade(false)"),
        "hidden page": ("hidePage(true)", "hidePage(false)"),
        "switched off": ("[...document.querySelectorAll('#gestures label')].find(l=>l.textContent.includes('Low light glow')).click()",) * 2,
        "hands off": ("wanted=false", "wanted=true"),
        "camera off": ("window.kept=stream;stream=null", "stream=window.kept"),
        "camera stalled": ("sim.track=false", "sim.track=true"),
    }
    for name, (off, on) in ends.items():
        page = fresh(need=.7)
        assert go(page, 7)["end"] > .6
        page.evaluate("f=>poke(f)", off)
        if name in ("hidden page",):
            assert page.evaluate("poke('glow.level')") == 0, name
        got = go(page, 3)
        assert got["end"] == 0 and not got["shown"] and not page.evaluate("poke('stage.classList.contains(\"glowing\")')"), (name, got)
        assert name in ("hide everything",) or got["fastDown"] <= 1.01, (name, got)
        page.evaluate("f=>poke(f)", on)
        if name == "hidden page":
            page.wait_for_function("poke('!recovering')", polling=50, timeout=5000)
        again = go(page, 8)
        assert again["end"] > .6, (name, again)
    page = fresh(body=html.replace("<script>", "<script>window.spliceWatch=true</script><script>", 1), hand=False)
    got = go(page, 20)
    assert got["top"] == 0 and page.locator("#glow").is_hidden(), got
    print("cleared by:", ", ".join(ends), "and the friends view")

    # how fast any point on the glass changes, also with reduced motion, where nothing may grow
    for calm in (False, True):
        page = fresh(hand=False, calm=calm)
        got = go(page, 25)
        print(f"reduced motion {calm}: level at most {got['fastUp']:.2f}/s up, {got['fastDown']:.2f}/s down, any point {got['pixel']:.2f}/s")
        assert got["top"] == 1 and got["pixel"] <= (.12 if calm else .85) and got["fastUp"] <= (.11 if calm else .21), got
        assert got["paints"] < 25 * 17

    # looks: the middle stays clear, taps reach what is below, and white icons keep their contrast
    for size in ((844, 390), (390, 844)):
        for tone in ("dark", "bright"):
            page = fresh(size)
            page.evaluate("""tone=>poke(`window.spliceControl='s';stage.classList.add('real');openOne(0);{const c=S[0].g.canvas,g=S[0].g,l='${tone}'==='bright';g.setTransform(1,0,0,1,0,0);g.fillStyle=l?'#fff':'#10141c';g.fillRect(0,0,c.width,c.height);g.fillStyle=l?'#223':'#cde';g.font='22px sans-serif';for(let i=0;i<9;i++)g.fillText('The PC picture, line '+i+' of some text to read',30,40+i*34);S[0].live=c}
             $('dock').hidden=false;$('tip').hidden=true;for(const x of[.12,.5]){const m=pose();for(const q of m){q.x+=x-.5}drawn.push({pt:m.map(q=>[q.x*room.clientWidth,q.y*room.clientHeight]),at:[x*room.clientWidth,room.clientHeight/2],on:true})}trace();paint()`)""", tone)
            for level in (.12, .5, 1):
                page.evaluate("l=>poke('glowPaint('+l+');trace()')", level)
                page.wait_for_timeout(120)
                if SHOTS:
                    page.screenshot(path=f"{SHOTS}/{size[0]}-{tone}-{int(level * 100)}.png")
                got = page.evaluate("""()=>{const c=glowPicture(),g=c.getContext('2d'),a=(x,y)=>g.getImageData(Math.floor(x*c.width),Math.floor(y*c.height),1,1).data[3]
                 const under=[];for(let x=5;x<innerWidth;x+=40)for(let y=5;y<innerHeight;y+=40)under.push(document.elementFromPoint(x,y)?.id)
                 return{middle:Math.max(a(.5,.5),a(.3,.3),a(.7,.7),a(.3,.7)),edge:a(0,.5),under:under.includes('glow')}}""")
                assert got["middle"] == 0 and got["edge"] > 0 and not got["under"], (size, level, got)
            # an icon's ground is measured at the maximum: hide the icons and read the darkest contrast to white
            boxes = page.evaluate("()=>[...document.querySelectorAll('#stage button')].filter(b=>b.checkVisibility()&&b.getAttribute('aria-pressed')!=='true'&&b.closest('#modes,#tools,#zoom,#lock,#flip,#apps,#zfit')).map(b=>{const r=(b.id==='apps'?b.firstChild:b).getBoundingClientRect();b.querySelectorAll('svg *').forEach(e=>e.style.visibility='hidden');return[b.id,r.x+r.width/2,r.y+r.height/2]})")
            assert boxes
            from PIL import Image
            import io
            page.wait_for_timeout(250)
            shot = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
            for name, x, y in boxes:
                lin = [(v / 255 / 12.92 if v < 11 else ((v / 255 + .055) / 1.055) ** 2.4) for v in shot.getpixel((int(x), int(y)))]
                ratio = 1.05 / (.2126 * lin[0] + .7152 * lin[1] + .0722 * lin[2] + .05)
                print(size, tone, name, f"white icon {ratio:.1f} to 1")
                assert ratio >= 3, (size, tone, name, ratio)
    # in the room the × of a screen lies under the glow: it keeps a clear spot, and only while it shows
    page = fresh()
    spot = """()=>poke(`glowPaint(1);{const b=S[1].x.getBoundingClientRect(),o=room.getBoundingClientRect(),c=glowPic;c.getContext('2d').getImageData(Math.floor((b.x+b.width/2-o.x)/o.width*c.width),Math.floor((b.y+b.height/2-o.y)/o.height*c.height),1,1).data[3]}`)"""
    page.evaluate("poke(\"$('full').click()\")")
    page.wait_for_timeout(200)
    covered = page.evaluate(spot)
    page.evaluate("poke('showX(S[1])')")
    assert covered > 60 and page.evaluate(spot) == 0, covered
    assert page.evaluate("+getComputedStyle(glowPicture()).zIndex") < 9

    # and once in real time: a real video stream of a dark canvas through the page's own camera button and frame loop
    live = html.replace("window.setup=", "window.real=()=>{finder={detectForVideo:()=>({landmarks:glow.level>=.3?[pose()]:[],handedness:[]})};wanted=true};window.setup=", 1)
    page = browser.new_context(viewport={"width": 844, "height": 390}, service_workers="block").new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/*", lambda r: r.fulfill(content_type="text/html", body=live) if r.request.url == "http://127.0.0.1/" else r.fulfill(status=404))
    page.add_init_script("window.halt=false;navigator.mediaDevices.getUserMedia=async()=>{const c=document.createElement('canvas');c.width=320;c.height=240;const g=c.getContext('2d');let n=0;setInterval(()=>{g.fillStyle=n++%2?'#0c0c0c':'#0e0e0e';g.fillRect(0,0,320,240)},50);return c.captureStream(20)}")
    page.goto("http://127.0.0.1/")
    page.evaluate("poke(\"camOn('user')\")")
    page.evaluate("real()")
    page.wait_for_function("poke('glow.mode')==='held'", timeout=12000)
    level = page.evaluate("poke('glow.level')")
    assert .3 <= level < .5, level
    print(f"real video stream: held at {level:.2f}")
    assert not errors, errors
    browser.close()
print("Low light glow passed")
