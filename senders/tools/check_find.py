"""Find the pointer: wiggling an open hand grows its ring. Run from senders with Playwright Chromium (CHROMIUM=path)."""
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

DRIVER = """
window.play=(name,frame,off,handsOff)=>{window.spliceControl='s';window.spliceApps=true;handed=2;active=!handsOff;facing='user'
 Object.defineProperties($('cam'),{videoWidth:{value:852},videoHeight:{value:393}});openOne(0);S[cur].live=S[cur].g.canvas
 if(off)gestureSet.set('find',false)
 const hand=(x,y,c)=>{const m=Array.from({length:21},()=>({x:1-x/852,y:y/393,z:0}));m[0].y+=.16;m[5].x-=.04;m[17].x+=.04;m[20].y+=.15;const g=c?.005:.04;m[4].x-=g;m[8].x+=g;return m}
 let t=1000,peak=0,grown=0,miss=0;const bigs=[],spots=[]
 const go=(...h)=>{readHands(h.map(a=>hand(...a)),t+=frame);const d=drawn[0];spots.push(seen.map(h=>[h.x,h.y]))
  for(const d of drawn){peak=Math.max(peak,d.big);if(d.big>.5)grown+=frame;miss=Math.max(miss,Math.hypot((d.pt[4][0]+d.pt[8][0])/2-d.at[0],(d.pt[4][1]+d.pt[8][1])/2-d.at[1]))}bigs.push(d?.big||0)}
 const rest=(ms,x=426,y=196,c)=>{for(let e=t+ms;t<e;)go([x,y,c])}
 // hz: how often back and forth each second. size: pixels to each side
 const shake=(ms,hz,size,c,tilt=0)=>{const s=t;while(t<s+ms){const d=size*Math.sin((t-s)/1000*hz*2*Math.PI);go([426+d*Math.cos(tilt),196+d*Math.sin(tilt),c])}}
 let seed=7;const rnd=()=>(seed=seed*16807%2147483647)/2147483647-.5
 rest(600)
 if(name==='wiggle'){shake(1100,3.5,40);rest(1600)}
 if(name==='slanted'){shake(1100,3,45,false,.8);rest(1600)}
 if(name==='drawing'){shake(1100,3.5,40);trace();return {bigs}}
 if(name==='pinched')shake(1500,3.5,40,true)
 if(name==='slow')shake(3000,1,90)
 if(name==='jitter')for(let i=0;i<90;i++)go([426+16*rnd(),196+16*rnd()])
 if(name==='jumping')for(let i=0;i<40;i++)go([426+(i%2?45:0),196])
 if(name==='reach')for(const [x,y] of [[700,90],[650,110],[200,300],[230,280],[426,196]]){const a=seen[0].root.x,b=seen[0].root.y;for(let i=1;i<=8;i++)go([a+(x-a)*i/8,b+(y-b)*i/8]);rest(150,x,y)}
 if(name==='wave'){for(const x of [650,200,426]){const a=seen[0].root.x;for(let i=1;i<=6;i++)go([a+(x-a)*i/6,196])}rest(500)}
 if(name==='clap'||name==='applause'){for(let n=0;n<(name==='clap'?1:6);n++){for(let i=0;i<=4;i++)go([200+i*50,196],[650-i*50,196]);for(let i=4;i>=0;i--)go([200+i*50,196],[650-i*50,196])}rest(400)}
 if(name==='then pinch'){shake(1100,3.5,40);const was=bigs.at(-1);for(let i=0;i<4;i++)go([426,196,true]);const now=bigs.at(-1);rest(300);return {was,now,peak,bigs}}
 return {peak,grown,miss,end:bigs.at(-1),spots,bigs}
}
window.drained=()=>!sending&&!line.length
"""
html = Path("room/index.html").read_text().replace("function watch(now){", DRIVER + "\nfunction watch(now){", 1)
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))

    def run(name, frame=46, off=False, hands_off=False, calm=False, shot=None, body=None):
        page = browser.new_context(viewport={"width": 852, "height": 393}, service_workers="block",
                                   reduced_motion="reduce" if calm else "no-preference").new_page()
        events, errors, posts = [], [], []
        page.on("pageerror", lambda e: errors.append(str(e)))

        def answer(route):
            url = route.request.url
            if url == "http://127.0.0.1/":
                return route.fulfill(content_type="text/html", body=body or html)
            if url.endswith("/mouse"):
                events.append(route.request.post_data_json)
                return route.fulfill(json={})
            if url.endswith("/mirror") and route.request.method == "POST":
                posts.append(route.request.post_data_json)
                return route.fulfill(json={"watching": True})
            route.fulfill(status=404)
        page.route("**/*", answer)
        page.goto("http://127.0.0.1/")
        got = page.evaluate("a=>play(...a)", [name, frame, off, hands_off])
        page.wait_for_function("drained()")
        if shot:
            page.wait_for_timeout(300)
            page.screenshot(path=shot)
        assert not errors, errors
        page.close()
        return got, [e["kind"] for e in events if e["kind"] != "move"], posts

    for frame in (33, 46, 60):
        for name in ("wiggle", "slanted"):
            got, clicks, _ = run(name, frame)
            print(name, frame, "ms, large for", got["grown"], "ms")
            assert got["peak"] == 1 and got["end"] == 0 and 700 < got["grown"] < 2300 and got["miss"] < .5 and not clicks, (got, clicks)
            still, _, _ = run(name, frame, off=True)
            assert still["peak"] == 0 and still["spots"] == got["spots"], "the pointer itself moved differently"
        for name in ("pinched", "slow", "jitter", "jumping", "reach", "wave", "clap", "applause"):
            got, _, _ = run(name, frame)
            assert got["peak"] == 0, (name, frame, got["bigs"])
    print("nothing from: pinched, slow, jitter, jumping, reach, wave, clap, applause")
    for name in ("clap", "applause"):
        assert run(name, hands_off=True)[0]["peak"] == 0, name + " with control off"
    assert run("wiggle", hands_off=True)[0]["peak"] == 1
    got, clicks, _ = run("then pinch")
    assert got["was"] > .5 and got["now"] == 0 and clicks == ["click"], (got, clicks)
    got = run("wiggle", calm=True)[0]
    assert set(got["bigs"]) == {0, 1}, got["bigs"]

    # the live view on the PC draws the same
    sent = html.replace("<script>", "<script>window.spliceMirror='m';</script><script>", 1)
    got, _, posts = run("drawing", shot=os.getenv("SHOT", "/tmp/find.png"), body=sent)
    assert any(h["big"] == 1 for v in posts for h in v.get("hands", [])), json.dumps(posts)[:600]
    page = browser.new_page(viewport={"width": 852, "height": 393})
    ring = "h=>{drawn=[h];let r=0;const a=CanvasRenderingContext2D.prototype,o=a.arc;a.arc=function(x,y,n,...k){r=n;return o.call(this,x,y,n,...k)};trace();a.arc=o;return r}"
    page.route("**/*", lambda r: r.fulfill(content_type="text/html", body=html.replace("window.drained=", "window.ring=" + ring + "\nwindow.drained=", 1)) if r.request.url == "http://127.0.0.1/" else r.fulfill(status=404))
    page.goto("http://127.0.0.1/")
    hand = next(h for v in posts for h in v.get("hands", []) if h["big"] == 1)
    assert page.evaluate("h=>ring(h)", hand) == 61 and page.evaluate("h=>ring(h)", {**hand, "big": 0}) == 15
    del hand["big"]
    assert page.evaluate("h=>ring(h)", hand) == 15, "an older phone page"
    browser.close()
print("Find the pointer passed")
