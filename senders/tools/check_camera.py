"""The camera page against the real phone server and Room, with a made-up camera, made-up hands and a fake mouse.
Run from senders with Playwright Chromium (CHROMIUM=path). SHOTS=folder saves pictures. NEWER=path/to/index.html also tries
the hand code of another version of the phone page. This is not an iPhone and not a TV."""
import base64
import json
import math
import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import phone  # noqa: E402
from server import Desk  # noqa: E402
from splicesend.tv import SHARED, TV  # noqa: E402
from splicesend.tvroom import Room, STAGE, fitted  # noqa: E402

ROOM, LOGIN, SHOTS = Path(phone.ROOM), "me@example.com", os.environ.get("SHOTS")
# A camera made of canvases. The front one sees a room, the back one the TV. The tracker knows only what is in the piece it is given,
# and misses hands that are small in it, like the real one.
FAKE = """
const S=window.sim={hands:[],shift:[0,0],light:1,person:0,markers:false,at:[0,0,-1600],pieces:[],streams:[],card:null,noise:.15}
const inch=55,W=inch*25.4*16/Math.hypot(16,9),H=W*9/16,F=1500
S.see=p=>{const n=Math.hypot(...S.at),z=S.at.map(v=>-v/n),k=Math.hypot(z[0],z[2]),x=[z[2]/k,0,-z[0]/k],y=[z[1]*x[2]-z[2]*x[1],z[2]*x[0]-z[0]*x[2],z[0]*x[1]-z[1]*x[0]],d=p.map((v,i)=>v-S.at[i]),dot=a=>a[0]*d[0]+a[1]*d[1]+a[2]*d[2];return[960+F*dot(x)/dot(z),720+F*dot(y)/dot(z)]}
S.tv=(u,v)=>S.see([(u-.5)*W,(v-.5)*H,0])
S.corners=()=>[[-1,-1],[1,-1],[1,1],[-1,1]].map(([a,b])=>S.see([40+a*42.8,20+b*26.99,0]))
function front(g){let r=7;const rnd=()=>(r=(r*16807)%2147483647)/2147483647;g.fillStyle='#777';g.fillRect(0,0,1280,960);g.save();g.translate(...S.shift);for(let i=0;i<120;i++){g.fillStyle=`rgb(${rnd()*230|0},${rnd()*230|0},${rnd()*230|0})`;g.fillRect(rnd()*1500-100,rnd()*1100-80,30+rnd()*200,30+rnd()*160)}g.restore()
 if(S.person){g.fillStyle='#864';g.beginPath();g.ellipse(S.person,800,150,400,0,0,7);g.fill()}if(S.light<1){g.fillStyle=`rgba(0,0,0,${1-S.light})`;g.fillRect(0,0,1280,960)}}
function back(g){const path=q=>{g.beginPath();q.forEach((p,i)=>i?g.lineTo(...p):g.moveTo(...p));g.closePath();g.fill()};g.fillStyle='#8a8378';g.fillRect(0,0,1920,1440);g.fillStyle='#0a0a0c';path([S.tv(0,0),S.tv(1,0),S.tv(1,1),S.tv(0,1)])
 if(S.markers)['#ff0000','#00ff00','#0000ff','#ffff00'].forEach((c,i)=>{g.fillStyle=c;const[u,v]=[[.1,.1],[.9,.1],[.9,.9],[.1,.9]][i];path(Array.from({length:60},(_,k)=>S.tv(u+.04*Math.cos(k*Math.PI/30),v+.04*16/9*Math.sin(k*Math.PI/30))))})
 if(S.card){g.fillStyle='#c9b27a';path(S.corners())}}
if(navigator.mediaDevices)navigator.mediaDevices.getUserMedia=async({video:v})=>{const user=v.facingMode.ideal==='user',c=document.createElement('canvas');[c.width,c.height]=user?[1280,960]:[1920,1440];const g=c.getContext('2d'),draw=()=>(user?front:back)(g);draw()
 const s=c.captureStream(30),t=setInterval(()=>{if(!S.frozen)draw()},50);S.streams.push(s);const stop=s.getVideoTracks()[0].stop.bind(s.getVideoTracks()[0]);s.getVideoTracks()[0].stop=()=>{clearInterval(t);stop()};return s}
const old=CanvasRenderingContext2D.prototype.drawImage
CanvasRenderingContext2D.prototype.drawImage=function(v,...a){if(a.length===8)this.canvas.from=a;return old.call(this,v,...a)}
Object.defineProperty(navigator,'wakeLock',{configurable:true,value:{request:async()=>{if(S.nolock)throw Error('no');return{release:async()=>{}}}}})
S.points=h=>{const U=h.L/.49,p=(x,y)=>[h.x+x*U,h.y+y*U],m=Array.from({length:21},()=>p(0,.12));m[0]=p(0,.34)
 ;[[5,-.06],[9,-.01],[13,.03],[17,.08]].forEach(([b,x])=>{m[b]=p(x,.12);for(let i=1;i<4;i++)m[b+i]=p(x+.01*i*Math.sign(x),.12-.09*i)})
 if(h.back){m[18]=p(.085,.06);m[19]=p(.07,.05);m[20]=p(.06,.08);m[4]=p(.055,.085);m[3]=p(.02,.13)}
 else{m[6]=p(-.045,.06);m[7]=p(-.03,.03);m[4]=p(-.06*h.gap,0);m[8]=p(.06*h.gap,0)}
 return m}
S.at_tv=(u,v)=>({x:640-(u-.5)*330,y:430+(v-.5)*200})
S.go=async(u,v,ms=300,i=0)=>{const h=S.hands[i],a=S.at_tv(u,v),x=h.x,y=h.y,t0=performance.now();for(;;){const k=Math.min(1,(performance.now()-t0)/ms);h.x=x+(a.x-x)*k;h.y=y+(a.y-y)*k;if(k===1)return;await new Promise(requestAnimationFrame)}}
S.gap=async(v,i=0,ms=80)=>{const h=S.hands[i],a=h.gap,t0=performance.now();for(;;){const k=Math.min(1,(performance.now()-t0)/ms);h.gap=a+(v-a)*k;if(k===1)return;await new Promise(requestAnimationFrame)}}
"""
MODEL = """
const bell=()=>(Math.random()+Math.random()+Math.random()-1.5)*1.2
export class HandLandmarker{static async createFromOptions(){sim.made=(sim.made||0)+1;return new HandLandmarker()}
 close(){sim.closed=(sim.closed||0)+1}
 detectForVideo(c,t){if(!(t>(this.t||0)))throw Error('time went back');this.t=t;const[sx,sy,sw,sh,dx,dy,dw]=c.from,k=dw/sw,s=c.width/k,x=sx-dx/k,y=sy-dy/k,out={landmarks:[],handednesses:[]};sim.pieces.push([x,y,s,t])
  for(const h of sim.hands){if(h.L/s<1/9||h.x<x||h.x>x+s||h.y<y||h.y+.17*h.L/.49>y+s)continue
   out.landmarks.push(sim.points(h).map(([a,b])=>({x:(a+bell()*sim.noise-x)/s,y:(b+bell()*sim.noise-y)/s,z:0})));out.handednesses.push([{score:.95,categoryName:h.side||'Right'}])}
  return out}}
"""


# Where ring i is on the page, and where the card's corner i is. The part of the picture on show is worked out as the page does it.
LENS = """i=>{const T=tvSetup,m=T.MARKS.map(p=>sim.tv(...p)),h=T.homography(T.MARKS,m),[u,v]=T.apply(T.homography(m,T.MARKS),tapped),n=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([x,y])=>T.apply(h,[u+x*.09,v+y*.12])),
 xs=n.map(p=>p[0]),ys=n.map(p=>p[1]),x=Math.min(...xs),y=Math.min(...ys),w=Math.max(...xs)-x,t=Math.max(...ys)-y,b=document.querySelector('canvas.shot').getBoundingClientRect(),k=b.width/w,to=p=>[b.x+(p[0]-x)*k,b.y+(p[1]-y)*k]
 return[to([x+w*[.2,.8,.8,.2][i],y+t*[.2,.2,.8,.8][i]]),to(sim.corners()[i])]}"""


class Mouse:
    admin = False

    def __init__(self):
        self.did, self.down = [], False

    def act(self, slot, kind, x, y, dx=0, dy=0):
        self.did.append((kind, slot, x, y, time.monotonic()))
        self.down = kind == "down" or self.down and kind != "up"
        return True

    def release(self):
        self.did.append(("release", None, 0, 0, time.monotonic()))
        self.down = False

    def kinds(self):
        return [d[0] for d in self.did if d[0] != "move"]


class Tailscale(phone.Phone):
    """Names the owner on every request, as Tailscale Serve does. The browser cannot: it forgets such a header when a page closes."""
    def parse_request(self):
        good = super().parse_request()
        if good:
            self.headers["Tailscale-User-Login"] = LOGIN
        return good


class PC:
    def __init__(self, files=ROOM, control=True, sizes=lambda: [55.0]):
        self.mouse = Mouse()
        self.room = Room(Desk(), 1, mouse=self.mouse)
        self.srv = phone.phone_server(Desk(), LOGIN, 0, mouse=self.mouse if control else None)
        self.srv.RequestHandlerClass = Tailscale
        self.srv.tv = TV(self.room, files, size=sizes)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        self.srv.origin = self.url
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def state(self):
        return json.loads(self.room.state(-1))

    def until(self, test, what, seconds=4):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            got = test(self.state())
            if got:
                return got
            time.sleep(.02)
        raise AssertionError(f"{what}: {self.state()} {self.mouse.did[-5:]}")

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.room.close()


class Page:
    def __init__(self, browser, pc, size=(390, 844)):
        self.pc, self.posts, self.errors = pc, [], []
        self.context = browser.new_context(viewport=dict(width=size[0], height=size[1]), device_scale_factor=2)
        self.p = self.context.new_page()
        self.p.on("pageerror", lambda e: self.errors.append(str(e)))
        self.p.on("request", lambda r: r.method != "GET" and self.posts.append((r.url.removeprefix(pc.url), r.post_data)))
        self.p.route("**/hands/*", lambda r: r.fulfill(body=MODEL if "vision.js" in r.request.url else "x", content_type="text/javascript"))
        self.p.add_init_script(FAKE)
        self.open()

    def open(self):
        self.p.goto(self.pc.url + "/camera")

    def js(self, code, arg=None):
        return self.p.evaluate(code, arg)

    def shot(self, name):
        if SHOTS:
            for w, h in ((390, 844), (844, 390)):
                self.p.set_viewport_size(dict(width=w, height=h))
                self.p.wait_for_timeout(120)
                self.p.screenshot(path=f"{SHOTS}/{name}-{w}.png")
            self.p.set_viewport_size(dict(width=390, height=844))

    def tap(self, words):
        self.p.get_by_role("button", name=words, exact=True).click()

    def title(self, words):
        self.p.get_by_role("heading", name=words).wait_for(timeout=6000)

    def start(self):
        self.tap("Start")
        self.p.wait_for_function("document.querySelector('#fpc').className==='ok'", timeout=8000)

    def hand(self, u=.5, v=.5, L=85, side="Right"):
        self.js("([u,v,L,side])=>{sim.hands.push({...sim.at_tv(u,v),L,gap:1,side})}", [u, v, L, side])

    def go(self, u, v, ms=250, i=0):
        self.js("([u,v,ms,i])=>sim.go(u,v,ms,i)", [u, v, ms, i])
        self.p.wait_for_timeout(450)

    def pinch(self, on, i=0):
        self.js("([v,i])=>sim.gap(v,i)", [0 if on else 1, i])

    def note(self, text):
        self.p.wait_for_function("t=>document.querySelector('#note').textContent.includes(t)", arg=text, timeout=8000)


def near(got, want, room, what):
    assert got and max(abs(a - b) for a, b in zip(got, want)) <= room, (what, got, want)


def put(page, u, v):
    """The place in the opened picture that is under this place on the TV."""
    x, y, w, h = fitted(16 / 9, STAGE)
    return (u - x) / w, (v - y) / h


def aim(page, pc):
    page.title("Put the phone on its stand")
    page.tap("Start aiming")
    if not page.js("sim.hands.length"):
        page.hand()
    for corner, (u, v) in enumerate([(.05, .05), (.95, .05), (.95, .95), (.05, .95), (.05, .05), (.5, .5)]):
        want = dict(show="check") if corner == 5 else dict(show="corner", corner=corner % 4)
        pc.until(lambda s: want.items() <= s["setup"].items(), f"target {corner}")
        page.go(u, v)
        if corner == 1:
            page.shot("aiming")
        page.pinch(True)
        page.p.wait_for_timeout(200)
        page.pinch(False)
        page.p.wait_for_timeout(200)


def same_words():
    """The three rules that camera.html had to copy must not drift from the phone page's."""
    a, b = (ROOM / "camera.html").read_text(encoding="utf-8"), (ROOM / "index.html").read_text(encoding="utf-8")
    for start, end in (("const reach=(q", "\n"), ("function middleUp", "\n"), ("function pinkyTouch", "}\n"), ("const far=(a,b)", "\n")):
        i, j = a.index(start), b.index(start)
        assert a[i:a.index(end, i)] == b[j:b.index(end, j)], start


def from_start_to_end(browser):
    pc = PC()
    page = Page(browser, pc)
    try:
        page.shot("first")
        page.start()
        page.note("not set up yet")
        page.hand()
        page.p.wait_for_function("document.querySelector('#fhand').className==='ok'", timeout=8000)
        assert pc.state().get("at") is None, "hands must do nothing before the TV is set up"
        page.js("sim.hands=[]")
        page.tap("Set up the TV")
        page.title("How large is the TV")
        assert page.p.locator("#panel input").input_value() == "55"
        page.p.locator("#panel input").fill("500")
        page.tap("This is right")
        page.p.get_by_text("not a size between 15 and 120").wait_for()
        page.shot("size")
        page.tap("Measure with a bank card")
        page.title("Bank card")
        assert pc.state()["setup"] == {"show": "markers"}
        page.js("sim.markers=true;sim.card=true;sim.at=[350,-150,-1350]")
        page.p.wait_for_timeout(3300)      # longer than the PC waits for a phone that has gone
        assert pc.state()["setup"] == {"show": "markers"}, "the markers went away while the phone was measuring"
        page.shot("card")
        page.tap("Take the picture")
        page.title("Where is the card?")
        page.shot("find-card")
        x, y = page.js("""()=>{const c=document.querySelector('canvas.shot').getBoundingClientRect(),p=sim.see([40,20,0]);return[c.x+p[0]*c.width/1920,c.y+p[1]*c.width/1920]}""")
        page.js("()=>{const c=document.querySelector('canvas.shot');window.tapped=null;c.addEventListener('click',e=>{const b=c.getBoundingClientRect();tapped=[(e.clientX-b.x)/b.width*1920,(e.clientY-b.y)/b.width*1920]},true)}")
        page.p.mouse.click(x, y)
        page.title("The card’s corners")
        for i in range(4):      # each ring is dragged to its corner, as a finger would. Moves of less than 6 px count for less, so it takes one more
            a, b = page.js(LENS, i)
            for _ in range(8):
                if math.dist(a, b) < .15:
                    break
                page.p.mouse.move(*a)
                page.p.mouse.down()
                page.p.mouse.move(*b)
                if i == 1 and SHOTS:
                    page.p.wait_for_timeout(50)
                    page.p.screenshot(path=f"{SHOTS}/magnifier.png")
                page.p.mouse.up()
                k = .4 if math.dist(a, b) < 6 else 1
                a = [p + (q - p) * k for p, q in zip(a, b)]
        page.shot("corners")
        page.tap("Done")
        page.title("How large is the TV")
        text = page.p.locator("#panel").inner_text()
        assert "The card gave" in text and page.p.locator("#panel input").input_value() == "55", text
        print("  " + next(t for t in text.splitlines() if "The card gave" in t))
        page.shot("measured")
        page.tap("This is right")
        page.title("How far away do you sit")
        page.js("sim.at=[1500,-200,-2600];sim.card=null")
        page.tap("Measure with the camera")
        page.title("From where you sit")
        page.p.wait_for_timeout(300)
        page.tap("Take the picture")
        page.p.get_by_text("somewhere between").wait_for()
        away = float(page.p.locator("#panel input").input_value())
        assert abs(away - math.hypot(1.5, .2, 2.6)) < .25, away
        page.shot("distance")
        page.tap("Use this distance")
        aim(page, pc)
        pc.until(lambda s: s["setup"] == {}, "the end of the setup")
        assert .8 <= pc.state()["scale"] <= 1.6 and pc.state()["scale"] != 1, pc.state()["scale"]
        saved = json.loads(page.js("localStorage.getItem('splice-tv')"))
        assert saved["inch"] == 55 and len(saved["hand"]) == 4 and "data:" not in json.dumps(saved) and len(json.dumps(saved)) < 600, saved
        assert page.js("document.querySelector('canvas.shot')===null&&sim.streams.filter(s=>s.getTracks()[0].readyState==='live').length") == 1, "one camera at a time"

        # pointing
        for u, v in ((.2, .3), (.8, .7), (.5, .5)):
            page.go(u, v)
            near(pc.until(lambda s: s.get("at"), "a pointer"), (u, v), .02, "pointing")
        page.shot("running")
        # opening a screen, a click, a drag
        page.pinch(True)
        page.p.wait_for_timeout(120)
        page.pinch(False)
        pc.until(lambda s: s["open"] == 0, "opened by a pinch")
        assert not pc.mouse.did
        page.go(.4, .6)
        page.pinch(True)
        page.p.wait_for_timeout(120)
        page.pinch(False)
        pc.until(lambda s: "click" in pc.mouse.kinds(), "a click")
        near(pc.mouse.did[-1][2:4], put(page, .4, .6), .025, "the click's place")
        assert pc.mouse.kinds() == ["click"]
        pc.mouse.did.clear()
        page.pinch(True)
        page.p.wait_for_timeout(330)
        page.go(.7, .4, 500)
        assert pc.mouse.down
        page.pinch(False)
        pc.until(lambda s: not pc.mouse.down, "the end of the drag")
        assert pc.mouse.kinds() == ["down", "up"], pc.mouse.kinds()
        near(pc.mouse.did[0][2:4], put(page, .4, .6), .025, "where the drag began")
        near(pc.mouse.did[-1][2:4], put(page, .7, .4), .04, "where the drag ended")

        # a held hand that is lost lets go, and a second hand that is there does not go on with it
        for second in (False, True):
            pc.mouse.did.clear()
            page.js("n=>{sim.hands.length=1}")
            if second:
                page.js("()=>{sim.hands[0].L=95}")
                page.hand(.2, .8, 85, "Left")
                page.p.wait_for_function("document.querySelector('#fhand span').textContent.includes('Two')", timeout=6000)
            page.go(.5, .5)
            page.pinch(True)
            page.p.wait_for_timeout(330)
            page.go(.6, .6)
            assert pc.mouse.down
            page.js("sim.hands.shift()")
            t = time.monotonic()
            pc.until(lambda s: not pc.mouse.down, "a lost hand must let go", 1.2)
            assert pc.mouse.kinds() == ["down", "release"], pc.mouse.kinds()
            page.p.wait_for_timeout(300)
            assert pc.mouse.kinds() == ["down", "release"], "the other hand went on"
            page.js("sim.hands=[]")
            page.hand()
        # the right hand's thumb and pinky go back, and the left hand's do nothing
        for side, want in (("Left", 0), ("Right", None)):
            page.js("sim.hands=[]")
            page.p.wait_for_timeout(500)
            page.hand(side=side)
            page.p.wait_for_timeout(900)
            page.js("sim.hands[0].back=true")
            page.p.wait_for_timeout(500)
            page.js("sim.hands[0].back=false")
            page.p.wait_for_timeout(200)
            assert pc.state()["open"] == want, side
        # nobody there: slow, and the PC still knows the phone
        page.js("sim.hands=[];sim.pieces.length=0")
        page.p.wait_for_timeout(4000)
        assert pc.state()["phone"] is True and pc.state().get("at") is None
        sizes = {round(p[2]) for p in page.js("sim.pieces")}
        assert len(sizes) > 2, sizes
        page.shot("nobody")
        # a hand at the edge of what the tracker finds: only in a piece of the picture
        page.hand(.9, .9, 60)
        page.p.wait_for_function("document.querySelector('#fhand').className==='ok'", timeout=6000)
        page.p.wait_for_timeout(500)
        page.js("sim.pieces.length=0")
        page.p.wait_for_timeout(1000)
        still = page.js("sim.pieces.map(p=>p.slice(0,3).join())")
        assert len(set(still)) <= 2, ("the piece must stay still", set(still))
        assert len(still) > 10, len(still)
        page.js("sim.hands[0].L=40")
        page.p.wait_for_function("document.querySelector('#fhand span').textContent.includes('Too far')", timeout=5000)
        page.js("sim.hands=[]")
        # light and people are not movement, a push is
        page.js("sim.person=500;sim.light=.6")
        page.p.wait_for_timeout(4200)
        assert page.p.locator("#movedRow").is_hidden(), "somebody walking past is not the phone moving"
        page.js("sim.person=0;sim.light=1;sim.shift=[30,10]")
        page.note("has moved")
        page.hand()
        page.p.wait_for_timeout(900)
        assert pc.state().get("at") is None, "a moved phone must not point"
        page.shot("moved")
        page.tap("Aim again")
        aim(page, pc)
        pc.until(lambda s: s["setup"] == {}, "aimed again")
        page.go(.3, .3)
        near(pc.until(lambda s: s.get("at"), "a pointer"), (.3, .3), .02, "after aiming again")
        # hiding, and no words about pictures
        page.tap("Hide the TV’s screens")
        pc.until(lambda s: s["dark"], "hidden")
        page.tap("Show the TV’s screens")
        pc.until(lambda s: not s["dark"], "shown")

        # the page closes in the middle of a drag
        pc.until(lambda s: s.get("at"), "a pointer")
        page.go(.5, .5)
        page.pinch(True)
        page.p.wait_for_timeout(120)
        page.pinch(False)
        pc.until(lambda s: s["open"] == 0, "open")
        page.p.wait_for_timeout(300)

        def drag(p):
            pc.mouse.did.clear()
            p.pinch(True)
            p.p.wait_for_timeout(330)
            p.go(.6, .6)
            assert pc.mouse.down
        drag(page)
        t = time.monotonic()
        page.p.goto("about:blank")
        pc.until(lambda s: not pc.mouse.down, "closed in the middle of a drag", 2)
        took = pc.mouse.did[-1][4] - t
        assert took < .4, f"the PC only let go because it heard nothing: {took:.2f} s"
        print(f"  page closed during a drag: the button was up after {took * 1000:.0f} ms")

        # it remembers the aim. Then another page takes over in the middle of a drag, and the first one stops
        page.open()
        page.start()
        page.hand()
        page.go(.5, .5)
        pc.until(lambda s: s.get("at"), "a pointer from the remembered aim")
        drag(page)
        other = Page(browser, pc)
        other.start()
        pc.until(lambda s: not pc.mouse.down, "taken over during a drag", 1)
        page.note("Another phone or page")
        assert page.js("sim.streams.every(s=>s.getTracks()[0].readyState==='ended')&&sim.closed===sim.made"), "the camera and the model must be let go"
        n = len(page.posts)
        page.p.wait_for_timeout(1500)
        assert len(page.posts) == n, "a page that was replaced must be silent"
        page.shot("taken")
        # the camera ends by itself, and a refused wake lock is said
        other.tap("Stop")
        other.js("sim.nolock=true")
        other.start()
        other.p.get_by_text("Auto-Lock").wait_for()
        other.js("sim.streams.at(-1).getVideoTracks()[0].onended()")
        other.note("The camera stopped")

        # nothing but numbers ever left
        for path, body in page.posts + other.posts:
            assert path.startswith("/tv/") and len(body) < 300, (path, body)
            e = json.loads(body)
            assert set(e) <= {"id", "n", "h", "back", "open", "show", "corner", "inch", "scale", "get", "on"}, e
            if "h" in e:
                assert len(e["h"]) <= 2 and all(len(q) == 3 and all(type(v) in (int, float) for v in q[:2]) for q in e["h"]), e
        counts = [json.loads(b)["n"] for p, b in page.posts if p == "/tv/hands"]
        assert counts and len(page.posts) > 200
        assert not page.errors and not other.errors, page.errors + other.errors
        print(f"  {len(page.posts) + len(other.posts)} requests with numbers only, the longest {max(len(b) for _, b in page.posts)} bytes")
        other.context.close()
    finally:
        page.context.close()
        pc.close()


def by_hand_and_two_spots(browser):
    """Markers that are not found are placed by hand, and two pictures from the same side are refused."""
    pc = PC(sizes=lambda: [])
    page = Page(browser, pc)
    try:
        page.tap("Set up the TV")
        page.title("How large is the TV")
        page.p.locator("#panel input").fill("QN65Q80AAFXZA")
        page.p.get_by_text("does not know the size").wait_for()
        page.js("sim.markers=true")
        for spots, good in (([[-150, 0, -1700], [150, 0, -2300]], False), ([[-1700, 0, -1500], [1700, 0, -1500]], True)):
            page.tap("Measure from two spots")
            for at, side in zip(spots, ("left", "right")):
                page.title("Picture from the " + side)
                page.js("at=>{sim.at=at}", at)
                page.p.wait_for_timeout(300)
                page.tap("Take the picture")
            page.title("How far apart?")
            page.p.locator("#panel input").fill(str(math.dist(*spots) / 10))
            page.tap("Work it out")
            if good:
                page.title("How large is the TV")
                assert page.p.locator("#panel input").input_value() == "55", page.p.locator("#panel").inner_text()
            else:
                page.title("That did not work")
                page.p.get_by_text("not accepted").wait_for()
                page.shot("refused")
                page.tap("Another way")
        page.js("sim.markers=false")
        page.tap("Measure with a bank card")
        page.title("Bank card")
        page.p.wait_for_timeout(300)
        page.tap("Take the picture")
        page.title("Where are the four markers?")
        page.shot("by-hand")
        page.tap("Cancel")
        page.note("not set up yet")
        assert pc.state()["setup"] == {}
        page.p.wait_for_function("document.querySelector('#fcam span').textContent==='On, front'", timeout=5000)
        assert not page.errors, page.errors
    finally:
        page.context.close()
        pc.close()


def the_tv_itself(browser):
    """The markers that the TV's own page draws are the ones the phone looks for."""
    pc = PC()
    door = pc.srv.tv.open_local(0)
    tv = browser.new_page(viewport=dict(width=1920, height=1080))
    page = Page(browser, pc)
    tv.goto(f"http://127.0.0.1:{door.server_address[1]}/tv")
    who = pc.room.camera()["id"]
    pc.room.setup(dict(id=who, show="markers"))
    tv.wait_for_timeout(700)
    got = page.js("""async src=>{const i=new Image();i.src=src;await i.decode();const c=document.createElement('canvas');c.width=2200;c.height=1400;const g=c.getContext('2d');g.fillStyle='#998f80';g.fillRect(0,0,2200,1400);g.drawImage(i,140,160)
     return tvSetup.findMarks(g.getImageData(0,0,2200,1400))}""", "data:image/png;base64," + base64.b64encode(tv.screenshot()).decode())
    assert got, "the TV's own markers were not found"
    for (x, y), (u, v) in zip(got, ((.1, .1), (.9, .1), (.9, .9), (.1, .9))):
        assert math.hypot(x - 140 - u * 1920, y - 160 - v * 1080) < 1.5, got
    tv.close()
    page.context.close()
    pc.srv.tv.close()
    pc.close()


def without_control(browser):
    pc = PC(control=False)
    page = Page(browser, pc)
    page.note("Control was not chosen")
    assert page.js("['start','setup'].every(n=>document.getElementById(n).disabled)") and not page.posts
    page.shot("view-only")
    page.context.close()
    pc.close()


def other_version(browser, index):
    """The hand code of another version of the phone page: point, click and drag."""
    with tempfile.TemporaryDirectory() as folder:
        for name in ("camera.html", "tv-setup.js"):
            shutil.copy(ROOM / name, folder)
        shutil.copy(index, Path(folder) / "index.html")
        text = Path(index).read_text(encoding="utf-8")
        assert "STEADY" in text[text.index(SHARED[0]):text.index(SHARED[1])], "not the newer version"
        pc = PC(Path(folder))
        page = Page(browser, pc)
        page.js("""()=>localStorage.setItem('splice-tv',JSON.stringify({inch:55,scale:1.1,w:1280,h:960,hand:[[.05,.05],[.95,.05],[.95,.95],[.05,.95]].map(([u,v])=>{const p=sim.at_tv(u,v);return[p.x/1280,p.y/960]})}))""")
        page.open()
        page.start()
        page.hand()
        page.go(.4, .6)
        page.p.wait_for_timeout(500)
        near(pc.until(lambda s: s.get("at"), "a pointer"), (.4, .6), .02, "pointing with the newer code")
        for want in ("open", "click"):
            page.pinch(True)
            page.p.wait_for_timeout(120)
            page.pinch(False)
            pc.until(lambda s: s["open"] == 0 and (want == "open" or pc.mouse.kinds() == ["click"]), want)
            page.p.wait_for_timeout(500)
        page.pinch(True)
        page.p.wait_for_timeout(330)
        page.go(.6, .5, 500)
        page.pinch(False)
        pc.until(lambda s: pc.mouse.kinds() == ["click", "down", "up"], "a drag")
        assert not page.errors, page.errors
        page.context.close()
        pc.close()


if __name__ == "__main__":
    same_words()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        without_control(browser)
        the_tv_itself(browser)
        from_start_to_end(browser)
        by_hand_and_two_spots(browser)
        if os.environ.get("NEWER"):
            other_version(browser, os.environ["NEWER"])
            print("  the newer hand code works as well")
        browser.close()
    print("Camera page checks passed (simulated camera and hands)")
