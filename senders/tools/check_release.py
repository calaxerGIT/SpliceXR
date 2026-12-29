"""Whatever interrupts a drag or Alt+Tab, the PC must not be left holding the button or Alt. The page's own requests go to
the real splicesend.mouse, with a stand-in for Windows. Run from senders: PYTHONPATH=. python tools/check_release.py (CHROMIUM=path)."""
import os
from pathlib import Path
import sys
import time
from playwright.sync_api import sync_playwright
from splicesend.monitors import Monitor
from splicesend.mouse import HOLD, Mouse

DRIVER = """{
window.boot=()=>{window.spliceControl='s';handed=2;active=true;facing='user'
 Object.defineProperties($('cam'),{videoWidth:{value:852},videoHeight:{value:393}})
 openOne(0);for(const s of S)s.live=s.g.canvas}
const at=(x,dx,dy)=>({x:1-(x+dx)/852,y:(196+dy)/393,z:0})
const hand=(x,c)=>{const m=Array.from({length:21},()=>({x:1-x/852,y:.5,z:0}));m[0].y+=.16;m[5].x-=.04;m[17].x+=.04;m[20].y+=.15;const g=c?.005:.04;m[4].x-=g;m[8].x+=g;m.side={score:.9,categoryName:'Left'};return m}
const pinky=(x,c)=>{const m=Array.from({length:21},()=>at(x,0,0));m[0]=at(x,0,60);[[5,-26],[9,-9],[13,9],[17,26]].forEach(([b,dx],i)=>{for(let k=0;k<4;k++)m[b+k]=at(x,dx,-[62,70,50,30][i]*k/3)})
 m[1]=at(x,-20,45);m[2]=at(x,-30,30);m[3]=at(x,-10,0);m[4]=c?at(x,24,-27):at(x,-60,-10);if(!c)m[20]=at(x,26,-55);m.side={score:.9,categoryName:'Left'};return m}
window.feed=async(n,gap,...h)=>{for(let i=0;i<n;i++){await new Promise(f=>setTimeout(f,gap));readHands(h,performance.now())}}
const finger=(type,x)=>room.dispatchEvent(new PointerEvent(type,{pointerId:7,clientX:x,clientY:196,bubbles:true,cancelable:true}))
window.begin=async kind=>{
 if(kind==='drag'){await feed(6,33,hand(300,false));await feed(9,33,hand(300,true));for(let i=1;i<6;i++)await feed(1,33,hand(300+i*12,true))}
 if(kind==='tab'){await feed(6,33,pinky(300,false));await feed(5,33,pinky(300,true))}
 if(kind==='touch'){lock(true,true);finger('pointerdown',300);finger('pointermove',340)}}
window.holdOn=async(kind,ms,gap)=>{for(const end=performance.now()+ms;performance.now()<end;)await feed(1,gap,kind==='tab'?pinky(300,true):hand(360,true))}
window.openHand=(kind,n=4)=>feed(n,33,kind==='tab'?pinky(300,false):hand(360,false))
window.hover=kind=>{const x=330+performance.now()%90;return feed(2,33,kind==='tab'?pinky(x,false):hand(x,false))}
window.liftFinger=()=>finger('pointerup',340)
window.hidePage=()=>{Object.defineProperty(document,'hidden',{value:true,configurable:true});document.dispatchEvent(new Event('visibilitychange'))}
window.changeScreen=()=>select(1)
window.kept=()=>({hands:seen.length,held:seen.some(h=>h.mouse?.kind==='drag'||h.tab)||touch?.kind==='drag'})
}"""


class Windows:
    down = alt = False

    def refused(self, x, y):
        return False

    def keys_refused(self):
        return False

    def move(self, x, y):
        return True

    def button(self, down, right=False):
        self.down = down
        return True

    def keys(self, *presses):
        for key, down in presses:
            if key == 0x12:
                self.alt = down
        return True


html = Path(sys.argv[1] if len(sys.argv) > 1 else "room/index.html").read_text(encoding="utf-8")
html = html.replace("function watch(now){", DRIVER + "\nfunction watch(now){", 1)
bad = []
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))

    def run(name, kind, act):
        page = browser.new_page(viewport={"width": 852, "height": 393}, service_workers="block")
        errors, sent, fail, pc = [], [], [0], Windows()
        mouse = Mouse({0: "a", 1: "b"}, lambda: [Monitor("a", "A", 0, 0, 1920, 1080), Monitor("b", "B", 1920, 0, 1920, 1080)], pc)
        page.on("pageerror", lambda e: errors.append(str(e)))

        def answer(route):
            url = route.request.url
            if url == "http://127.0.0.1/":
                return route.fulfill(content_type="text/html", body=html)
            if not url.endswith("/mouse"):
                return route.fulfill(status=404)
            e = route.request.post_data_json
            sent.append((e["kind"], e["slot"]))
            if e["kind"].startswith("tab"):
                mouse.switch(e["kind"], e.get("dx", 0))
            else:
                mouse.act(e["slot"], e["kind"], e["x"], e["y"], e.get("dx", 0), e.get("dy", 0))
            if fail[0]:   # the PC heard it, but its answer is lost
                fail[0] -= 1
                return route.abort()
            route.fulfill(json={})
        page.route("**/*", answer)
        page.goto("http://127.0.0.1/")
        page.evaluate("boot()")
        page.evaluate("k=>begin(k)", kind)
        page.wait_for_timeout(60)
        held = lambda: pc.down or pc.alt
        assert held(), (name, kind, "never started", sent)
        try:
            act(page, kind, held, sent, fail)
            assert not errors, errors
            print("ok  ", name, kind)
        except AssertionError as e:
            bad.append((name, kind))
            print("BAD ", name, kind, str(e).split("\n")[0], [s for s in sent if s[0] != "move"][-6:])
        page.close()

    def frozen(page, kind, held, sent, fail):   # the camera's pictures stop, and nothing says so
        page.wait_for_timeout(1900)
        assert not held(), "still held 1.9 s after the last picture"
        assert sent[-1][0] in ("up", "tabcancel"), "the PC had to let go by itself"
        assert page.evaluate("kept()") == {"hands": 0, "held": False}
        if kind == "drag":   # the pictures come back with the hand still closed: nothing new begins until it opens
            n = len(sent)
            page.evaluate("k=>holdOn(k,400,33)", kind)
            assert not held() and not [s for s in sent[n:] if s[0] != "move"], "went on by itself"

    def slow(page, kind, held, sent, fail):   # a slow phone: barely more than one picture a second
        page.evaluate("k=>holdOn(k,3300,800)", kind)
        assert held() and page.evaluate("kept()")["held"], "cut off"
        page.evaluate("k=>openHand(k)", kind)
        page.wait_for_timeout(60)
        assert not held() and sent[-1][0] in ("up", "tabend", "move"), sent[-3:]
        assert not [s for s in sent if s[0] == "tabcancel"]

    def hidden(page, kind, held, sent, fail):
        page.evaluate("hidePage()")
        page.wait_for_timeout(250)
        assert not held(), "still held 250 ms after the page was hidden"
        assert not page.evaluate("kept()")["held"]

    def closing(page, kind, held, sent, fail):
        page.evaluate("dispatchEvent(new Event('pagehide'))")
        page.wait_for_timeout(250)
        assert not held(), "still held 250 ms after the page closed"

    def still(page, kind, held, sent, fail):   # a finger that does not move goes on holding, whatever the camera does
        page.wait_for_timeout(2600)
        assert held(), "let go of a finger that is still down"
        page.evaluate("liftFinger()")
        page.wait_for_timeout(60)
        assert not held()

    def failed(page, kind, held, sent, fail):   # an answer is lost, and the hand opens meanwhile and hovers on
        fail[0] = 1
        page.evaluate("k=>holdOn(k,40,33)", kind) if kind == "drag" else page.wait_for_timeout(600)
        page.wait_for_timeout(80)
        assert not fail[0], "nothing was lost"
        now, heard, quiet = time.monotonic(), len(sent), None
        while time.monotonic() - now < 3.6:
            page.evaluate("k=>hover(k)", kind)
            if quiet is None and len(sent) > heard:
                quiet = time.monotonic() - now
            if time.monotonic() - now > 1.9:
                assert not held(), "still held 1.9 s after the answer was lost"
        assert quiet and quiet > HOLD + .2, f"spoke again after {quiet:.2f} s, when the PC may still be holding"

    def moved(page, kind, held, sent, fail):   # the current screen changes under it
        start = next(s for s in sent if s[0] in ("down", "tabstart"))[1]
        page.evaluate("changeScreen()")
        page.wait_for_timeout(650)
        page.evaluate("liftFinger()") if kind == "touch" else page.evaluate("k=>openHand(k,2)", kind)
        page.wait_for_timeout(60)
        ends = [s for s in sent if s[0] in ("up", "tabend", "tabcancel")]
        assert ends and not held(), "never let go"
        assert ends[0][1] == start, f"held on screen {start}, let go on screen {ends[0][1]}"
        assert all(s[1] == start for s in sent[:sent.index(ends[0])]), "went to another screen before letting go"

    for kind in ("drag", "tab"):
        run("camera stops", kind, frozen)
        run("slow phone", kind, slow)
        run("answer lost", kind, failed)
    run("finger keeps still", "touch", still)
    for kind in ("drag", "tab", "touch"):
        run("page hidden", kind, hidden)
        run("page closes", kind, closing)
        run("screen changes", kind, moved)
    browser.close()
assert not bad, bad
print("Letting go passed")
