"""The newer gestures and the wrist player on one page. Run from senders with Playwright Chromium (CHROMIUM=path)."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

DRIVER = """
window.play=(name,wrist)=>{window.spliceControl='s';handed=2;active=true;wanted=true;facing='user'
 Object.defineProperties($('cam'),{videoWidth:{value:852},videoHeight:{value:393}})
 if(wrist)$('wristEnable').click()
 const card=()=>!$('wristCard').hidden
 const hand=(x,c,side)=>{const m=Array.from({length:21},()=>({x:1-x/852,y:.5,z:0}));m[0].y+=.16;m[5].x-=.04;m[17].x+=.04;m[20].y+=.15;const g=c?.005:.04;m[4].x-=g;m[8].x+=g;m.side={score:.9,categoryName:side};return m}
 const fist=()=>{const m=Array.from({length:21},()=>({x:.5,y:.5,z:0}));for(const b of [5,9,13,17])[.12,.16,.135,.1].forEach((d,i)=>m[b+i]={x:.5+d,y:.5+(b-9)*.009,z:0});m.side={score:.9,categoryName:'Left'};return m}
 const l=(c,x=300)=>hand(x,c,'Left'),r=(c,x=560)=>hand(x,c,'Right')
 let t=1000,big=0;const step=(n,...h)=>{for(let i=0;i<n;i++){readHands(h,t+=33);big=Math.max(big,...drawn.map(d=>d.big))}}
 const right=()=>{step(9,l(false),r(false));step(9,l(true),r(false));step(4,l(true),r(true));step(1,l(true),r(false));step(4,l(true),r(false));step(4,l(false),r(false))}
 openOne(0);S[cur].live=S[cur].g.canvas;step(12,l(false),r(false))
 if(name==='right click')right()
 if(name==='double-click'){step(3,l(true),r(false));step(2,l(false,310),r(false));step(3,l(true,310),r(false));step(3,l(false,310),r(false))}
 if(name==='two taps'){step(3,l(true),r(true));step(3,l(false),r(false))}
 if(name==='wiggle')for(let i=0;i<34;i++)step(1,l(false,300+40*Math.sin(i*.033*3.5*2*Math.PI)))
 if(name==='fist during a hold'||name==='fist during a drag'){ // the player takes over: the mouse lets go, and nothing clicks
  step(9,l(true),r(false));if(name.endsWith('drag'))for(let i=1;i<6;i++)step(1,l(true,300+i*12),r(false))
  step(20,fist(),r(false));if(!card())throw Error('no player')
  if(two||seen.length)throw Error('a hand was kept')
  step(3,fist(),r(true));step(3,fist(),r(false));step(30,r(false));if(card())throw Error('the player stayed')
  right()}
 return {big}}
window.drained=()=>!sending&&!line.length
"""
# Without the player nothing takes a fist, so those two cases run only with it.
WANT = {"right click": ["right"], "double-click": ["click", "click"], "two taps": ["click", "click"], "wiggle": [],
        "fist during a hold": ["right"], "fist during a drag": ["down", "up", "right"]}
room = Path("room")
player = "\n".join((room / name).read_text(encoding="utf-8") for name in ("wrist.js", "player.js"))  # as phone.py puts it in
html = (room / "index.html").read_text(encoding="utf-8")
assert html.count("/* wrist-player */") == 1
html = html.replace("/* wrist-player */", player).replace("function watch(now){", DRIVER + "\nfunction watch(now){", 1)
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    for wrist in (False, True):
        for name, want in WANT.items():
            if name.startswith("fist") and not wrist:
                continue
            page = browser.new_page(viewport={"width": 852, "height": 393}, service_workers="block")
            events, errors = [], []
            page.on("pageerror", lambda e: errors.append(str(e)))

            def answer(route):
                url = route.request.url
                if url == "http://127.0.0.1/":
                    return route.fulfill(content_type="text/html", body=html)
                if url.endswith("/mouse"):
                    events.append(route.request.post_data_json)
                    return route.fulfill(json={})
                if url.endswith("/music"):
                    return route.fulfill(json={"title": "Test", "source": "Test"})
                route.fulfill(status=404)
            page.route("**/*", answer)
            page.goto("http://127.0.0.1/")
            assert page.locator("#gestures input").count() == 5 and page.locator("#wristEnable").get_attribute("hidden") is None
            for label in ("Pinch sounds", "Steady double-click", "Instant right click", "Find the pointer", "Volume slide"):
                assert page.locator("#gestures label", has_text=label).locator("input").count() == 1
            got = page.evaluate("a=>play(...a)", [name, wrist])
            page.wait_for_function("drained()")
            page.close()
            acts = [e for e in events if e["kind"] != "move"]
            print(name, "with the player" if wrist else "without", [(e["kind"], round(e["x"], 3)) for e in acts], got)
            assert not errors, errors
            assert [e["kind"] for e in acts] == want, (name, acts)
            assert (got["big"] > .9) == (name == "wiggle"), got
            if name == "double-click":
                assert acts[0]["x"] == acts[1]["x"], "not the same spot"
    browser.close()
print("Gestures beside the wrist player passed")
