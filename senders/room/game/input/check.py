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
function watch(now){""").replace("module.mount(panel,{message:", "module.mount(panel,{test:!!window.testMode,message:")
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"),args=["--enable-unsafe-swiftshader"])
    page = browser.new_page(viewport={"width":852,"height":393},has_touch=True)
    page.set_default_timeout(120000)  # Software WebGL can take seconds per frame.
    # On CPU-only runners the input suite can skip pixel shading. Three still
    # submits every draw, including shadows. Keep screenshots on the normal path.
    # Aim from behind the operator, who is then on the screen to pull. First person has its own check below.
    page.add_init_script("if (!localStorage.getItem('splice-sky-view')) localStorage.setItem('splice-sky-view','{\"first\":false}')")
    if os.getenv("INPUT_ONLY") and not os.getenv("SHOT"):
        page.add_init_script("""{
          const get=HTMLCanvasElement.prototype.getContext
          HTMLCanvasElement.prototype.getContext=function(type,...args) {
            const context=get.call(this,type,...args)
            if (type==='webgl2' && context) context.enable(context.RASTERIZER_DISCARD)
            return context
          }
        }""")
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
                body = body.replace("return {input,turn,dispose", "return {input,turn,get unit(){return unit()},rig,scout,project,renderer,scene,camera,audio,get state(){return state},get land(){return land},get yaw(){return rig.yaw},get aim(){return aim},dispose")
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
    page.locator("#sky .edit").tap()
    field=page.locator("#sky .editor input")
    field.fill("4294967296")
    field.press("Enter")
    assert page.locator("#sky .use").is_disabled()
    field.press("Escape")
    assert page.locator("#sky .start").is_visible()
    page.locator("#sky .start").tap()
    def action(name):
        return page.locator(f'#sky [data-do="{name}"]')
    page.evaluate("window.v=testSky.sky.view")
    assert not page.locator("#sky .crt").is_visible()
    page.wait_for_function("!document.querySelector('#sky [data-do=lay]').disabled")
    action("lay").tap()
    page.wait_for_function("!!v.aim")
    def layout(width,height):
        page.set_viewport_size(dict(width=width,height=height))
        page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true))))")
        assert page.evaluate("""()=>{
          const visible=e=>e.offsetWidth && getComputedStyle(e).visibility==='visible'
          const controls=[...document.querySelectorAll('#sky button,#sky .wrist')].filter(visible)
          const instruments=[...document.querySelectorAll('#sky output,#sky .fcs,#sky .peek,#sky .mark')].filter(visible)
          const boxes=[...controls,...instruments].map(e=>e.getBoundingClientRect())
          return boxes.every((b,i)=>b.left>=0 && b.top>=0 && b.bottom<=innerHeight && b.right<=innerWidth &&
            (i>=controls.length || b.width>=40 && b.height>=40) &&
            boxes.slice(0,i).every(a=>a.right<=b.left || b.right<=a.left || a.bottom<=b.top || b.bottom<=a.top))
        }"""), (width,height)
    for size in [(390,844),(320,568),(320,740),(1280,800),(844,390),(852,393)]:
        layout(*size)
    power=page.evaluate("v.aim.power")
    page.locator('#sky [data-lay="power+"]').tap()
    assert page.evaluate("v.aim.power")>power
    pitch=page.evaluate("v.aim.pitch")
    page.locator("#sky canvas").first.dispatch_event("wheel",{"deltaY":-60})
    assert page.evaluate("v.aim.pitch")>pitch
    # Exercise key taps shorter than a frame and both wheel axes.
    page.evaluate("""()=>{
      const key=(code,shiftKey=false)=>{
        for (const type of ['keydown','keyup']) {
          const event=new KeyboardEvent(type,{code,shiftKey,cancelable:true})
          window.dispatchEvent(event)
          if (type==='keydown' && !event.defaultPrevented) throw Error(code)
        }
      }
      for (const [code,axis,sign] of [['ArrowLeft','yaw',1],['ArrowRight','yaw',-1],
          ['ArrowUp','pitch',1],['ArrowDown','pitch',-1],['Minus','power',-1],
          ['Equal','power',1],['NumpadAdd','power',1],['NumpadSubtract','power',-1]]) {
        const before=v.aim[axis]
        key(code)
        const moved=(v.aim[axis]-before)*sign
        key(code,true)
        const fine=(v.aim[axis]-before)*sign-moved
        if (!(moved>fine && fine>0)) throw Error(code)
      }
      const power=v.aim.power
      v.renderer.domElement.dispatchEvent(new WheelEvent('wheel',{deltaY:60,shiftKey:true}))
      if (!(v.aim.power<power)) throw Error('charge wheel')
      for (const code of ['KeyF','KeyV','KeyM','KeyN','KeyR']) {
        const value=()=>code==='KeyN'?v.audio.on:code==='KeyR'?v.scout.flying:
          JSON.parse(localStorage.getItem('splice-sky-view'))?.[({KeyF:'follow',KeyM:'map',KeyV:'lock'})[code]]
        const initial=value()
        key(code)
        const changed=value()
        key(code)
        if (changed===value() || initial!==undefined && value()!==initial) throw Error(code)
      }
      for (const code of ['KeyW','KeyA','KeyS','KeyD']) key(code)
      v.rig.slide(100,0,390)
      key('KeyC')
      if (v.rig.panned) throw Error('centre')
      for (const [i,b] of [...document.querySelectorAll('#sky footer button:not([hidden])')].entries()) {
        key('Digit'+((i+1)%10))
        if (v.state.units[0].weapon!==b.dataset.weapon) throw Error(b.dataset.weapon)
      }
      key('Digit1')
    }""")
    page.keyboard.press("Escape")
    assert page.evaluate("!!testSky.sky && !v.aim")
    page.keyboard.press("g")
    page.locator("#sky .leave").tap()
    assert page.evaluate("!v.aim")
    for key,unit in [("e","a2"),("q","a1")]:
        page.keyboard.press(key)
        page.wait_for_function("id=>v.state.active===id",arg=unit)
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
    page.evaluate("""()=>{
      for(const key of ['map','lock','follow','quieter'])
        document.querySelector('#sky [data-do='+key+']').click()
    }""")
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
    assert page.evaluate("!v.rig.follow && v.rig.lock && v.audio.volume===.6 && document.querySelector('#sky .wrist').hidden")
    page.evaluate("""()=>{
      for(const key of ['map','lock','follow','louder'])
        document.querySelector('#sky [data-do='+key+']').click()
    }""")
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
    assert 0<info["calls"]<150,info
    # Sound is on after a tap and can be switched off. A friend can play red.
    assert page.evaluate("v.audio.on")
    action("system").tap()
    action("sound").tap()
    assert not page.evaluate("v.audio.on")
    for name in ("Normal","Hard","2 players"):
        action("level").tap()
        assert action("level").inner_text()==name
    memory="v.renderer.info.memory.geometries"
    before=page.evaluate(memory)
    for trigger in ("Space","Enter","touch",None):
        if not action("new").is_visible(): action("system").tap()
        action("new").tap()
        if trigger=="touch":
            page.locator("#sky .edit").tap()
            field.fill("42")
            field.press("Enter")
            page.locator("#sky .use").tap()
        page.locator("#sky .start").tap()
        page.wait_for_function("v.state.phase==='aim' && !document.querySelector('#sky [data-do=lay]').disabled")
        assert page.evaluate("v.state.seed")==(42 if trigger=="touch" else 7)
        if trigger:
            action("lay").tap()
            if trigger=="touch":
                page.locator("#sky .shoot").tap()
            else:
                page.keyboard.press(trigger)
            page.wait_for_function("v.state.phase!=='aim' || v.state.turn>1")
    assert page.evaluate(memory)<before+40
    page.wait_for_function("v.state.phase==='aim'")
    assert page.evaluate("v.state.teams.every(t=>!t.computer)")
    # Jet pack: arm it, tap ground near the unit, and it flies there. Tapping empty sky changes nothing.
    assert not action("jet").is_visible()      # only with a delivered jet pack
    page.evaluate("v.state.units.forEach(u=>{u.kit.jet=1;u.jets=3})")
    page.wait_for_timeout(300)
    action("jet").tap()
    page.wait_for_timeout(400)
    assert action("jet").get_attribute("aria-pressed")=="true"
    page.wait_for_timeout(1500)
    for dx,dy in ((70,30),(-70,30),(0,70),(110,0),(-110,0),(60,70),(-60,70)):
        x,y=page.evaluate("()=>{const p=v.project();return [p.x,p.y]}")
        page.touchscreen.tap(x+dx,y+dy)
        page.wait_for_timeout(60)
        if page.evaluate("v.state.jet"): break
    page.wait_for_function("!v.state.jet && v.state.units.some(u=>u.jets===2)")
    assert action("jet").get_attribute("aria-pressed")=="false"
    side=page.evaluate("v.state.active[0]")
    action("end").tap()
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
    page.evaluate("testSky.closeSky()")
    page.evaluate("window.testMode=true;testSky.openSky()")
    page.wait_for_function("!!testSky.sky.view")
    page.evaluate("window.v=testSky.sky.view")
    assert page.evaluate("v.state.test && v.state.units.every(u=>u.kit.jet)")
    # First person is a switch: on moves the camera to the eyes and a drag turns the gun, off goes back.
    page.set_viewport_size({"width":844,"height":390})
    action("lay").tap()
    far="Math.hypot(v.camera.position.x-v.unit.x,v.camera.position.z-v.unit.z)"
    page.wait_for_function(far+">2")
    page.locator("#sky .eye").tap()
    page.wait_for_function(far+"<.3")
    assert page.locator("#sky .eye").get_attribute("aria-pressed")=="true"
    yaw=page.evaluate("v.aim.yaw")
    page.mouse.move(420,150); page.mouse.down(); page.mouse.move(470,150,steps=5); page.mouse.up()
    assert page.evaluate("v.aim.yaw")<yaw-.1
    page.locator("#sky .eye").tap()
    page.wait_for_function(far+">2")
    page.keyboard.press("Escape")
    for size in [(320,568),(390,844),(844,390)]:
        layout(*size)
        assert page.locator("#sky .clock").inner_text()=="∞"
        action("lay").tap()
        layout(*size)
        page.keyboard.press("Escape")
    page.locator("#sky header button").last.tap()
    assert page.locator("#shade").is_visible()
    assert not page.locator("#sky").count()
    assert not errors,errors
    assert 0<info["triangles"]<165000,info
    print("Sky Lobbers browser checks passed")
