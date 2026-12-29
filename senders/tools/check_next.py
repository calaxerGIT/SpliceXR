"""Next and previous screen, by made-up hands and by touch. Run from senders with Playwright Chromium (CHROMIUM=path)."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

DRIVER = """
let T=1000,shownAt=[]
window.setup=(o)=>{window.spliceControl='s';window.spliceApps=true;handed=o.two?2:1;active=true;facing='user'
 for(const n of o.off||[]){const s=S.find(s=>s.n===n);s.paused=true;s.syncSwitch?.()}
 gestureSet.set('nextscreen',!o.unset)
 Object.defineProperties($('cam'),{videoWidth:{value:innerWidth},videoHeight:{value:innerHeight}})
 openOne(S.findIndex(s=>s.n==='PC 1'));turn=o.turn||0;layout();S[cur].live=S[cur].g.canvas}
// x, y in page pixels. shape: open, pinky (thumb on the pinky), pinch, middle (raised), fist
const LONG=90
window.hand=(x,y,shape,left)=>{
 const at=(a,b)=>({x:1-(x+(left?-a:a)*LONG)/innerWidth,y:(y-b*LONG)/innerHeight,z:0}),m=Array.from({length:21},()=>at(0,0))
 m[0]=at(0,-1);[[5,-.35,.95],[9,0,1],[13,.3,.9],[17,.55,.75]].forEach(([i,a,b],k)=>{
  const up=shape==='middle'?k===1:shape!=='fist',low=shape==='pinky'&&k===3
  m[i]=at(a,b-1);m[i+1]=at(a,b-.6);m[i+2]=at(a,b-.3);m[i+3]=up?at(a,b-.05):at(a,b-1.1);if(low)m[i+3]=at(a-.1,b-.65)})
 m[4]=shape==='pinky'?{x:m[20].x+.05*LONG/innerWidth,y:m[20].y,z:0}:shape==='pinch'?{x:m[8].x+.05*LONG/innerWidth,y:m[8].y,z:0}:at(-.95,-.3)
 m.side={score:.9,categoryName:left?'Left':'Right'};return m}
window.see=(n,...h)=>{for(let i=0;i<n;i++)readHands(h.map(a=>hand(...a)),T+=40)}
window.run=code=>eval(code) // the page's own variables are not global
window.state=()=>({screen:solo?S[cur].n:'room',next:$('next').hidden?null:$('next').className+' '+$('next').textContent})
"""
MID, Y = 200, 420


def run(page, code):
    return page.evaluate("c=>run(c)", code)


def moves(page, dx, shape="pinky", dy=0, left=False, n=6):
    for i in range(1, n + 1):
        page.evaluate("a=>see(1,a)", [MID + dx * i / n, Y + dy * i / n, shape, left])


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    html = Path("room/index.html").read_text().replace("function watch(now){", DRIVER + "\nfunction watch(now){", 1)
    errors, sent = [], []

    def fresh(size=(393, 740), **o):
        page = browser.new_page(viewport={"width": size[0], "height": size[1]}, service_workers="block", has_touch=True)
        page.on("pageerror", lambda e: errors.append(str(e)))
        sent.clear()

        def answer(route):
            if route.request.url == "http://127.0.0.1/":
                return route.fulfill(content_type="text/html", body=html)
            if route.request.url.endswith("/mouse"):
                sent.append(route.request.post_data_json["kind"])
                return route.fulfill(json={})
            route.fulfill(status=404)
        page.route("**/*", answer)
        page.goto("http://127.0.0.1/")
        page.evaluate("o=>setup(o)", o)
        page.evaluate("a=>see(12,a)", [MID, Y, "open", o.get("left", False)])
        return page

    def touch(page, n=4, left=False):
        page.evaluate("([n,a])=>see(n,a)", [n, [MID, Y, "pinky", left]])

    def let_go(page, dx=0, n=3, left=False):
        page.evaluate("([n,a])=>see(n,a)", [n, [MID + dx, Y, "open", left]])

    def state(page):
        return page.evaluate("state()")

    def done(name, page, want):
        got = state(page)
        print(name, got)
        assert got == {"screen": want, "next": None}, (name, got, want)
        assert not [k for k in sent if k in ("click", "right", "down")], (name, sent)
        assert not errors, errors
        page.close()

    page = fresh()
    touch(page)
    assert state(page) == {"screen": "PC 1", "next": None}, state(page)  # still there while the fingers touch
    let_go(page)
    done("let go without moving", page, "room")

    page = fresh(two=True)
    run(page, "sz=2;paint()")
    touch(page), let_go(page)
    assert run(page, "sz") == 1
    done("2h: let go without moving", page, "PC 1")

    for size in ((393, 740), (852, 393)):
        for two in (False, True):
            for dx, want, where in ((110, "PC 2", "right"), (-110, "iPhone", "left")):
                page = fresh(size, two=two)
                touch(page)
                moves(page, dx)
                assert state(page) == {"screen": "PC 1", "next": where + " on " + want}, state(page)
                if os.getenv("SHOT") and not two:
                    page.screenshot(path=f"{os.environ['SHOT']}-{size[0]}-{where}.png")
                let_go(page, dx)
                done(f"{size} {'2h' if two else '1h'} moved {dx}", page, want)

    # A picture lying on its side on an upright phone: sideways means along the picture, as for Alt+Tab.
    page = fresh(turn=1)
    touch(page), moves(page, 0, dy=110)
    assert state(page)["next"] == "right on PC 2", state(page)
    if os.getenv("SHOT"):
        page.screenshot(path=os.environ["SHOT"] + "-turned.png")
    let_go(page)
    done("turned picture", page, "PC 2")

    page = fresh(off=["PC 2", "PC 3"])
    touch(page), moves(page, 110), let_go(page, 110)
    done("skips screens that are off", page, "Linux")

    page = fresh(off=["PC 2", "PC 3", "Linux", "iPhone"])
    touch(page)
    done("only one screen on: back at once, as before", page, "room")

    page = fresh()
    touch(page), moves(page, 110)
    page.evaluate("a=>see(3,a)", [MID + 5, Y, "pinky"])
    assert state(page)["next"] is None
    let_go(page)
    done("back to the middle cancels", page, "PC 1")

    page = fresh()
    touch(page), moves(page, 110)
    page.evaluate("see(8)")
    assert state(page)["next"] is None
    page.evaluate("a=>see(4,a)", [MID, Y, "pinky"])
    let_go(page)
    done("lost hand cancels", page, "PC 1")

    page = fresh()
    touch(page), moves(page, 30)
    assert state(page)["next"] is None or " on " not in state(page)["next"]
    let_go(page, 30)
    done("a little drift still goes back", page, "room")

    page = fresh()
    touch(page), moves(page, 20, dy=150)
    let_go(page, 20)
    done("up or down is not sideways", page, "room")

    page = fresh()
    touch(page), moves(page, 110)
    page.evaluate("a=>see(1,a)", [MID + 110, Y, "open"])
    page.evaluate("a=>see(2,a)", [MID + 110, Y, "pinky"])
    assert state(page) == {"screen": "PC 1", "next": "right on PC 2"}, state(page)  # one wrong picture is not letting go
    let_go(page, 110)
    done("one wrong picture", page, "PC 2")

    page = fresh()
    touch(page), moves(page, 110)
    run(page, "control(false)")
    done("control switched off cancels", page, "PC 1")

    page = fresh()
    moves(page, 110, "open"), moves(page, 0, "fist"), let_go(page)
    done("open hand and fist moving sideways", page, "PC 1")

    page = fresh(left=True)
    touch(page, left=True), moves(page, 110, left=True), let_go(page, 110, left=True)
    page.wait_for_function("run('!sending&&!line.length')")
    assert "tabstart" in sent and "tabend" in sent, sent
    done("left hand still does Alt+Tab", page, "PC 1")

    page = fresh(unset=True)
    touch(page)
    done("switch off: back at once", page, "room")

    def swipe(page, *xs, up=True):
        page.mouse.move(200, 300)
        page.mouse.down()
        for x in xs:
            page.mouse.move(200 + x, 304, steps=4)
        if up:
            page.mouse.up()

    for x, want, where in ((-120, "PC 2", "right"), (120, "iPhone", "left")):
        page = fresh()
        run(page, "control(false);lock(false)")
        swipe(page, x, up=False)
        assert state(page) == {"screen": "PC 1", "next": where + " on " + want}, state(page)
        page.mouse.up()
        done(f"finger swipe {x}", page, want)
    page = fresh()
    run(page, "control(false);lock(false)")
    swipe(page, -120, -5)
    done("finger back to the middle cancels", page, "PC 1")
    page = fresh()
    run(page, "control(false);lock(false)")
    swipe(page, -40)
    done("short swipe", page, "PC 1")
    page = fresh()
    run(page, "control(false);lock(false);sz=3;paint()")
    swipe(page, -120)
    assert run(page, "sx") < -60
    done("zoomed in, a finger moves the picture", page, "PC 1")
    page = fresh(unset=True)
    run(page, "control(false);lock(false)")
    swipe(page, -120)
    done("switch off: no swipe", page, "PC 1")
    browser.close()
print("Next and previous screen passed")
