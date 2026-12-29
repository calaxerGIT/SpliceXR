"""What a hand has to do before it clicks on the PC. Run from senders with Playwright Chromium (CHROMIUM=path)."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

DRIVER = """
window.play=(name)=>{window.spliceControl='s';window.spliceApps=true;handed=2;active=true;facing='user'
 Object.defineProperties($('cam'),{videoWidth:{value:852},videoHeight:{value:393}})
 const hand=(x,c)=>{const m=Array.from({length:21},()=>({x:1-x/852,y:.5,z:0}));m[0].y+=.16;m[5].x-=.04;m[17].x+=.04;m[20].y+=.15;const g=c?.005:.04;m[4].x-=g;m[8].x+=g;return m}
 let t=1000;const step=(n,...h)=>{for(let i=0;i<n;i++)readHands(h.map(([x,c])=>hand(x,c)),t+=33)}
 const live=()=>S[cur].live=S[cur].g.canvas
 if(name==='opening'){step(3,[426,false]);openOne(0);live();step(1,[426,false]);step(4,[426,true]);step(3,[426,false]);return}
 openOne(0);live()
 if(name==='arrives closed'){step(5,[426,true]);step(3,[426,false]);return}
 step(12,[426,false])
 if(name==='tap'){step(4,[426,true]);step(3,[426,false])}
 if(name==='one picture'){step(1,[426,true]);step(3,[426,false])}
 if(name==='let go early'){step(26,[426,true]);step(3,[426,false])}
 if(name==='ring'){step(24,[426,true]);trace();return {ring:drawn[0].ring}}
 if(name==='hold'){step(34,[426,true]);step(3,[426,false])}
 if(name==='wander'){for(let i=0;i<34;i++)step(1,[426+18*Math.sin(i/3),true])}
 if(name==='drag'){step(10,[426,true]);for(let i=0;i<8;i++)step(1,[426+i*12,true]);step(3,[510,false])}
 if(name==='clap'){step(3,[200,false],[650,false]);for(let i=1;i<7;i++)step(1,[200+i*18,i===3||i===4],[650-i*18,false])}
}
window.drained=()=>!sending&&!line.length
"""
WANT = {"tap": ["click"], "one picture": [], "let go early": [], "ring": [], "hold": ["right"], "wander": [],
        "drag": ["down", "up"], "arrives closed": [], "opening": [], "clap": []}
html = Path("room/index.html").read_text().replace("function watch(now){", DRIVER + "\nfunction watch(now){", 1)
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    for name, want in WANT.items():
        page = browser.new_page(viewport={"width": 852, "height": 393}, service_workers="block")
        events, errors = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))

        def answer(route):
            url = route.request.url
            if url == "http://127.0.0.1/":
                route.fulfill(content_type="text/html", body=html)
            elif url.endswith("/mouse"):
                events.append(route.request.post_data_json["kind"])
                route.fulfill(json={})
            else:
                route.fulfill(status=404)

        page.route("**/*", answer)
        page.goto("http://127.0.0.1/")
        state = page.evaluate("n=>play(n)", name)
        page.wait_for_function("drained()")
        if name == "ring":
            page.screenshot(path=os.getenv("SHOT", "/tmp/ring.png"))
            assert .5 < state["ring"] < 1, state
        got = [e for e in events if e != "move"]
        print(name, got, state or "")
        assert not errors, errors
        assert got == want, (name, got, want)
        page.close()
    browser.close()
