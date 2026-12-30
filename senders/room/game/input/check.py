"""Run from senders with Playwright. RULES can point to a separate rules checkout."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

rules = Path(os.getenv("RULES", "room/game/rules"))
html = Path("room/index.html").read_text().replace("function watch(now){", """
window.testSky={readHands,turned,tell,setShade,openSky,closeSky,
 setup(){
  handed=1;active=true;moving=true;facing='user';reachMargin=0
  Object.defineProperties($('cam'),{videoWidth:{value:852},videoHeight:{value:393}})
 },get sky(){return sky}}
function watch(now){""")
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"),args=["--enable-unsafe-swiftshader"])
    page = browser.new_page(viewport={"width":852,"height":393},has_touch=True)
    errors, requests = [], []
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.on("console",lambda e: print(e.text[:180]) if e.type=="warning" else None)
    page.add_init_script("window.spliceLive=true;window.spliceControl='synthetic';window.spliceApps=true")
    def route(r):
        path = r.request.url.split("127.0.0.1/")[1]
        requests.append(path)
        if not path:
            r.fulfill(content_type="text/html",body=html)
        elif path.startswith("game/"):
            file = rules / path.split("/")[-1] if path.startswith("game/rules/") else Path("room") / path
            body = file.read_text()
            if path.endswith("/sky.js"):
                body = body.replace("return {input,turn,dispose", "return {input,turn,project,state,land,get yaw(){return yaw},get aim(){return aim},dispose")
            r.fulfill(content_type="text/javascript",body=body)
        else:
            r.fulfill(status=404)
    page.route("**/*",route)
    page.goto("http://127.0.0.1/")
    print(errors)
    page.evaluate("testSky.setup()")
    assert not any("game/" in x for x in requests)
    page.locator("#apps").click(timeout=2500)
    page.locator("#games").click(timeout=2500)
    page.wait_for_timeout(1200)
    print(errors,page.locator("#sky").inner_text())
    page.screenshot(path="/tmp/game.png")
    print(page.evaluate("testSky.sky.view.project()"))
    requests.clear()
    page.evaluate("""()=>{
      window.v=testSky.sky.view
      window.t=performance.now()
      window.pose=(x,y,kind,n=1)=>{
        for(let j=0;j<n;j++){
          const m=Array.from({length:21},()=>({x:1-x/852,y:y/393,z:0}))
          m[0].y+=.16;m[5].x-=.04;m[17].x+=.04;m[20].y+=.15
          const g=kind==='closed'?.005:.04
          m[4].x-=g;m[8].x+=g
          m.side={categoryName:'Right',score:1}
          if(kind==='exit'){
            m[20]={...m[4]};m[8].y-=.16;m[12].y-=.18;m[16].y-=.19
          }
          testSky.readHands(kind==='lost'?[]:[m],t+=33)
        }
      }
      window.pull=()=>{
        const {x,y}=v.project()
        pose(x,y,'open',18);pose(x,y,'closed',4)
        for(let i=1;i<=8;i++)pose(x+4*i,y+8*i,'closed')
        pose(x+32,y+64,'closed',6)
        if(!v.aim)throw Error('no preview')
      }
      testSky.tell('click',{x:.5,y:.5})
      testSky.tell('tabstart',{x:.5,y:.5})
      testSky.turned({alpha:0,beta:90,gamma:0})
    }""")
    page.wait_for_timeout(120)
    yaw=page.evaluate("v.yaw")
    page.evaluate("testSky.turned({alpha:30,beta:90,gamma:0})")
    page.wait_for_function("y=>Math.abs(y-v.yaw)>.01",arg=yaw)
    frozen=page.evaluate("()=>{pull();testSky.turned({alpha:65,beta:90,gamma:0});return v.yaw}")
    page.wait_for_timeout(220)
    assert page.evaluate("v.yaw") == frozen
    assert page.evaluate("""()=>{
      const {x,y}=v.project()
      pose(x,y,'closed',16);pose(x,y,'open')
      return !v.aim && v.state.phase==='aim'
    }""")
    assert page.evaluate("""()=>{
      pull();pose(0,0,'lost',10);pose(425,235,'open')
      return !v.aim && v.state.phase==='aim'
    }""")
    page.locator("#sky footer button").nth(1).tap()
    assert page.evaluate("v.state.units[0].weapon")=="grenade"
    assert page.evaluate("""()=>{
      pull();const a=v.aim
      pose(510,290,'closed');pose(540,290,'open')
      return v.state.phase==='shot' && Math.abs(Math.atan2(v.state.shots[0].vx,v.state.shots[0].vz)-a.yaw)<.08
    }""")
    page.keyboard.press("A")
    page.wait_for_timeout(300)
    assert not [x for x in requests if x.startswith(("mouse","key","typ","frame/","preview"))],requests
    page.evaluate("pose(426,200,'exit',6)")
    assert not page.locator("#sky").count()
    page.wait_for_timeout(850)
    assert any(x.startswith('frame/') for x in requests),requests
    page.evaluate("testSky.openSky()")
    page.wait_for_function("!!testSky.sky.view")
    page.locator("#sky header button").last.tap()
    assert page.locator("#shade").is_visible()
    assert not page.locator("#sky").count()
    assert not errors,errors
    print("Sky Lobbers browser checks passed")
