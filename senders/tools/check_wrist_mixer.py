"""The wrist card with the other hand and with a finger: ring, tap, slider, scroll and the PC's volume mixer, on the real page
with simulated hands and a made-up PC. Run from senders with Playwright Chromium (CHROMIUM=path). SHOTS=folder saves pictures."""
import copy
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

DRIVER = """
window.start=(two,reach)=>{handed=two?2:1;active=true;wanted=true;facing='user'
 Object.defineProperties($('cam'),{videoWidth:{value:852},videoHeight:{value:393}})
 reachSlider.value=reach||0;updateReach();openOne(0);S[cur].live=S[cur].g.canvas;$('wristEnable').click()
 const H=window.H={wrist:null,free:null,swap:false,raw:null,n:0}
 const cam=(x,y)=>{const b=room.getBoundingClientRect(),k=Math.max(b.width/852,b.height/393);return{x:1-((x-b.left-b.width/2)/(852*k)+.5),y:(y-b.top-b.height/2)/(393*k)+.5}}
 H.cam=cam
 // the tips meet at (x,y) on the page. gap: 0 closed, 1 wide open
 H.open=(x,y,gap,side='Right')=>{const c=cam(x,y),m=Array.from({length:21},()=>({x:c.x,y:c.y+.12,z:0}));m[0].y=c.y+.34
  m[5].x-=.04;m[17].x+=.04;m[9].x-=.01;m[13].x+=.02;for(const b of[9,13,17])for(let i=1;i<4;i++)m[b+i]={x:m[b].x+.01*i,y:m[b].y-.09*i,z:0};m[6]={x:c.x-.04,y:c.y+.06,z:0};m[7]={x:c.x-.03,y:c.y+.03,z:0}
  m[4]={x:c.x-.06*gap,y:c.y,z:0};m[8]={x:c.x+.06*gap,y:c.y,z:0};m.side={score:.9,categoryName:side};return m}
 // a sideways fist. pinched: its thumb and first finger touch
 H.fist=(x,y,pinched,side='Left')=>{const c=cam(x,y),m=Array.from({length:21},()=>({...c,z:0}));for(const b of[5,9,13,17])[.12,.16,.135,.1].forEach((d,i)=>m[b+i]={x:c.x+d,y:c.y+(b-9)*.009,z:0});if(pinched)m[4]={...m[8]};m.side={score:.9,categoryName:side};return m}
 let t=1000
 H.list=()=>{if(H.raw)return H.raw();const a=[];if(H.wrist)a.push(H.fist(H.wrist.x,H.wrist.y));if(H.free)a.push(H.open(H.free.x,H.free.y,H.free.gap));if(H.swap)a.reverse();return a}
 H.each=null
 setInterval(()=>{if(H.halt)return;H.each?.();readHands(H.list(),t+=33);H.n++},20)}
window.ticks=async n=>{const to=H.n+n;while(H.n<to)await new Promise(f=>setTimeout(f,5))}
window.glide=async(x,y,n=12)=>{const a={...H.free},from=H.n;H.each=()=>{const k=Math.min(1,(H.n-from+1)/n);H.free.x=a.x+(x-a.x)*k;H.free.y=a.y+(y-a.y)*k};await ticks(n+1);H.each=null;await ticks(12)}
window.spot=q=>{const r=(typeof q==='string'?document.querySelector(q):q).getBoundingClientRect();return{x:r.x+r.width/2,y:r.y+r.height/2,w:r.width,h:r.height,top:r.top,bottom:r.bottom}}
window.rowOf=name=>[...document.querySelectorAll('#wristCard .row')].find(r=>r.querySelector('span').textContent.startsWith(name))
window.shownAt=()=>{const m=$('wristRing').style.transform.match(/-?[\\d.]+/g).map(Number);return{x:m[0],y:m[1],hidden:$('wristRing').hidden,shut:$('wristRing').className}}
window.drained=()=>!sending&&!line.length
Object.assign(window,{$,lock,setShade,handsOff,handMode});for(const[k,f]of Object.entries({seen:()=>seen,solo:()=>solo}))Object.defineProperty(window,k,{get:f})
"""
PROGRAMS = [dict(id="c", name="Chrome", volume=.4, muted=False, playing=True, windows=2),
            dict(id="d", name="Discord", volume=.7, muted=False, playing=False, windows=1),
            dict(id="s", name="Spotify", volume=.5, muted=True, playing=False, windows=1),
            dict(id="t", name="Steam", volume=.9, muted=False, playing=False, windows=0),
            dict(id="y", name="System sounds", volume=1, muted=False, playing=False, windows=0)]
room = Path("room")
player = "\n".join((room / name).read_text(encoding="utf-8") for name in ("wrist.js", "player.js"))  # as phone.py puts it in
html = (room / "index.html").read_text(encoding="utf-8")
html = html.replace("/* wrist-player */", player).replace("function watch(now){", DRIVER + "\nfunction watch(now){", 1)
html = html.replace("<style>", "<script>window.spliceControl='s';window.spliceSound=true</script><style>", 1)
SIDE, TALL = (844, 390), (390, 844)


class PC:
    """What the page asks for, and the answers."""
    def __init__(self, page):
        self.page, self.mouse, self.music, self.said, self.polls, self.errors = page, [], [], [], 0, []
        self.pc, self.apps, self.fail, self.seek = dict(volume=.6, muted=False), copy.deepcopy(PROGRAMS), None, True
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.route("**/*", self.answer)

    def answer(self, route):
        url, body = route.request.url, route.request.post_data_json if route.request.method == "POST" else None
        if url == "http://127.0.0.1/":
            return route.fulfill(content_type="text/html", body=html)
        if url.endswith("/mouse"):
            self.mouse.append(body)
            return route.fulfill(json={})
        if url.endswith("/music"):
            self.music.append(body)
            return route.fulfill(json=dict(title="Night Drive", artist="Test Artist", source="Test", playing=True, position=61, duration=240, canSeek=self.seek))
        if url.endswith("/mixer"):
            assert route.request.headers["x-splice-control"] == "s"
            self.polls += body == {"get": True}
            if self.fail:
                return route.fulfill(status=self.fail, json={"why": "Windows sound error"}) if self.fail > 1 else route.abort()
            if body == {"get": True}:
                return route.fulfill(json=dict(pc=self.pc, apps=self.apps))
            self.said.append(body)
            for a in [self.pc] if body["id"] == "pc" else [a for a in self.apps if a["id"] == body["id"]]:
                a.update({k: v for k, v in body.items() if k != "id"})
            return route.fulfill(json={})
        route.fulfill(status=404)

    def js(self, code, arg=None):
        return self.page.evaluate(code, arg)

    def raise_wrist(self, x=None, y=None):
        w = self.page.viewport_size
        self.js("([x,y])=>{H.wrist={x,y}}", [x or w["width"] / 2, y or w["height"] / 2])
        self.page.wait_for_function("!$('wristCard').hidden", timeout=5000)
        self.js("ticks(8)")

    def reach(self, x, y, gap=1):
        """The other hand comes in open and moves there."""
        self.js("([x,y,gap])=>{H.free={x:x-60,y:y-20,gap}}", [x, y, gap])
        self.js("([x,y])=>glide(x,y)", [x, y])

    def at(self, target):
        """Moves the open hand onto a control. The card may still settle, so it looks again."""
        for _ in range(3):
            p = self.js(f"spot({target})")
            if not self.js("!!H.free"):
                self.reach(p["x"], p["y"])
            else:
                self.js("([x,y])=>glide(x,y,6)", [p["x"], p["y"]])
        return self.js(f"spot({target})")

    def gap(self, v, n=4):
        self.js("([v,n])=>{H.free.gap=v;return ticks(n)}", [v, n])

    def bring(self, target):
        """Scrolls a row into view, as a test shortcut."""
        self.js(f"{target}.scrollIntoView({{block:'center'}})")
        self.js("ticks(3)")

    def level(self, name):
        return self.js("n=>Number(rowOf(n).querySelector('input').value)", name)

    def hold(self):
        return self.js("[...document.querySelectorAll('#wristCard .held')].length")

    def quiet(self):
        """Nothing reached the PC's mouse, and nothing is held."""
        self.page.wait_for_function("drained()")
        assert not self.mouse, self.mouse
        assert not self.errors, self.errors


def main():
    shots = os.getenv("SHOTS")
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))

        def opened(size=SIDE, two=True, mixer=True, reach=0, wrist=True, fail=None, **about):
            context = browser.new_context(viewport=dict(width=size[0], height=size[1]), has_touch=True, service_workers="block", device_scale_factor=2 if shots else 1)
            pc = PC(context.new_page())
            pc.fail = fail
            pc.__dict__.update(about)
            pc.page.goto("http://127.0.0.1/")
            if not mixer:
                pc.js("window.spliceSound=false")
            pc.js("([two,reach])=>start(two,reach)", [two, reach])
            if wrist:
                pc.raise_wrist()
                if mixer and not fail:
                    pc.page.wait_for_selector("#wristCard section:not([hidden])")
            return pc

        def done(pc, text):
            pc.quiet()
            pc.page.context.close()
            print("ok", text, flush=True)

        # layout, ring and controls in both orientations and both modes
        for size, two in ((SIDE, True), (SIDE, False), (TALL, True), (TALL, False)):
            pc = opened(size, two)
            assert pc.js("$('wristRing').hidden"), "a ring without a second hand"
            box = pc.js("(()=>{const r=$('wristCard').getBoundingClientRect();return[r.left,r.top,r.right,r.bottom,r.width,r.height]})()")
            assert box[0] >= 0 and box[1] >= 0 and box[2] <= size[0] and box[3] <= size[1] and box[4] <= 290 and box[5] <= 425, box
            small = pc.js("[...document.querySelectorAll('#wristCard button,#wristCard .slide')].filter(e=>e.offsetParent).map(e=>[e.offsetWidth,e.offsetHeight]).filter(([w,h])=>w<44||h<44)")
            assert not small, small
            names = pc.js("[...document.querySelectorAll('#wristCard button,#wristCard input')].filter(e=>e.offsetParent).map(e=>e.getAttribute('aria-label'))")
            assert all(names) and len(set(names)) == len(names) and "Mute Chrome" in names and "Unmute Spotify" in names, names
            assert pc.js("[...document.querySelectorAll('#wristCard .list h3,#wristCard .list .row span')].map(e=>e.textContent)") == [
                "PC volume", "Whole PC", "Chrome · 2 windows", "Discord", "Spotify", "Other sound", "Steam", "System sounds"]
            b = pc.at("'[data-act=next]'")
            ring = pc.js("shownAt()")
            assert not ring["hidden"] and abs(ring["x"] - b["x"]) < 4 and abs(ring["y"] - b["y"]) < 4 and not ring["shut"], (ring, b)
            assert pc.js("document.querySelector('.aim').dataset.act") == "next"
            top = pc.js("Number(getComputedStyle($('wristRing')).zIndex)>Number(getComputedStyle($('wristCard')).zIndex)&&getComputedStyle($('wristRing')).pointerEvents")
            assert top == "none"
            # the tracker swaps the order of the hands: the ring stays with the free hand
            for swap in (True, False, True):
                pc.js("s=>{H.swap=s;return ticks(1)}", swap)
                assert abs(pc.js("shownAt()")["x"] - b["x"]) < 5
            pc.gap(0)
            assert pc.js("shownAt()")["shut"] == "shut" and not [m for m in pc.music if m["action"] == "next"]
            pc.gap(1)
            pc.page.wait_for_timeout(150)
            assert [m["action"] for m in pc.music if m["action"] != "state"] == ["next"]
            # mute and a slider
            pc.bring("rowOf('Chrome')")
            pc.at("rowOf('Chrome').querySelector('button')")
            pc.gap(0)
            pc.gap(1)
            pc.page.wait_for_timeout(200)
            assert pc.said == [{"id": "c", "muted": True}] and pc.js("rowOf('Chrome').querySelector('button').getAttribute('aria-label')") == "Unmute Chrome"
            s = pc.at("rowOf('Chrome').querySelector('.slide')")
            pc.gap(0, 8)
            assert pc.level("Chrome") == 40 and len(pc.said) == 1, "a pinch alone changed the volume"
            if shots and two:
                pc.js("([x,y])=>glide(x,y,10)", [s["x"] + 30, s["y"]])
                pc.page.screenshot(path=f"{shots}/card-{'sideways' if size == SIDE else 'upright'}-slider.png")
            else:
                pc.js("([x,y])=>glide(x,y,10)", [s["x"] + 30, s["y"]])
            place = pc.js("[$('wristCard').style.left,$('wristCard').style.top]")
            pc.js("([x,y])=>{H.wrist={x,y};return ticks(8)}", [size[0] / 2 + 40, size[1] / 2 + 25])  # the wrist drifts
            assert pc.js("[$('wristCard').style.left,$('wristCard').style.top]") == place, "the card moved under a held slider"
            now = pc.level("Chrome")
            assert 45 <= now <= 57, now
            pc.gap(1)
            assert pc.level("Chrome") == now, "letting go moved the slider"
            pc.page.wait_for_timeout(400)
            assert pc.said[-1] == {"id": "c", "volume": now / 100} and len(pc.said) < 12, pc.said
            done(pc, f"{size} {'2h' if two else '1h'}: ring, order swap, tap, mute, slider {40}->{now} in {len(pc.said) - 1} requests")

        # the volume between windows, scrolling, and the ring with the usual reach
        pc = opened(reach=16)
        pc.reach(380, 130)
        c = pc.js("shownAt()")
        assert abs(c["x"] - 380) < 9 and abs(c["y"] - 130) < 25, c
        pc.js("H.free=null;ticks(12)")
        assert pc.js("$('wristRing').hidden"), "the ring stayed without a hand"
        done(pc, "ring with the front camera reach, and gone with the hand")
        pc = opened()
        s = pc.at("document.querySelector('#wristCard header')")
        pc.gap(0)
        pc.js("([x,y])=>glide(x,y,14)", [s["x"], 12])
        scrolled, way = pc.js("document.querySelector('.pane').scrollTop"), s["y"] - 12
        assert way > 30 and way - 20 < scrolled < way, (scrolled, way)
        pc.gap(1)
        # over a button it is a scroll as well, and presses nothing
        pc.at("'[data-act=toggle]'")
        b = pc.js("shownAt()")
        pc.gap(0)
        pc.js("([x,y])=>glide(x,y,14)", [b["x"], b["y"] + 60])
        assert pc.js("document.querySelector('.pane').scrollTop") < scrolled - 20
        pc.gap(1)
        # up and down on a slider scrolls too, without changing it
        pc.bring("rowOf('Chrome')")
        at0, s = pc.js("document.querySelector('.pane').scrollTop"), pc.at("rowOf('Chrome').querySelector('.slide')")
        pc.gap(0)
        pc.js("([x,y])=>glide(x,y,14)", [s["x"] + 4, s["y"] - 70])
        pc.gap(1)
        assert pc.js("document.querySelector('.pane').scrollTop") > at0 + 30 and pc.level("Chrome") == 40 and not pc.said
        assert all(m["action"] == "state" for m in pc.music)
        # with the hand far from the card a pinch works on the card alone
        pc.js("glide(60,60)")
        pc.gap(0)
        pc.js("glide(160,120)")
        pc.gap(1)
        done(pc, "scroll by pinch on the card, a button and a slider, and with the hand far away")

        # the hand stays beside the card, where the wrist does not cover it, and the ring stays on the card
        for size, two, away in ((SIDE, True, (760, 330)), (SIDE, False, (120, 300)), (TALL, True, (60, 760)), (TALL, False, (330, 640))):
            pc = opened(size, two)
            inside = """()=>{const p=shownAt(),r=$('wristCard').getBoundingClientRect();return !p.hidden&&p.x>=r.left&&p.x<=r.right&&p.y>=r.top&&p.y<=r.bottom}"""
            pc.reach(*away)
            assert pc.js(inside), "the ring is not on the card"
            step = """async target=>{for(let i=0;i<3;i++){const a=shownAt(),b=spot(target());await glide(H.free.x+b.x-a.x,H.free.y+b.y-a.y,14)}}"""
            pc.js("()=>(" + step + ")(()=>document.querySelector('[data-act=next]'))")
            r = pc.js("(()=>{const r=$('wristCard').getBoundingClientRect();return[r.left,r.top,r.right,r.bottom]})()")
            h = pc.js("H.free")
            assert not (r[0] < h["x"] < r[2] and r[1] < h["y"] < r[3]), "the hand is over the card, so this proves nothing"
            assert pc.js("document.querySelector('.aim')?.dataset.act") == "next"
            pc.gap(0)
            pc.gap(1)
            pc.page.wait_for_timeout(150)
            assert [m["action"] for m in pc.music if m["action"] != "state"] == ["next"]
            # covered for a moment and found again a little further on: the ring waits where it was
            was = pc.js("shownAt()")
            pc.js("async()=>{const f=H.free;H.free=null;await ticks(12);H.free={...f,x:f.x-25,y:f.y-20};await ticks(3)}")
            now = pc.js("shownAt()")
            assert abs(now["x"] - was["x"]) < 3 and abs(now["y"] - was["y"]) < 3, (was, now)
            # at an edge it stops, and turns back at once
            pc.js("async()=>{H.free=null;await ticks(60);H.free={x:innerWidth/2-20,y:innerHeight*.7,gap:1};await ticks(4)}")
            pc.js("glide(innerWidth-50,innerHeight*.7,16)")
            edge = pc.js("shownAt()")
            assert pc.js(inside) and edge["x"] > r[2] - 12, (edge, r)
            pc.js("glide(H.free.x-40,H.free.y,8)")
            back = edge["x"] - pc.js("shownAt()")["x"]
            assert 30 < back < 45, back
            done(pc, f"{size} {'2h' if two else '1h'}: ring locked to the card, pressed a button with the hand beside it, back from the edge at once")

        # the hand is lost in the middle of a drag
        pc = opened()
        pc.bring("rowOf('Discord')")
        s = pc.at("rowOf('Discord').querySelector('.slide')")
        pc.gap(0)
        pc.js("([x,y])=>glide(x,y,10)", [s["x"] - 35, s["y"]])
        before = pc.level("Discord")
        pc.js("""async()=>{H.free.x+=48;await ticks(1);H.free.x=840;await ticks(1);H.free=null;await ticks(12)}""")   # two wrong pictures, then none
        assert pc.level("Discord") == before and not pc.hold(), (before, pc.level("Discord"))
        assert pc.js("$('wristRing').hidden")
        pc.page.wait_for_timeout(300)
        assert pc.said[-1]["volume"] == before / 100, pc.said
        n = len(pc.said)
        pc.js("([x,y])=>{H.free={x,y,gap:0};return ticks(12)}", [s["x"], s["y"]])      # it comes back still closed
        pc.js("([x,y])=>glide(x,y)", [s["x"] + 60, s["y"]])
        assert pc.level("Discord") == before and len(pc.said) == n
        pc.gap(1)
        # two missing pictures do not end a drag, and the jump behind them does not count
        s = pc.at("rowOf('Discord').querySelector('.slide')")
        pc.gap(0)
        pc.js("([x,y])=>glide(x,y,10)", [s["x"] - 30, s["y"]])
        a = pc.level("Discord")
        pc.js("async()=>{const f=H.free;H.free=null;await ticks(4);H.free={...f,x:f.x+70};await ticks(3)}")
        assert pc.level("Discord") == a and pc.hold() == 1
        pc.js("glide(H.free.x-30,H.free.y,8)")
        assert pc.level("Discord") < a
        pc.gap(1)
        done(pc, f"hand lost while dragging: {before}% kept and sent, no jump after a gap")

        # one hand is lowered and the other stays: a free hand never becomes the wrist, nor the wrist the ring
        pc = opened()
        pc.at("'[data-act=toggle]'")
        pc.js("async()=>{const w=H.wrist;H.wrist=null;await ticks(3);H.wrist=w;await ticks(3)}")
        assert not pc.js("$('wristCard').hidden") and abs(pc.js("shownAt()")["x"] - pc.js("spot('[data-act=toggle]')")["x"]) < 6
        # the wrist hand opens while the other one makes a fist near by
        w, f = pc.js("H.wrist"), pc.js("glide(500,170).then(()=>H.free)")
        pc.js("([x,y,a,b])=>{H.raw=()=>[H.open(x,y-134,1,'Left'),H.fist(a,b+90,true,'Right')]}", [w["x"], w["y"], f["x"], f["y"]])
        seen = pc.js("(async()=>{const a=[];for(let i=0;i<14&&!$('wristCard').hidden;i++){a.push(shownAt());await ticks(1)}return a})()")
        assert seen and all(abs(s["x"] - f["x"]) < 60 for s in seen), seen
        pc.js("ticks(6)")
        assert pc.js("$('wristCard').hidden"), "the free hand took over as the wrist"
        # the same hand found two times
        pc.js("H.raw=null;H.free=null;ticks(30)")
        pc.raise_wrist()
        pc.js("()=>{H.raw=()=>[H.fist(H.wrist.x,H.wrist.y),H.fist(H.wrist.x+3,H.wrist.y)]}")
        pc.js("ticks(15)")
        assert pc.js("$('wristRing').hidden") and not pc.js("$('wristCard').hidden")
        done(pc, "the wrist never becomes the ring, not even when found twice")

        # everything that ends the card while a pinch holds a slider, a button or the card
        ends = {"wrist lowered": "H.wrist=null", "locked": "lock(true)", "Hide everything": "setShade(true)", "hands off": "handsOff()",
                "player switched off": "$('wristEnable').click()", "page hidden": "Object.defineProperty(document,'hidden',{value:true,configurable:true});document.dispatchEvent(new Event('visibilitychange'))"}
        for name, code in ends.items():
            for target in ("rowOf('Chrome').querySelector('.slide')", "'[data-act=next]'", "document.querySelector('#wristCard header')"):
                pc = opened()
                if "row" in target:
                    pc.bring("rowOf('Chrome')")
                s = pc.at(target)
                pc.gap(0)
                if "row" in target:
                    pc.js("([x,y])=>glide(x,y,8)", [s["x"] - 30, s["y"]])
                level = pc.level("Chrome")
                pc.js(f"()=>{{{code}}}")
                pc.js("ticks(16)")
                assert pc.js("$('wristCard').hidden&&$('wristRing').hidden") and not pc.hold(), name
                pc.js("Object.defineProperty(document,'hidden',{value:false,configurable:true})")
                if name == "page hidden" or name == "wrist lowered":       # the pinch is still closed over the desktop: it stays dead
                    pc.js("glide(300,200)")
                    pc.js("glide(500,150)")
                    pc.js("([x,y])=>{H.free.gap=1;return ticks(1)}", [0, 0])
                    pc.page.wait_for_function("drained()")
                    assert not [m for m in pc.mouse if m["kind"] != "move"], (name, pc.mouse)
                    pc.js("H.free=null")
                    pc.mouse.clear()     # an open hand moves the pointer again, as always
                pc.page.wait_for_timeout(250)
                if "row" in target:
                    assert level < 40 and pc.said[-1] == {"id": "c", "volume": level / 100}, (name, pc.said, level)
                assert all(m["action"] == "state" for m in pc.music), (name, pc.music)
                polls = pc.polls
                pc.page.wait_for_timeout(2000 if target.startswith("'") else 50)
                assert pc.polls == polls or name not in ("wrist lowered", "locked"), "asked while the card is closed"
                pc.quiet()
                pc.page.context.close()
            print("ok", name, "while a slider, a button and the card are held: no /mouse request", flush=True)
        for code in ("handMode(1)", "handMode(2)"):
            pc = opened(two=code.endswith("2)") is False)
            b = pc.at("'[data-act=next]'")
            pc.gap(0)
            pc.js(f"()=>{{{code}}}")
            pc.js("ticks(3)")
            pc.gap(1)
            assert all(m["action"] == "state" for m in pc.music) and not pc.js("$('wristCard').hidden")
            pc.gap(0)
            pc.gap(1)
            pc.page.wait_for_timeout(100)
            assert [m["action"] for m in pc.music if m["action"] != "state"] == ["next"]
            done(pc, code + " during a pinch cancels it, and the next pinch works")

        # by finger, through the same slider
        pc = opened()
        cdp = pc.page.context.new_cdp_session(pc.page)
        pc.bring("rowOf('Chrome')")

        def touch(kind, x=0, y=0):
            cdp.send("Input.dispatchTouchEvent", dict(type="touch" + kind, touchPoints=[] if kind in ("End", "Cancel") else [dict(x=x, y=y)]))
            pc.page.wait_for_timeout(16)
        s = pc.js("spot(rowOf('Chrome').querySelector('.slide'))")
        touch("Start", s["x"] + 80, s["y"])
        touch("End")
        assert pc.level("Chrome") == 40 and not pc.said, "a tap moved the slider"
        touch("Start", s["x"] - 60, s["y"])
        for i in range(1, 11):
            touch("Move", s["x"] - 60 + i * 6, s["y"])
        pc.js("ticks(5)")
        a = pc.level("Chrome")
        touch("End")
        pc.page.wait_for_timeout(300)
        assert 55 < a < 72 and pc.said[-1] == {"id": "c", "volume": a / 100}, (a, pc.said)
        n, was = len(pc.said), pc.js("document.querySelector('.pane').scrollTop")
        touch("Start", s["x"], s["y"])
        for i in range(1, 11):
            touch("Move", s["x"], s["y"] - i * 7)
        touch("End")
        pc.page.wait_for_timeout(200)
        assert pc.js("document.querySelector('.pane').scrollTop") > was + 20 and pc.level("Chrome") == a and len(pc.said) == n
        pc.js("document.querySelector('.pane').scrollTop=0")
        s = pc.js("spot('.seek')")
        touch("Start", s["x"], s["y"])
        for i in range(1, 9):
            touch("Move", s["x"] + i * 8, s["y"])
        assert all(m["action"] == "state" for m in pc.music)
        touch("End")
        pc.page.wait_for_timeout(150)
        seeks = [m for m in pc.music if m["action"] == "seek"]
        assert len(seeks) == 1 and 100 < seeks[0]["position"] < 150, seeks
        b = pc.js("spot('[data-act=previous]')")
        pc.page.touchscreen.tap(b["x"], b["y"])
        pc.page.wait_for_timeout(200)
        assert pc.music[-1]["action"] == "previous" or any(m["action"] == "previous" for m in pc.music)
        # this phone's own volume
        pc.bring("document.querySelector('.phone')")
        s, was = pc.js("spot('.phone .slide')"), pc.js("Number($('mine').value)")
        touch("Start", s["x"], s["y"])
        for i in range(1, 6):
            touch("Move", s["x"] - i * 8, s["y"])
        assert pc.js("Number($('mine').value)") < was
        # the card closes under the finger. Lifting it touches nothing below
        pc.js("setShade;H.wrist=null;ticks(14)")
        assert pc.js("$('wristCard').hidden")
        touch("Move", s["x"] - 90, s["y"] + 10)
        touch("End")
        assert pc.js("solo")
        done(pc, "finger: tap leaves a slider alone, drag, scroll, seek once at the end, buttons, phone volume, card closing")

        # VoiceOver and keys change the input itself, through the same code
        pc = opened()
        pc.js("()=>{const i=rowOf('Chrome').querySelector('input');i.value=50;i.dispatchEvent(new Event('input'));i.dispatchEvent(new Event('change'))}")
        pc.page.wait_for_timeout(200)
        assert pc.said == [{"id": "c", "volume": .5}] and pc.js("rowOf('Chrome').querySelector('input').getAttribute('aria-valuetext')") == "50 percent"
        # changes on the PC arrive, but not under a held slider
        pc.bring("rowOf('Discord')")
        s = pc.at("rowOf('Discord').querySelector('.slide')")
        pc.gap(0)
        pc.js("([x,y])=>glide(x,y,8)", [s["x"] - 30, s["y"]])
        kept, place = pc.level("Discord"), pc.js("spot(rowOf('Discord')).y")
        pc.apps[1]["volume"], pc.apps[0]["volume"] = 1, .1
        pc.apps.insert(1, dict(id="a", name="Brave", volume=.2, muted=False, playing=True, windows=1))
        polls = pc.polls
        pc.page.wait_for_timeout(2300)
        assert pc.polls > polls and pc.level("Discord") == kept and pc.js("spot(rowOf('Discord')).y") == place and pc.js("!rowOf('Brave')")
        pc.gap(1)
        pc.page.wait_for_function("!!rowOf('Brave')&&Number(rowOf('Chrome').querySelector('input').value)===10", timeout=5000)
        assert abs(pc.js("spot(rowOf('Discord')).y") - place) < 2, "a new row pushed the others away"
        del pc.apps[1]
        pc.apps[0]["windows"] = 0
        pc.page.wait_for_function("!rowOf('Brave')&&rowOf('Chrome').textContent==='Chrome10%'", timeout=5000)
        done(pc, "rows: no change under a held slider, new and closed programs without a jump")

        # a PC without the mixer, one that fails, and one that cannot tell about windows
        for name, about in {"switched off": dict(mixer=False), "refused": dict(fail=403), "failing": dict(fail=409), "unreachable": dict(fail=1)}.items():
            pc = opened(**about)
            pc.page.wait_for_timeout(2200)
            assert pc.js("document.querySelector('#wristCard section').hidden") and not pc.js("$('wristCard').hidden")
            assert pc.polls <= (0 if name == "switched off" else 1 if name == "refused" else 3), pc.polls
            pc.at("'[data-act=toggle]'")
            pc.gap(0)
            pc.gap(1)
            pc.page.wait_for_timeout(100)
            assert any(m["action"] == "toggle" for m in pc.music)
            done(pc, "mixer " + name + ": the card works without it")
        pc = opened(apps=[{k: v for k, v in a.items() if k != "windows"} for a in PROGRAMS])
        assert pc.js("[...document.querySelectorAll('#wristCard h3')].map(e=>e.textContent)") == ["PC volume", "Programs"]
        pc.fail = 409
        pc.page.wait_for_function("document.querySelector('#wristCard section').hidden", timeout=8000)
        pc.fail = None
        pc.page.wait_for_function("!document.querySelector('#wristCard section').hidden", timeout=5000)
        done(pc, "an older PC, and a mixer that stops and comes back")

        # a long pinch that looks like a fist for a moment keeps its drag
        for name, held, frames, want in (("one fist-like picture in a long drag", 16, 1, ["down", "up"]), ("a fist until the player opens", 16, 25, ["down", "up"]),
                                         ("a fist that has just closed", 3, 3, [])):
            pc = opened(wrist=False)
            pc.js("async()=>{H.free={x:420,y:190,gap:1};await ticks(14)}")
            pc.js("n=>{H.free.gap=0;return ticks(n)}", held)
            if held > 9:
                pc.js("glide(470,190,8)")
            ups = pc.js("""async n=>{const f=H.free;const from=H.n;H.raw=()=>[H.fist(f.x-20,f.y+30,true,'Right')];await ticks(1);const two=[seen.filter(h=>h.pin).length];await ticks(n-1);H.raw=null;const card=!$('wristCard').hidden;await ticks(2);return[two[0],card]}""", frames)
            assert ups == [int(held > 9), frames > 20], (name, ups)
            if frames == 1:
                pc.js("glide(500,190,5)")
                assert pc.js("seen.some(h=>h.mouse?.kind==='drag')")
            pc.js("async()=>{H.free.gap=1;await ticks(12)}")
            pc.page.wait_for_function("drained()")
            acts = [m["kind"] for m in pc.mouse if m["kind"] != "move"]
            assert acts == want, (name, acts)
            if frames == 1:
                assert [m["x"] for m in pc.mouse if m["kind"] == "up"][0] > [m["x"] for m in pc.mouse if m["kind"] == "down"][0]
            pc.mouse.clear()
            done(pc, name + f": {acts}")

        if shots:
            for name, size in (("sideways", SIDE), ("upright", TALL)):
                pc = opened(size)
                pc.at("'[data-act=toggle]'")
                pc.page.screenshot(path=f"{shots}/card-{name}-top.png")
                pc.js("document.querySelector('.pane').scrollTop=9999")
                pc.at("rowOf('Spotify').querySelector('button')")
                pc.page.screenshot(path=f"{shots}/card-{name}-mixer.png")
                done(pc, "pictures " + name)
        browser.close()
    print("Wrist mixer passed")


if __name__ == "__main__":
    main()
