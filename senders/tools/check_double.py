"""Two quick pinches must be a real double-click on the PC. Run from senders with Playwright Chromium (CHROMIUM=path)."""
import os
import time
from pathlib import Path
from playwright.sync_api import sync_playwright
from splicesend.monitors import Monitor
from splicesend.mouse import Mouse

DRIVER = """
window.play=async([name,mode,scale,on])=>{window.spliceControl='s';window.spliceApps=true;handed=mode;active=true;facing='user'
 Object.defineProperties($('cam'),{videoWidth:{value:852},videoHeight:{value:393}});gestureSet.set('double',on)
 const hand=([tip,c,side='Right',x=tip])=>{const m=Array.from({length:21},()=>({x:1-x/852,y:.5,z:0}));m[0].y+=.16;m[5].x-=.04;m[17].x+=.04;m[20].y+=.15;const g=c?.005:.04;m[4].x-=g+(tip-x)/852;m[8].x+=g-(tip-x)/852;m.side={score:.9,categoryName:side};return m}
 let t=1000;const real=name==='slow link',step=async(n,...h)=>{for(let i=0;i<n;i++){if(real)await new Promise(r=>setTimeout(r,33));readHands(h.map(hand),t+=33)}}
 openOne(0);S[cur].live=S[cur].g.canvas;sz=scale;paint()
 const O=false,C=true,tap=async(x,...o)=>{await step(4,[x,C],...o);await step(1,[x,O],...o)}
 await step(12,[426,O]);await tap(426)
 if(name==='wander'||real){await step(3,[438,O]);await tap(438)}
 if(name==='elsewhere'){await step(3,[480,O]);await tap(480)}
 if(name==='too late'){await step(12,[438,O]);await tap(438)}
 if(name==='held too long'){await step(3,[438,O]);await step(14,[438,C]);await step(1,[438,O])}
 if(name==='drag'){await step(3,[438,O]);await step(9,[438,C]);for(let i=1;i<9;i++)await step(1,[438+i*12,C]);await step(1,[534,O])}
 if(name==='third'){await step(3,[438,O]);await tap(438);await step(3,[414,O]);await tap(414)}
 if(name==='other hand'){const right=[426,O],left=c=>[438,c,'Left',640];await step(4,right,left(O));await step(4,right,left(C));await step(1,right,left(O))} // its fingertips come to the same place
 if(name==='between'){await step(1,[426,O],[640,O,'Left']);await step(3,[426,O],[640,C,'Left']);await step(1,[438,O],[640,O,'Left']);await step(3,[438,C],[640,O,'Left']);await step(1,[438,O],[640,O,'Left'])}
 if(name==='pointer'){await step(2,[438,O]);const early=line.length;await step(16,[438,O]);return {early,late:hover.x}}
}
window.drained=()=>!sending&&!line.length
"""
# What reaches Windows: C a click, 2 a click it counts as the second of a double-click.
WANT = {"wander": "C2", "elsewhere": "CC", "too late": "CC", "held too long": "CC", "drag": "CD", "third": "C2C",
        "other hand": "CC", "between": "CCC", "pointer": "C", "slow link": "C2"}


class Windows:
    """Only the button and the pointer, with Windows' own rule for a double-click: 500 ms and 2 pixels either way."""
    def __init__(self):
        self.spot, self.downs, self.moves = None, [], []

    def refused(self, x, y):
        return False

    def move(self, x, y):
        self.spot = x, y
        self.moves.append((x, y))
        return True

    def button(self, down, right=False):
        if down:
            self.downs.append((time.monotonic(), *self.spot, len(self.moves)))
        return True


def pairs(a, b):
    return b[0] - a[0] <= .5 and abs(a[1] - b[1]) <= 2 and abs(a[2] - b[2]) <= 2


html = Path("room/index.html").read_text().replace("function watch(now){", DRIVER + "\nfunction watch(now){", 1)
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))

    def run(name, mode=2, scale=1, on=True):
        page = browser.new_page(viewport={"width": 852, "height": 393}, service_workers="block")
        errors, kinds, pc = [], [], Windows()
        mouse = Mouse({0: "m"}, lambda: [Monitor("m", "M", 0, 0, 1920, 1080)], pc)
        page.on("pageerror", lambda e: errors.append(str(e)))

        def answer(route):
            url = route.request.url
            if url == "http://127.0.0.1/":
                route.fulfill(content_type="text/html", body=html)
            elif url.endswith("/mouse"):
                e = route.request.post_data_json
                if name == "slow link":
                    time.sleep(.09)
                assert mouse.act(e["slot"], e["kind"], e["x"], e["y"], e.get("dx", 0), e.get("dy", 0)) is True, e
                kinds.append(e["kind"])
                route.fulfill(json={})
            else:
                route.fulfill(status=404)
        page.route("**/*", answer)
        page.goto("http://127.0.0.1/")
        state = page.evaluate("a=>play(a)", [name, mode, scale, on])
        page.wait_for_function("drained()")
        page.close()
        assert not errors, errors
        got, last = "", None
        for kind, down in zip([k for k in kinds if k in ("click", "down", "right")], pc.downs):
            twin = kind == "click" and last and pairs(last, down)
            got += "2" if twin else {"click": "C", "down": "D", "right": "R"}[kind]
            last = None if twin else down
        print(name, f"{mode}h zoom {scale}" + ("" if on else " switched off"), got, [d[1:3] for d in pc.downs])
        return got, pc, state

    for mode in (1, 2):
        for name, want in WANT.items():
            if mode == 1 and name in ("other hand", "between"):
                continue
            got, pc, state = run(name, mode)
            first, *rest = pc.downs
            if name in ("too late", "held too long"):   # Windows would not pair them, so each lands where it was aimed
                assert got[0] == "C" and rest[0][1] != first[1], (got, pc.downs)
                continue
            assert got == want, (name, got, want)
            if name in ("wander", "slow link"):
                assert rest[0][1:3] == first[1:3], "not the same pixel"
                assert rest[0][3] == first[3] + 1, "the pointer moved between the two clicks"
            if name == "other hand":
                assert 5 < abs(rest[0][1] - first[1]) < 45 and rest[0][0] - first[0] < .5, "each hand has its own clicks"
            if name == "drag":
                assert 20 < abs(rest[0][1] - first[1]) < 45, "the drag must start at the hand"
            if name == "pointer":
                assert pc.moves[-1][0] != first[1], "the pointer stayed behind"
    # 12 pixels of wander stay 12 pixels on the glass, and are fewer pixels on the PC when zoomed in.
    assert run("wander", scale=3)[0] == "C2"
    assert run("elsewhere", scale=3)[0] == "CC"
    got, pc, _ = run("wander", on=False)
    assert got == "CC" and pc.downs[0][1] != pc.downs[1][1]
    browser.close()
print("Double-click passed")
