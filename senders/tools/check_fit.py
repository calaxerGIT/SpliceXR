"""Fit to my hand: simulated hands go through the real page. Run from senders with Playwright Chromium (CHROMIUM=path,
SHOTS=folder for pictures). It cannot stand in for a real hand or a real iPhone."""
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

DRIVER = r"""{
let clock=1e6;const real=performance.now.bind(performance)
window.sent=[];window.slow=false
window.startFit=startFit;window.hands=n=>{handed=n};window.$=id=>document.getElementById(id);window.setup=(full=true)=>{performance.now=()=>clock;watch=()=>{};wanted=active=true;facing='user';handed=2;finder={};stream={getTracks:()=>[],getVideoTracks:()=>[]}
 Object.defineProperties($('cam'),{videoWidth:{value:1280},videoHeight:{value:960}});reachSlider.value=0;updateReach()
 if(full){setFull(true);openOne(0);S[cur].live=S[cur].g.canvas;layout()}
 tell=(kind,p)=>{if(kind!=='move')sent.push(kind)};settled=0;Object.assign(sim,{x:innerWidth/2,y:innerHeight/2})}
// gap: thumb to index finger, in palm widths. x, y: where the pinch is on the page. shake: px on a full screen
window.sim={x:0,y:0,gap:1,shake:0,seed:7}
const TAU=2*Math.PI,dice=()=>{let s=sim.seed=(sim.seed*48271)%2147483647;return s/2147483647}
window.pose=(x,y,gap)=>{const b=room.getBoundingClientRect(),k=Math.max(b.width/1280,b.height/960),asp=1280/960
 const cx=1-((x-b.left-b.width/2)/(1280*k)+.5),cy=(y-b.top-b.height/2)/(960*k)+.5,m=Array.from({length:21},()=>({x:cx,y:cy+.12,z:0})),at=(i,dx,dy)=>m[i]={x:cx+dx/asp,y:cy+dy,z:0}
 at(0,0,.34);at(5,-.08,.12);at(9,-.02,.11);at(13,.03,.12);at(17,.08,.14)
 for(const[f,dx]of[[9,-.01],[13,.04],[17,.1]])for(let i=1;i<4;i++)at(f+i,dx,.12-.08*i)
 at(6,-.07,.07);at(7,-.05,.03);const palm=Math.max(Math.hypot(.02,.23)*.6,Math.hypot(.16,.02))
 at(4,-gap*palm/2,0);at(8,gap*palm/2,0);m.side={score:.9,categoryName:'Left'};return m}
window.oneShot=(hands)=>{const dt=40+20*dice();clock+=dt;const t=clock/1000,b=room.getBoundingClientRect()
 const k=Math.max(b.width/1280,b.height/960)/Math.max(innerWidth/1280,innerHeight/960),n=p=>sim.shake*k*(.8*Math.sin(TAU*5.1*t+p)+.8*Math.sin(TAU*7.3*t+2*p)+.7*(dice()+dice()-1))
 readHands(hands||[pose(sim.x+n(1),sim.y+n(4),sim.gap)],clock);return clock}
window.run=ms=>{for(const end=clock+ms;clock<end;)oneShot()}
window.ramp=(to,ms)=>{const from=sim.gap,t0=clock;while(clock<t0+ms){sim.gap=from+(to-from)*Math.min(1,(clock-t0+50)/ms);oneShot()}sim.gap=to}
window.squeeze=(low,high,hold=120)=>{ramp(low,140);run(hold);ramp(high,140);run(200)}
window.gone=ms=>{for(const end=clock+ms;clock<end;)oneShot([])}
window.skip=ms=>clock+=ms
window.vals=()=>({close:HAND.close,open:HAND.open,clear:HAND.clear,still:HAND.still,one:STEADY.one.rest,two:STEADY.two.rest,b1:STEADY.one.behind,b2:STEADY.two.behind,said:$('fitNote').textContent,fitting:!!fitting,unfit:!$('unfit').hidden,saved:localStorage.getItem('splice-hand-fit')})
window.holds=()=>seen.some(h=>h.pin||h.mouse||h.tab||h.dock)
window.fitTo=async(low,high,n=5)=>{await startFit();sim.gap=1;run(2900);for(let i=0;i<n;i++)squeeze(low,high);run(900);return vals()}
window.later=(kind)=>{if(kind==='lock')lock(true,true);if(kind==='shade')setShade(true);if(kind==='stop')$('fit').click();if(kind==='stop2')$('fitStop').click()
 if(kind==='off')handsOff();if(kind==='hide'){Object.defineProperty(document,'hidden',{value:true,configurable:true});document.dispatchEvent(new Event('visibilitychange'))}}
// How much a resting pointer moves from picture to picture, and how late it is halfway through a move, in px and ms.
window.feel=()=>{const out={rest:0,late:0};let n=0;sim.gap=1;sim.x=innerWidth/2;run(1500);let was=seen[0].x
 for(let i=0;i<300;i++){oneShot();out.rest+=(seen[0].x-was)**2;was=seen[0].x;n++}out.rest=Math.sqrt(out.rest/n)
 for(let i=0;i<15;i++){const from=innerWidth/2-100,t0=clock;let hit=0,prev=null;while(clock<t0+1200){const k=Math.min(1,(clock-t0)/300);sim.x=from+200*k*k*(3-2*k);oneShot();if(!hit&&seen[0].x>=from+100){const a=prev,b=[clock,seen[0].x];hit=a?a[0]+(from+100-a[1])/(b[1]-a[1])*(b[0]-a[0]):clock}prev=[clock,seen[0].x]}
  out.late+=(hit-t0-150)/15;sim.x=from;run(900)}
 out.small=small(20);return out}
// The whole thing with a camera, on the real clock
window.small=D=>{let sum=0;for(let i=0;i<15;i++){const from=innerWidth/2;sim.x=from;run(1200);const t0=clock;let hit=0;while(clock<t0+2000){sim.x=from+D*Math.min(1,(clock-t0)/200);oneShot();if(seen[0].x<from+D*.7)hit=0;else hit||=clock}sum+=(hit||clock)-t0-200}return sum/15}
window.live=()=>{let t0=0;load=async()=>{finder={detectForVideo:(v,now)=>{t0||=now;const t=now-t0-3300,k=t<0?1:(t%700)/700,gap=k<.2?1-k/.2:k<.45?0:k<.65?(k-.45)/.2:1;const b=room.getBoundingClientRect();const r=pose(b.left+b.width/2,b.top+b.height/2,.05+.9*gap);return{landmarks:[r],handednesses:[[{score:.9,categoryName:'Left'}]]}}}}}
}"""
INIT = "Element.prototype.requestFullscreen=undefined"
html = Path("room/index.html").read_text(encoding="utf-8").replace(
    "<style>", "<script>window.spliceControl='s'</script><style>", 1).replace("function watch(now){", DRIVER + "\nfunction watch(now){", 1)
USUAL = {"close": .3, "open": .48, "clear": .55, "still": 12, "one": .3, "two": .8, "b1": .04, "b2": .02}
SHOTS = os.getenv("SHOTS")


def usual(got):
    return all(abs(got[k] - v) < 1e-9 for k, v in USUAL.items())


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"), args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"])
    errors = []

    def fresh(size=(844, 390), full=True, saved=None, ready=True, scale=1):
        page = browser.new_context(viewport={"width": size[0], "height": size[1]}, has_touch=True, device_scale_factor=scale, service_workers="block").new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/*", lambda r: r.fulfill(content_type="text/html", body=html) if r.request.url == "http://127.0.0.1/" else r.fulfill(status=404))
        page.add_init_script(INIT)
        page.goto("http://127.0.0.1/")
        if saved is not None:
            page.evaluate("v=>localStorage.setItem('splice-hand-fit',v)", saved)
            page.reload()
        assert not errors, errors
        if ready:
            page.evaluate("f=>setup(f)", full)
            page.wait_for_timeout(50)
        return page

    def clicks(page, low, high, n=5):
        page.evaluate("sim.gap=1;run(600);sent.length=0")
        page.evaluate("([a,b,n])=>{for(let i=0;i<n;i++){squeeze(a,b);run(500)}}", [low, high, n])
        return page.evaluate("sent")

    # a normal hand keeps the standard values
    page = fresh()
    assert clicks(page, .05, 1) == ["click"] * 5
    page.evaluate("sent.length=0;sim.shake=1")
    got = page.evaluate("fitTo(.05,1)")
    assert usual(got) and not got["fitting"] and got["saved"] is None and not got["unfit"] and "already fit" in got["said"], got
    assert page.evaluate("sent") == [], "pinches during the setup must not click"
    assert clicks(page, .05, 1) == ["click"] * 5
    print("normal hand: standard values kept")

    # a hand that never closes fully
    page = fresh()
    assert clicks(page, .35, 1) == []
    got = page.evaluate("fitTo(.35,1)")
    assert .4 <= got["close"] <= .42 and got["saved"] and got["unfit"], got
    assert page.evaluate("sent") == []
    assert clicks(page, .35, 1) == ["click"] * 5
    print("never closes fully: 0 of 5 clicks before, 5 after", got["said"])
    # it is still there after a reload, and Use standard takes it back
    saved = got["saved"]
    page = fresh(saved=saved)
    assert page.evaluate("vals().close") == got["close"] and page.evaluate("vals().unfit")
    page.evaluate("sim.gap=1;run(600);ramp(.05,140);run(400);sim.x+=80;run(300)")
    assert page.evaluate("sent") == ["down"] and page.evaluate("holds()")
    page.evaluate("$('unfit').click()")
    assert usual(page.evaluate("vals()")) and page.evaluate("vals().saved") is None and not page.evaluate("vals().unfit")
    assert page.evaluate("sent") == ["down", "up"] and not page.evaluate("holds()"), "Use standard must let go"

    # a hand that opens only a little: it can press, but could not let go
    page = fresh()
    page.evaluate("sim.gap=1;run(600);ramp(.05,140);run(400);sim.x+=80;run(300);ramp(.45,140);run(600)")
    assert page.evaluate("sent") == ["down"] and page.evaluate("holds()"), "this hand has no trouble, so it proves nothing"
    page.evaluate("ramp(1,140);run(300);sent.length=0")
    got = page.evaluate("fitTo(.05,.45)")
    assert got["open"] < .4 and got["close"] < got["open"] - .1, got
    page.evaluate("sim.gap=1;run(600);sent.length=0;ramp(.05,140);run(400);sim.x+=80;run(300);ramp(.45,140);run(300)")
    assert page.evaluate("sent") == ["down", "up"] and not page.evaluate("holds()")
    page.evaluate("ramp(.05,140);run(100);ramp(.45,140);run(300)")
    assert page.evaluate("sent") == ["down", "up", "click"]
    print("opens only a little: held on before, lets go after", got["said"])

    # one odd pinch among five does not decide it
    page = fresh()
    page.evaluate("startFit().then(()=>{sim.gap=1;run(2900);for(const l of[.05,.05,.4,.05,.05])squeeze(l,1);run(900)})")
    assert usual(page.evaluate("vals()")) and "already fit" in page.evaluate("vals().said")
    # open and closed look alike: nothing changes
    got = fresh().evaluate("fitTo(.42,.62)")
    assert usual(got) and got["saved"] is None and "too alike" in got["said"] and not got["fitting"], got

    # a shaky hand: calmer, and hardly later. The same shaking measures the same with the small view as on a full screen
    for mode in (1, 2):
        page = fresh()
        page.evaluate("m=>{hands(m);sim.shake=6}", mode)
        before = page.evaluate("feel()")
        page.evaluate("sim.x=innerWidth/2")
        got = page.evaluate("fitTo(.05,1)")
        assert got["close"] == .3 and got["open"] == .48 and got["saved"] and "calmer" in got["said"] and got["still"] > 14, got
        page.evaluate("m=>hands(m)", mode)
        after = page.evaluate("feel()")
        print(f"shaky hand in {mode}h: moves {before['rest']:.2f} -> {after['rest']:.2f} px a picture, late {before['late']:.0f} -> {after['late']:.0f} ms, a tiny move {before['small']:.0f} -> {after['small']:.0f} ms")
        assert after["rest"] < .7 * before["rest"] and after["late"] - before["late"] < 15 and after["small"] - before["small"] < 70
    small = fresh((390, 844), full=False)
    small.evaluate("sim.shake=6;const b=$('room').getBoundingClientRect();sim.x=b.x+b.width/2;sim.y=b.y+b.height/2")
    tiny = small.evaluate("fitTo(.05,1)")
    print("still, full and small view:", got["still"], tiny["still"])
    assert abs(tiny["still"] - got["still"]) < 2.5, (tiny, got)

    # it starts in the middle of a drag: let go first, then nothing at all, and the closed hand has to open first
    page = fresh()
    page.evaluate("sim.gap=1;run(600);ramp(.05,140);run(400);sim.x+=80;run(300)")
    assert page.evaluate("sent") == ["down"]
    page.evaluate("startFit()")
    assert page.evaluate("sent") == ["down", "up"] and not page.evaluate("holds()")
    page.evaluate("run(1500)")
    assert not page.evaluate("holds()") and page.evaluate("vals().fitting")
    page.evaluate("$('fit').click();run(1500);sim.x+=90;run(500)")
    assert page.evaluate("sent") == ["down", "up"] and not page.evaluate("holds()"), "a hand that is still closed must open first"
    page.evaluate("ramp(1,140);run(300);squeeze(.05,1)")
    assert page.evaluate("sent") == ["down", "up", "click"]

    # stopping, in either step, changes nothing
    for early in (True, False):
        for how in ("stop", "stop2", "lock", "shade", "off", "hide", "lost", "frozen"):
            page = fresh()
            page.evaluate("early=>startFit().then(()=>{sim.gap=1;run(early?1200:2900);if(!early){squeeze(.38,1);squeeze(.38,1);ramp(.38,140)}})", early)
            assert page.evaluate("vals().fitting") and not page.evaluate("holds()"), how
            if how == "lost":
                page.evaluate("gone(2000)")
                assert page.evaluate("vals().fitting") and "Show one hand" in page.evaluate("vals().said")
                page.evaluate("gone(25000)")
            elif how == "frozen":  # no pictures at all, so only the clock can end it
                page.evaluate("skip(26000)")
                page.wait_for_timeout(700)
            else:
                page.evaluate("k=>later(k)", how)
                if how not in ("off", "hide"):
                    page.evaluate("run(200)")
            got = page.evaluate("vals()")
            assert usual(got) and got["saved"] is None and not got["fitting"] and not got["unfit"], (how, early, got)
            assert "Nothing was changed" in got["said"], (how, got)
            assert not page.evaluate("holds()") and page.evaluate("sent.filter(k=>k!=='up')") == [], how
            assert page.evaluate("$('fitBar').hidden") and page.evaluate("$('fit').textContent") == "Fit to my hand"
            page.context.close()
    # lost for a moment while closed: that pinch does not count, and it goes on
    page = fresh()
    page.evaluate("startFit().then(()=>{sim.gap=1;run(2900);squeeze(.05,1);ramp(.05,140);gone(400);run(200);ramp(1,140);run(300);for(let i=0;i<4;i++)squeeze(.05,1);run(900)})")
    assert "already fit" in page.evaluate("vals().said") and usual(page.evaluate("vals()"))
    # a second, smaller hand does not disturb it
    page = fresh()
    page.evaluate("""startFit().then(()=>{const both=ms=>{for(let n=0;n<ms/50;n++)oneShot([pose(sim.x-250,sim.y,.2+.5*(n%3)),pose(sim.x,sim.y,sim.gap)])}
      sim.gap=1;oneShot();both(2900);for(let i=0;i<5;i++){sim.gap=.05;both(150);sim.gap=1;both(300)}both(900)})""")
    assert "already fit" in page.evaluate("vals().said"), page.evaluate("vals()")
    print("stop, lock, hidden, lost hand and timeout: nothing changed or held")

    # damaged saved values
    good = json.loads(saved)
    for bad in ["", "null", "5", "[]", "{", "{}", '"x"', *(json.dumps({**good, **d}) for d in (
            {"v": 2}, {"close": None}, {"close": "0.4"}, {"close": .1}, {"close": .9}, {"open": .3}, {"open": 5}, {"clear": .1}, {"clear": 9}, {"shake": 0}, {"shake": 50}, {"shake": -1}))]:
        page = fresh(saved=bad, ready=False)
        assert usual(page.evaluate("vals()")) and not page.evaluate("vals().unfit"), bad
        page.context.close()
    print("damaged saved values ignored")

    # On the screen, with a camera and a finger, from the button to the end
    for name, size, full in (("upright", (390, 844), False), ("sideways", (844, 390), False), ("small upright", (320, 568), False), ("full upright", (390, 844), True), ("full sideways", (844, 390), True)):
        page = fresh(size, ready=False, scale=2 if SHOTS else 1)
        page.evaluate("live()")
        page.locator("#fit").scroll_into_view_if_needed()
        page.tap("#fit")
        page.wait_for_function("!document.getElementById('fitBar').hidden", timeout=8000)
        if full:
            page.evaluate("document.getElementById('full').click()")
        for part in ("Hold one hand", "Pinch and let go"):
            page.wait_for_function("t=>document.getElementById('fitBar').textContent.startsWith(t)", arg=part, timeout=6000)
            page.wait_for_timeout(500)
            see = page.evaluate("""()=>{const box=e=>e.getBoundingClientRect(),bar=document.getElementById('fitBar'),text=bar.firstChild,b=box(bar),t=box(text),s=box(document.getElementById('fitStop'))
              const under=(x,y)=>document.elementsFromPoint(x,y)[0],over=e=>{const c=box(e);return c.width&&c.left<b.right&&c.right>b.left&&c.top<b.bottom&&c.bottom>b.top}
              return{bar:[b.left,b.top,b.right,b.bottom],top:[[t.left+3,t.top+3],[t.right-3,t.bottom-3],[(t.left+t.right)/2,(t.top+t.bottom)/2]].map(([x,y])=>under(x,y)===text),stop:under((s.left+s.right)/2,(s.top+s.bottom)/2)?.id,
               covers:[...document.querySelectorAll('#room button')].filter(e=>!e.closest('.panel')&&over(e)).map(e=>e.id),above:+getComputedStyle(bar).zIndex>+getComputedStyle(document.getElementById('hands')).zIndex,
               cam:!document.getElementById('cam').hidden,w:innerWidth,h:innerHeight}}""")
            if SHOTS:
                page.screenshot(path=f"{SHOTS}/fit {name} {part[:5]}.png")
            a, b, c, d = see["bar"]
            assert see["cam"] and all(see["top"]) and see["above"] and see["stop"] == "fitStop" and not see["covers"], (name, part, see)
            assert a >= 0 and b >= 0 and c <= see["w"] and d <= see["h"], (name, part, see)
        page.wait_for_function("document.getElementById('fitNote').textContent.startsWith('Done')", timeout=9000)
        print("seen on the screen:", name)
        page.context.close()
    assert not errors, errors
    browser.close()
print("fit: ok")
