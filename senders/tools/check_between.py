"""The pointer stays between the drawn thumb and finger. Run from senders with Playwright Chromium (CHROMIUM=path)."""
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

DRIVER = """
window.drift=(turned,reach)=>{handed=2;active=true;facing='user'
 Object.defineProperties($('cam'),{videoWidth:{value:852},videoHeight:{value:393}})
 if(turned){full=true;turn=turned;layout()}
 reachSlider.value=reach;reachSlider.oninput()
 const hand=(x,y,c)=>{const m=Array.from({length:21},()=>({x:1-x/852,y:y/393,z:0}));m[0].y+=.16;m[5].x-=.04;m[17].x+=.04;m[20].y+=.15;const g=c?.005:.04;m[4].x-=g;m[8].x+=g;return m}
 let t=1000,worst=0
 const go=(x,y,c)=>{readHands([hand(x,y,c)],t+=33);const h=drawn[0],mid=[0,1].map(i=>(h.pt[4][i]+h.pt[8][i])/2);worst=Math.max(worst,Math.hypot(mid[0]-h.at[0],mid[1]-h.at[1]))}
 for(let i=0;i<10;i++)go(426,196);const still=worst
 for(let i=0;i<9;i++)go(426+i*40,196+i*18);const sweep=worst
 worst=0;for(let i=0;i<30;i++)go(746,340);const edge=worst
 return {still,sweep,edge}
}
"""
html = Path(sys.argv[1] if len(sys.argv) > 1 else "room/index.html").read_text()
html = html.replace("function watch(now){", DRIVER + "\nfunction watch(now){", 1)
bad = False
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    for size in ((852, 393), (393, 852)):
        for turned in (0, 1):
            for reach in (0, 16, 24):
                page = browser.new_page(viewport={"width": size[0], "height": size[1]}, service_workers="block")
                page.route("**/*", lambda r: r.fulfill(content_type="text/html", body=html)
                           if r.request.url == "http://127.0.0.1/" else r.fulfill(status=404))
                page.goto("http://127.0.0.1/")
                got = page.evaluate("([a,b])=>drift(a,b)", [turned, str(reach)])
                print(size, "turned" if turned else "upright", "reach", reach, {k: round(v, 1) for k, v in got.items()})
                bad |= max(got.values()) > .5
                page.close()
    browser.close()
sys.exit(bad)
