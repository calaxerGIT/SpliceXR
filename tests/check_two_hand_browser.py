"""Run with Playwright Chromium. All requests intercepted, no server or camera."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

driver = """
window.checkReach=()=>{
 const b=room.getBoundingClientRect()
 const point=(x,y)=>({x:b.left+x*b.width,y:b.top+y*b.height})
 const check=(x,y,tx,ty)=>{
  const p=handCursor(point(x,y)),target=point(tx,ty)
  if(Math.hypot(p.x-target.x,p.y-target.y)>3)throw Error(JSON.stringify([p,target]))
 }
 facing='user'
 for(const x of [0,1])for(const y of [0,1])check(.16+.68*x,.16+.68*y,x,y)
 check(.5,.5,.5,.5);check(.35,.6,.35,.6)
 facing='environment';check(.16,.84,.16,.84)
 facing='user';reachSlider.value='0';reachSlider.oninput();reachSlider.onchange()
 check(.16,.84,.16,.84)
}
window.testPair=(mode)=>{
 window.spliceControl='synthetic'
 handed=2;active=true;facing='user'
 Object.defineProperties($('cam'),{videoWidth:{value:852},videoHeight:{value:393}})
 openOne(0)
 S[cur].live=S[cur].g.canvas
 function hand(x,closed,y=196){
  const m=Array.from({length:21},()=>({x:1-x/852,y:y/393,z:0}))
  m[0].y+=.16;m[5].x-=.04;m[17].x+=.04;m[20].y+=.15
  const gap=closed ? .005 : .04
  m[4].x-=gap;m[8].x+=gap
  return m
 }
 const frame=(t,a,b,x=270,z=582,y=196)=>{
  const pair=[hand(x,a,y),hand(z,b,y)]
  if(mode==='lost'&&t===100)pair.pop()
  readHands(t===100?pair.reverse():pair,1000+t)
 }
 if(mode.startsWith('turn')){
  // A low hand rotates during closure. Use the real page's hidden() guard.
  const sample=(t,closed)=>{
   const m=hand(310,closed,298)
   if(closed)m[0].x+=.12
   if(mode!=='turn-no-depth'){
    const w=m.world=m.map(p=>({...p}))
    w[5]={x:0,y:0,z:0};w[17]={x:.08,y:0,z:0}
    w[8]={x:0,y:closed&&mode!=='turn-straight'?.05:.08,z:0}
    w[4]={x:closed?.006:.064,y:w[8].y,z:mode==='turn-overlap'&&closed?.04:0}
   }
   readHands([m],1000+t)
   return seen[0].pin
  }
  sample(0,false)
  if(sample(50,true))throw Error('single ambiguous frame triggered a press')
  if(mode==='turn-lost')readHands([],1075)
  const confirmed=sample(100,true)
  sample(150,false)
  return {confirmed}
 }
 frame(0,false,false)
 frame(50,true,true)
 if(mode==='shade')setShade(true)
 if(mode==='scroll')frame(100,true,true,270,582,270)
 else if(mode==='zoom')frame(100,true,true,180,672)
 else frame(100,true,mode!=='right-first')
 if(mode==='limit'||mode==='late'){
  for(const time of [150,200,250])frame(time,true,true)
  frame(mode==='limit'?300:301,false,false)
 }else frame(150,false,false)
 return {scale:sz,hidden:shade}
}
window.drained=()=>!sending&&!line.length
"""
html = (Path(__file__).resolve().parents[1] / "senders/room/index.html").read_text()
html = html.replace("function watch(now){", driver + "\nfunction watch(now){")
base = "http://127.0.0.1/"
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    for mode in ("both", "right-first", "lost", "scroll", "zoom", "shade", "limit", "late", "failure",
                 "turn", "turn-overlap", "turn-straight", "turn-no-depth", "turn-lost"):
        page = browser.new_page(viewport={"width": 852, "height": 393}, service_workers="block")
        events, errors = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))

        def intercept(route):
            req = route.request
            if req.url == base:
                route.fulfill(content_type="text/html", body=html)
            elif req.url == base + "mouse":
                assert req.method == "POST" and req.headers.get("x-splice-control") == "synthetic"
                events.append(req.post_data_json)
                if mode == "failure" and events[-1]["kind"] == "click":
                    route.fulfill(status=503, json={})
                else:
                    route.fulfill(json={})
            else:
                route.fulfill(status=404)

        page.route("**/*", intercept)
        page.goto(base)
        state = page.evaluate("mode=>testPair(mode)", mode)
        page.wait_for_function("drained()")
        actions = [e for e in events if e["kind"] != "move"]
        print(mode, actions, state)
        assert not errors, errors
        if mode.startswith("turn"):
            assert state["confirmed"] == (mode == "turn")
            assert [e["kind"] for e in actions] == (["click"] if mode == "turn" else [])
            page.close()
            continue
        if mode in ("both", "right-first", "limit"):
            assert [e["kind"] for e in actions] == ["click", "click"]
            a, b = actions
            assert a["slot"] == b["slot"] == 0
            assert (a["x"] < .5 < b["x"] if mode != "right-first" else b["x"] < .5 < a["x"])
        elif mode == "failure":
            assert [e["kind"] for e in actions] == ["click"]
        elif mode == "scroll":
            assert [e["kind"] for e in actions] == ["scroll"]
        else:
            assert not actions
        if mode == "zoom":
            assert state["scale"] > 1
        if mode == "shade":
            assert state["hidden"]
        page.close()
    for width, height in [(852,393),(393,852)]:
        page = browser.new_page(viewport={"width": width, "height": height})
        page.route("**/*", intercept)
        page.goto(base)
        page.evaluate("checkReach()")
        page.reload()
        assert page.locator("#handReach").input_value() == "0"
        page.close()
        print("Reach, direct mode and persistence passed", width, height)
    browser.close()
