"""Hold a left pinch, tap with a right one: a right click. Run from senders with Playwright Chromium (CHROMIUM=path)."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

DRIVER = """
window.play=([name,on])=>{window.spliceControl='s';window.spliceApps=true;handed=name==='1h'?1:2;active=true;facing='user'
 Object.defineProperties($('cam'),{videoWidth:{value:852},videoHeight:{value:393}});gestureSet.set('right',on)
 const hand=([x,c,side,y=196])=>{const m=Array.from({length:21},()=>({x:1-x/852,y:y/393,z:0}));m[0].y+=.16;m[5].x-=.04;m[17].x+=.04;m[20].y+=.15;const g=c?.005:.04;m[4].x-=g;m[8].x+=g;m.side={score:side?.9:.3,categoryName:side||'Left'};return m}
 let t=1000;const step=(n,...h)=>{for(let i=0;i<n;i++)readHands(h.map(hand),t+=33)},ring=()=>{trace();return Math.max(...drawn.map(d=>d.ring))},rings=[]
 openOne(0);S[cur].live=S[cur].g.canvas
 const O=false,C=true,sides=name==='swapped'?['Right','Left']:name==='unsure'?[]:['Left','Right']
 const l=(c,x=300,y)=>[x,c,sides[0],y],r=(c,x=560,y)=>[x,c,sides[1],y]
 const end=()=>{step(4,l(C),r(O));step(4,l(O),r(O))}
 step(12,l(O),r(O))
 if(name==='two taps'){step(1,l(C),r(O));step(3,l(C),r(C));step(3,l(O),r(O));return}
 if(name==='two taps, the left first'){step(4,l(C),r(O));step(2,l(C),r(C));step(3,l(O),r(O));return}
 if(name==='left moved first'){step(9,l(C),r(O));for(let i=1;i<7;i++)step(1,l(C,300+i*10),r(O));step(4,l(C,360),r(C));step(1,l(C,360),r(O));step(3,l(O,360),r(O));return}
 step(9,l(C),r(O));rings.push(ring())
 if(name==='left alone'){step(26,l(C),r(O));step(3,l(O),r(O));return {rings}}
 if(name==='picture'){step(3,l(C),r(C));trace();return {rings:[...rings,ring()]}}
 if(name==='zoom'){for(let i=1;i<6;i++)step(1,l(C,300-i*14),r(C,560+i*14));step(1,l(C,230),r(O,630));step(3,l(O,230),r(O,630));return {scale:sz}}
 if(name==='scroll'){for(let i=1;i<6;i++)step(1,l(C,300,196+i*14),r(C,560,196+i*14));step(1,l(C,300,266),r(O,560,266));step(3,l(O,300,266),r(O,560,266));return {rings}}
 if(name==='right moved'){for(let i=1;i<6;i++)step(1,l(C),r(C,560,196+i*9));rings.push(ring());step(1,l(C),r(O,560,241));end();return {rings}}
 if(name==='left moved'){for(let i=1;i<6;i++)step(1,l(C,300,196+i*9),r(C));rings.push(ring());step(1,l(C,300,241),r(O));step(3,l(O,300,241),r(O));return {rings}}
 if(name==='right held'){step(12,l(C),r(C));rings.push(ring());step(1,l(C),r(O));end();return {rings}}
 if(name==='one picture'){step(1,l(C),r(C));step(1,l(C),r(O));end();return}
 if(name==='left let go first'){step(3,l(C),r(C));step(2,l(O),r(C));step(3,l(O),r(O));return}
 if(name==='left lost'){step(2,l(C),r(C));step(1,r(C));step(1,r(O));step(3,l(O),r(O));return}
 if(name==='right lost'){step(2,l(C),r(C));step(12,l(C));step(3,l(O));return}
 if(name==='screen changed'){step(2,l(C),r(C));openOne(1);S[cur].live=S[cur].g.canvas;step(1,l(C),r(O));end();return}
 step(4,l(C),r(C));rings.push(ring());step(1,l(C),r(O))
 if(name==='held on'){step(50,l(C),r(O));step(3,l(O),r(O));return {rings}}
 if(name==='again'){end();step(9,l(C),r(O));step(4,l(C),r(C));step(1,l(C),r(O))}
 if(name==='second tap'){step(4,l(C),r(O));step(4,l(C),r(C));step(1,l(C),r(O))}
 end();return {rings}
}
window.drained=()=>!sending&&!line.length
"""
WANT = {"tap": ["right"], "held on": ["right"], "again": ["right", "right"], "second tap": ["right"],
        "left alone": ["right"], "two taps": ["click", "click"], "two taps, the left first": ["click", "click"],
        "left moved first": ["down", "up"], "zoom": [], "scroll": ["scroll"], "right moved": [], "left moved": [],
        "right held": [], "one picture": [], "left let go first": [], "left lost": [], "right lost": [],
        "screen changed": [], "swapped": [], "unsure": [], "1h": None, "picture": []}
# With the switch off, or the older gestures, exactly what the page did before.
SAME = ("tap", "held on", "left alone", "two taps", "two taps, the left first", "left moved first", "zoom", "scroll")
html = Path("room/index.html").read_text().replace("function watch(now){", DRIVER + "\nfunction watch(now){", 1)
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))

    def run(name, on=True):
        page = browser.new_page(viewport={"width": 852, "height": 393}, service_workers="block")
        events, errors = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))

        def answer(route):
            url = route.request.url
            if url == "http://127.0.0.1/":
                route.fulfill(content_type="text/html", body=html)
            elif url.endswith("/mouse"):
                events.append(route.request.post_data_json)
                route.fulfill(json={})
            else:
                route.fulfill(status=404)
        page.route("**/*", answer)
        page.goto("http://127.0.0.1/")
        state = page.evaluate("a=>play(a)", [name, on]) or {}
        page.wait_for_function("drained()")
        if name == "picture":
            page.screenshot(path=os.getenv("SHOT", "/tmp/right.png"))
        page.close()
        assert not errors, errors
        acts = [e for e in events if e["kind"] != "move"]
        got = [e["kind"] for i, e in enumerate(acts) if e["kind"] != "scroll" or not i or acts[i - 1]["kind"] != "scroll"]
        print(name, "" if on else "(switched off)", got, [round(e["x"], 3) for e in acts], state)
        return got, acts, state

    for name, want in WANT.items():
        got, acts, state = run(name)
        if want is None:   # whatever else happens, it must not be a right click
            assert "right" not in got, (name, got)
        else:
            assert got == want, (name, got, want)
        if name in ("tap", "held on", "again"):
            assert all(e["x"] < .4 for e in acts), "not at the left hand's target"
            assert state["rings"][0] > 0 and state["rings"][1] == .75, state
        if name in ("right moved", "left moved", "right held"):
            assert state["rings"][-1] == 0, ("the ring stayed", state)
        if name == "zoom":
            assert state["scale"] > 1.2
    for name in SAME:
        got, acts, state = run(name, on=False)
        assert got == ([] if name in ("tap", "held on") else WANT[name]), (name, got)
        assert max(state.get("rings", [0])) < .25, state
    browser.close()
print("Instant right click passed")
