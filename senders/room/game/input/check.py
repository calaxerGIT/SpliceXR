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
 },get sky(){return sky},get active(){return sky?.enabled??active},
 camera(x,y){
   const {width,height}=room.getBoundingClientRect()
   const k=Math.max(width/852,height/393)
   return [426+(x/852-.5)*width/k,196.5+(y/393-.5)*height/k]
 }}
function watch(now){""")
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"),args=["--enable-unsafe-swiftshader"])
    page = browser.new_page(viewport={"width":852,"height":393},has_touch=True)
    errors, requests = [], []
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.on("console",lambda e: print(e.text[:180]) if e.type=="warning" else None)
    page.add_init_script("localStorage.setItem('splice-sky-armory',JSON.stringify({levels:{digger:1},picks:['grenade','digger']}));window.spliceLive=true;window.spliceControl='synthetic';window.spliceApps=true")
    def route(r):
        path = r.request.url.split("127.0.0.1/")[1]
        requests.append(path)
        if not path:
            r.fulfill(content_type="text/html",body=html)
        elif path.startswith("game/"):
            file = rules / path.split("/")[-1] if path.startswith("game/rules/") else Path("room") / path
            body = file.read_text()
            if path.endswith("/sky.js"):
                # Stable terrain only in this fixture. Real games use fresh seeds.
                body = body.replace("crypto.getRandomValues(new Uint32Array(1))[0]", "7")
                body = body.replace("return {input,turn,dispose", "return {input,turn,project,renderer,scene,camera,audio,get state(){return state},get land(){return land},get yaw(){return yaw},get aim(){return aim},dispose")
            r.fulfill(content_type="text/javascript",body=body)
        else:
            r.fulfill(status=404)
    page.route("**/*",route)
    page.goto("http://127.0.0.1/")
    page.evaluate("testSky.setup()")
    assert not any("game/" in x for x in requests)
    page.locator("#apps").click(timeout=2500)
    page.locator("#games").click(timeout=2500)
    page.wait_for_timeout(1200)
    assert not errors,errors
    if os.getenv("SHOT"):
        page.screenshot(path=os.environ["SHOT"])
    page.wait_for_function("!!testSky.sky.view")
    page.locator("#sky .start").tap()
    requests.clear()
    page.evaluate("""()=>{
      window.v=testSky.sky.view
      window.t=performance.now()
      window.pose=(x,y,kind,n=1)=>{
        ;[x,y]=testSky.camera(x,y)
        for(let j=0;j<n;j++){
          const m=Array.from({length:21},()=>({x:1-x/852,y:y/393,z:0}))
          m[0].y+=.16;m[5].x-=.04;m[17].x+=.04;m[20].y+=.15
          const g=kind==='closed'?.005:.04
          m[4].x-=g;m[8].x+=g
          m.side={categoryName:'Right',score:1}
          if(kind==='middle')m[12].y-=.18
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
    assert page.evaluate("""()=>{
      pose(426,200,'middle',10)
      if(testSky.active)return false
      pose(426,200,'lost',16)
      pose(426,200,'middle',10)
      return testSky.active
    }""")
    assert page.evaluate("""()=>{
      pose(426,200,'lost',15)
      const b=document.querySelector('#sky [data-weapon=digger]').getBoundingClientRect()
      const x=b.left+b.width/2,y=b.top+b.height/2
      pose(x,y,'open',15);pose(x,y,'closed',5);pose(x,y,'open')
      return v.state.units[0].weapon==='digger'
    }""")
    page.locator("#sky [data-weapon=grenade]").tap()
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
    page.emulate_media(reduced_motion="reduce")
    page.evaluate("testSky.openSky()")
    page.wait_for_function("!!testSky.sky.view")
    page.locator("#sky .start").tap()
    # Touch walk, pull, return to cancel, then fire into nearby ground.
    page.evaluate("window.v=testSky.sky.view")
    page.touchscreen.tap(355,242)
    page.wait_for_function("v.state.walkLeft<10")
    page.wait_for_timeout(1100)
    def drag(deltas):
        page.evaluate("""deltas=>{
          const canvas=document.querySelector('#sky canvas')
          const {x,y}=v.project()
          const send=(type,dx,dy)=>canvas.dispatchEvent(new PointerEvent(type,{
            pointerId:21,pointerType:'touch',clientX:x+dx,clientY:y+dy
          }))
          canvas.setPointerCapture=()=>{}
          send('pointerdown',0,0)
          for(const [dx,dy] of deltas)send('pointermove',dx,dy)
          send('pointerup',0,0)
        }""",deltas)
    drag([[30,58],[0,0]])
    assert page.evaluate("v.state.phase==='aim'")
    # Another operator takes the turn, but not after a walk.
    picks=page.locator("#sky .squad button:visible")
    assert picks.count()==4 and picks.nth(0).get_attribute("aria-pressed")=="true"
    picks.nth(2).tap()
    page.wait_for_timeout(200)
    assert page.evaluate("v.state.active")=="a1"
    page.evaluate("()=>{window.gone=v.state.walkLeft;v.state.walkLeft=10;v.state.target=v.state.route=null}")
    picks.nth(2).tap()
    page.wait_for_function("v.state.active==='a3'")
    picks.nth(0).tap()
    page.wait_for_function("v.state.active==='a1'")
    page.evaluate("v.state.walkLeft=gone")
    page.wait_for_timeout(900)
    # The ring starts a shot anywhere on it, also through a wall, and is drawn there too.
    assert page.evaluate('''()=>{
      let ring
      v.scene.traverse(o=>{if(o.material?.depthFunc===6)ring=o.parent})
      const p=ring.position.clone();p.x+=.72*Math.cos(v.yaw);p.z-=.72*Math.sin(v.yaw)
      p.project(v.camera)
      const c=v.renderer.domElement,x=(p.x+1)*c.clientWidth/2,y=(1-p.y)*c.clientHeight/2
      v.input.begin(9,x,y,0)
      const held=v.input.frozen()
      v.input.cancel()
      return held
    }''')
    # The joystick walks while it is held and stops when it is let go.
    r=page.locator("#sky .stick").bounding_box()
    left,spot=page.evaluate("[v.state.walkLeft,[v.state.units[0].x,v.state.units[0].z]]")
    page.evaluate("([x,y])=>{v.input.begin(7,x,y-34,0);v.input.move(7,x,y-34,10)}",[r["x"]+48,r["y"]+48])
    page.wait_for_function("left=>v.state.walkLeft<left-.5",arg=left)
    page.evaluate("v.input.end(7,900)")
    page.wait_for_timeout(400)
    left=page.evaluate("v.state.walkLeft")
    page.wait_for_timeout(400)
    assert page.evaluate("v.state.walkLeft")==left and page.evaluate("v.state.phase==='aim'")
    # Dragging on to the cancel button, or a second finger, drops the shot.
    assert not page.locator("#sky .drop").is_visible()
    page.evaluate("()=>{const {x,y}=v.project();v.input.begin(5,x,y,0);v.input.move(5,x+30,y+58,10)}")
    page.wait_for_timeout(200)
    assert page.locator("#sky .peek").is_visible() and page.locator("#sky .peek b").inner_text()       # the window on the target
    box=page.locator("#sky .drop").bounding_box()
    page.evaluate("([x,y])=>{v.input.move(5,x,y,20);v.input.end(5,30)}",[box["x"]+box["width"]/2,box["y"]+box["height"]/2])
    assert page.evaluate("v.state.phase==='aim' && !v.input.frozen()")
    page.evaluate("()=>{const {x,y}=v.project();v.input.begin(5,x,y,0);v.input.move(5,x+30,y+58,10);document.querySelector('#sky canvas').dispatchEvent(new PointerEvent('pointerdown',{pointerId:6}));v.input.end(5,30)}")
    assert page.evaluate("v.state.phase==='aim' && !v.input.frozen()")
    page.wait_for_timeout(200)
    assert not page.locator("#sky .peek").is_visible()
    assert not page.locator("#sky .drop").is_visible()
    page.evaluate("""()=>{
      window.before=new Map(v.land.meshes)
      window.changed=[]
      const build=v.land.rebuild
      v.land.rebuild=id=>{changed.push(id);build(id)}
    }""")
    drag([[0,-34]])
    page.wait_for_function("changed.length>0")
    assert page.evaluate("""()=>changed.length<240 &&
      [...before].every(([i,m])=>changed.includes(i) || v.land.meshes.get(i)===m)""")
    page.wait_for_function("v.state.turn>1")
    print(page.locator('#sky output').inner_text(), 'rebuilt',page.evaluate('changed.length'))
    info=page.evaluate("({calls:v.renderer.info.render.calls,triangles:v.renderer.info.render.triangles})")
    print(info)
    assert info["calls"]<150 and info["triangles"]<165000,info
    # Sound is on after a tap and can be switched off. A friend can play red.
    assert page.evaluate("v.audio.on")
    menu=page.locator("#sky nav button")
    order=dict(jet=0,level=1,end=2,new=3,sound=4)
    menu.nth(order["sound"]).tap()
    assert not page.evaluate("v.audio.on")
    for name in ("Normal","Hard","2 players"):
        menu.nth(order["level"]).tap()
        assert menu.nth(order["level"]).inner_text()==name
    memory="v.renderer.info.memory.geometries"
    before=page.evaluate(memory)
    for _ in range(4):
        menu.nth(order["new"]).tap()
        page.locator("#sky .start").tap()
        page.wait_for_timeout(120)
    assert page.evaluate(memory)<before+40
    page.wait_for_function("v.state.phase==='aim'")
    assert page.evaluate("v.state.teams.every(t=>!t.computer)")
    # Jet pack: arm it, tap ground near the unit, and it flies there. Tapping empty sky changes nothing.
    assert not menu.nth(order["jet"]).is_visible()      # only with a delivered jet pack
    page.evaluate("v.state.units.forEach(u=>{u.kit.jet=1;u.jets=3})")
    page.wait_for_timeout(300)
    menu.nth(order["jet"]).tap()
    page.wait_for_timeout(400)
    assert menu.nth(order["jet"]).get_attribute("aria-pressed")=="true"
    page.wait_for_timeout(1500)
    for dx,dy in ((70,30),(-70,30),(0,70),(110,0),(-110,0),(60,70),(-60,70)):
        x,y=page.evaluate("()=>{const p=v.project();return [p.x,p.y]}")
        page.touchscreen.tap(x+dx,y+dy)
        page.wait_for_timeout(60)
        if page.evaluate("v.state.jet"): break
    page.wait_for_function("!v.state.jet && v.state.units.some(u=>u.jets===2)")
    assert menu.nth(order["jet"]).get_attribute("aria-pressed")=="false"
    side=page.evaluate("v.state.active[0]")
    menu.nth(order["end"]).tap()
    page.wait_for_function("s=>v.state.phase==='aim' && v.state.active[0]!==s",arg=side)
    assert "Pass the phone" in page.locator("#sky aside").inner_text()
    drag([[0,60]])
    page.wait_for_function("v.state.phase!=='aim'")
    page.set_viewport_size({"width":393,"height":852})
    page.wait_for_function("document.querySelector('#sky canvas').clientWidth===393")
    assert page.evaluate("""()=>[...document.querySelectorAll('#sky button,#sky output')].every(b=>{
      const r=b.getBoundingClientRect()
      return r.left>=0 && r.right<=393
    })""")
    page.locator("#sky header button").last.tap()
    assert page.locator("#shade").is_visible()
    assert not page.locator("#sky").count()
    assert not errors,errors
    print("Sky Lobbers browser checks passed")
