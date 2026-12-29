"""The TV's pages in a browser, with the real pairing, doors, room, phone server and mouse logic, and stand-ins for Windows and
the camera. Run from senders with Playwright Chromium: PYTHONPATH=. python tools/check_tv.py (CHROMIUM=path, SHOTS=folder)."""
import os
import re
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, "tests")
from playwright.sync_api import Error, sync_playwright  # noqa: E402
from tv_helpers import OTHER, PC, TELLY, Camera, House, receiver  # noqa: E402

SHOTS = os.getenv("SHOTS")
ROOM = Path(sys.argv[1] if len(sys.argv) > 1 else "room")

# ---- what an old TV browser does not know (Chrome 47)
NEW_JS = {"arrow": r"=>", "let or const": r"\b(let|const)\s+[\w{\[$]", "template": r"`", "class": r"\bclass\s+\w", "async": r"\b(async|await)\b", "chain": r"\?\.(?!\d)",
          "nullish": r"\?\?", "spread": r"\.\.\.", "fetch": r"\bfetch\s*\(", "for of": r"\bfor\s*\([^;)]*\sof\s", "power": r"\*\*", "optional catch": r"\bcatch\s*\{",
          "method": r"\.(includes|padStart|padEnd|append|prepend|replaceWith|replaceChildren|remove|closest|toggleAttribute|flat|finally|matchAll|at)\s*\(",
          "static": r"\bObject\.(assign|values|entries|fromEntries)\b|\bArray\.from\b|\b(Promise|Symbol|AbortController|URLSearchParams|IntersectionObserver|ResizeObserver)\b"}
NEW_CSS = {"inset": r"\binset\s*:", "aspect-ratio": r"aspect-ratio", "math": r"\b(min|max|clamp)\(", "gap": r"\bgap\s*:", "grid": r"\bgrid\b", "variable": r"var\(", "is": r":(is|where|has|focus-visible)\b",
           "sticky": r"\bsticky\b", "filter": r"backdrop-filter", "unit": r"\d(dvh|svh|lvh|cqw)\b", "layer": r"@(layer|container|supports)"}


def too_new(html):
    js = "\n".join(re.findall(r"<script>(.*?)</script>", html, re.S))
    js = re.sub(r"'(\\.|[^'\\\n])*'|\"(\\.|[^\"\\\n])*\"", "''", re.sub(r"(?m)(^|\s)//.*$", "", js))
    css = "\n".join(re.findall(r"<style>(.*?)</style>", html, re.S) + re.findall(r'style="([^"]*)"', html))
    return [k for k, p in NEW_JS.items() if re.search(p, js)] + [k for k, p in NEW_CSS.items() if re.search(p, css)]


for sample in ("x=>1", "let a=1", "const {a}=b", "`a`", "async function f(){}", "a?.b", "a??b", "[...a]", "fetch('/x')", "for(var a of b){}", "try{}catch{}", "e.remove()", "Object.assign(a,b)"):
    assert too_new(f"<script>{sample}</script>"), sample        # the scan itself works
for sample in ("a{inset:0}", "a{aspect-ratio:1}", "a{width:min(1px,2px)}", "a{display:flex;gap:1px}", "a{width:var(--x)}"):
    assert too_new(f"<style>{sample}</style>"), sample
for name in ("tv.html", "tv-pair.html"):
    assert not too_new((ROOM / name).read_text(encoding="utf-8")), (name, too_new((ROOM / name).read_text(encoding="utf-8")))
print("old browsers: both pages ok")


def until(what, why, seconds=5):
    end = time.monotonic() + seconds
    while True:
        try:
            got = what()
        except Error as e:          # the page was just reloading itself
            if "context was destroyed" not in str(e):
                raise
            got = None
        if got:
            return got
        assert time.monotonic() < end, why
        page.wait_for_timeout(40)


def shot(name):
    if SHOTS:
        page.wait_for_timeout(250)
        for w, h in ((1920, 1080), (1280, 720)):
            page.set_viewport_size({"width": w, "height": h})
            page.wait_for_timeout(120)
            page.screenshot(path=f"{SHOTS}/{name}-{h}.png")
        page.set_viewport_size({"width": 1920, "height": 1080})


pictures = lambda: page.evaluate("document.querySelectorAll('.glass img').length")
shown = lambda: page.evaluate("[].map.call(document.querySelectorAll('.screen .name'),function(e){return e.textContent})")
seen = lambda n: page.evaluate("n=>{var e=document.getElementById(n);return e&&e.offsetParent!==null&&e.offsetWidth?e.textContent.trim():''}", n)
colour = lambda x, y: tuple(page.evaluate("([x,y])=>{var e=document.elementFromPoint(x*innerWidth,y*innerHeight);return getComputedStyle(e).backgroundColor.match(/[0-9]+/g).slice(0,3).map(Number)}", [x, y]))
middle = lambda slot: next((b[0] + b[2] / 2, b[1] + b[3] / 2) for s in h.room._view["screens"] if s["slot"] == slot for b in [s["box"]])
chip = lambda label: next((b[0] + b[2] / 2, b[1] + b[3] / 2) for c in h.room._view["chips"] if c["label"] == label for b in [c["box"]])


with tempfile.TemporaryDirectory() as folder, sync_playwright() as p:
    h = House(room_files=ROOM, store=Path(folder) / "tvs.json", windows={5: dict(title="iPhone", program="5KPlayer.exe", picture=receiver())})
    h.keep_painting()
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"), args=["--no-proxy-server", f"--host-resolver-rules=MAP {PC} 127.0.0.1"])
    errors = []

    def open_page(url, **context):
        found = browser.new_context(viewport={"width": 1920, "height": 1080}, **context).new_page()
        found.on("pageerror", lambda e: errors.append(str(e)))
        found.on("console", lambda m: m.type == "error" and "status of" not in m.text and "ERR_" not in m.text and errors.append(m.text))
        found.goto(url)
        return found
    try:
        # ---- pairing, in both pages
        tv_address, local = f"http://{PC}:{h.net.server_address[1]}/", f"http://127.0.0.1:{h.local.server_address[1]}/"
        desk = open_page(local)
        page = open_page(tv_address)
        code = until(lambda: re.fullmatch("[0-9]{6}", page.inner_text("#code")) and page.inner_text("#code"), "no code")
        assert "not encrypted" in page.inner_text("body") and tv_address in desk.inner_text("body")
        shot("pair")
        wrong = "000000" if code != "000000" else "111111"
        for i in range(5):
            desk.fill("#code", wrong)
            desk.click("#f button")
            until(lambda: ("wrong codes" if i == 4 else "No TV shows") in desk.inner_text("#said"), "no answer to a wrong code")
            desk.evaluate("document.getElementById('said').textContent=''")
        desk.fill("#code", code)
        desk.click("#f button")
        until(lambda: "wrong codes" in desk.inner_text("#said"), "the right code still worked after five wrong ones")
        fresh = until(lambda: page.inner_text("#code") not in ("", code) and page.inner_text("#code"), "the TV did not show a new code")
        h.tv.pairing._paused = 0                                 # a minute later
        desk.fill("#code", fresh)
        desk.click("#f button")
        until(lambda: "Connected" in desk.inner_text("#said"), "not approved")
        until(lambda: page.query_selector("#stage"), "the TV did not go on")
        until(lambda: pictures() == 3, "no pictures")
        until(lambda: TELLY in desk.inner_text("#tvs"), "the PC does not list the TV")
        cookie = page.context.cookies()[0]
        assert cookie["httpOnly"] and cookie["sameSite"] == "Strict", cookie
        print("pairing ok, also with wrong codes")

        # ---- a cookie carried to another device
        h.comes_from = OTHER
        thief = open_page(tv_address, storage_state=page.context.storage_state())
        thief.wait_for_timeout(300)
        assert thief.query_selector("#code") and not thief.query_selector("#stage")
        thief.context.close()
        h.comes_from = TELLY

        # ---- what the TV says
        assert seen("note") == "The phone camera is not connected" and shown() == ["PC 1", "PC 2", "PC 3"]
        until(lambda: h.room._offer, "the iPhone was not offered")
        shot("no-camera")
        cam = Camera(h)
        cam.show((*middle(0), False), seconds=.4)
        assert not seen("note")
        assert page.evaluate("document.querySelectorAll('.screen.hot').length") == 1
        at = page.evaluate("(function(){var r=document.getElementById('cursor').getBoundingClientRect();return [(r.left+r.width/2)/innerWidth,(r.top+r.height/2)/innerHeight]})()")
        assert max(abs(a - b) for a, b in zip(at, middle(0))) < .004, at
        shot("room")

        # ---- open, click, hold, drag, back, close, bring back, move
        cam.pinch(*middle(1))
        until(lambda: shown() == ["PC 2"] and "All screens" in seen("back") and pictures() == 1, "it did not open")
        until(lambda: page.evaluate("document.querySelector('.glass img').naturalWidth") == 1280, "no large picture")
        cam.pinch(.5, .55)
        assert h.pointer.buttons() == [("left", True), ("left", False)], h.pointer.log
        h.pointer.log.clear()
        cam.show((.5, .55, False))
        cam.show((.5, .55, True), seconds=.7)
        assert "0 277" != page.evaluate("document.getElementById('ring').getAttribute('stroke-dasharray')"), "no hold ring"
        SHOTS and page.screenshot(path=f"{SHOTS}/hold-1080.png")
        cam.show((.5, .55, True), seconds=.5)
        cam.show((.5, .55, False))
        assert h.pointer.buttons() == [("right", True), ("right", False)], h.pointer.log
        h.pointer.log.clear()
        cam.slide((.3, .5), (.6, .7))
        assert h.pointer.buttons() == [("left", True), ("left", False)] and len(h.pointer.log) > 6
        cam.show((.05, .045, False), seconds=.15)
        until(lambda: page.query_selector("#back.hot"), "the button did not light up")
        shot("open")
        cam.pinch(.05, .045)
        until(lambda: len(shown()) == 3, "back did not work")
        box = next(s["box"] for s in h.room._view["screens"] if s["slot"] == 1)
        cam.pinch(box[0] + box[2] - .03, box[1] - .025)
        until(lambda: shown() == ["PC 1", "PC 3"] and "PC 2" in page.inner_text("#chips"), "the x did not close it")
        cam.show((*middle(0), False))
        shot("closed-one")
        cam.pinch(*chip("PC 2"))
        until(lambda: len(shown()) == 3, "the chip did not bring it back")
        x, y = middle(0)
        cam.slide((x, y), (x + .1, y + .2))
        until(lambda: abs(page.evaluate("parseFloat(document.querySelector('.screen').style.top)") / 100 - (y + .2 - .15)) < .02, "the screen did not move")
        assert h.pointer.buttons() == [("left", True), ("left", False)]
        print("open, click, hold, drag, close, bring back and move ok")

        # ---- the iPhone: only to look at
        h.pointer.log.clear()
        cam.pinch(*chip("Show iPhone"))
        until(lambda: shown() == ["iPhone"] and pictures() == 1, "no iPhone")
        until(lambda: page.evaluate("(function(){var r=document.querySelector('.screen').getBoundingClientRect();return r.width/r.height})()") < .5, "not a phone's shape")
        cam.pinch(.5, .5)
        assert "only be watched" in seen("hint"), seen("hint")
        shot("iphone")
        cam.slide((.5, .4), (.5, .7))
        assert h.pointer.log == [], h.pointer.log
        cam.pinch(.91, .045)
        until(lambda: len(shown()) == 3, "the iPhone did not close")
        print("iPhone screen ok, view only")

        # ---- the button is never left down
        def held():
            cam.pinch(*middle(0))
            cam.slide((.3, .5), (.5, .6), let_go=False)
            assert h.pointer.held

        def released(why, seconds=1.0):
            until(lambda: not h.pointer.held, why, seconds)
        held()
        cam.post()
        released("a lost hand kept the button", .1)
        cam.show((.5, .5, False), back=True)
        held()
        released("a lost phone kept the button")
        cam.show((.5, .5, False), back=True)
        until(lambda: h.room._view["open"] is None, "not back")
        h.srv.origin = f"http://127.0.0.1:{h.srv.server_address[1]}"        # a real page, closed in the middle
        phone_page = open_page(h.srv.origin + "/check", extra_http_headers={"Tailscale-User-Login": "me@example.com"})
        phone_page.evaluate("""([token,x,y])=>{var id,n=0,t=Date.now()
         function post(path,e){return fetch(path,{method:'POST',headers:{'X-Splice-Control':token},body:JSON.stringify(e)}).then(function(r){return r.json()})}
         function step(){var s=Date.now()-t,h=s<200?[x,y,false]:s<400?[x,y,true]:s<700?[.3,.5,false]:[Math.min(.6,.3+(s-700)/4000),.5,true]
          post('/tv/hands',{id:id,n:++n,h:[h]}).then(function(){setTimeout(step,30)})}
         post('/tv/camera',{open:true}).then(function(a){id=a.id;t=Date.now();step()})}""", [h.srv.token, *middle(0)])
        until(lambda: h.pointer.held, "the page did not drag")
        phone_page.context.close()
        released("a closed page kept the button")
        h.srv.origin = "https://my.pc"
        assert h.pointer.buttons()[-1] == ("left", False)
        print("lost hand, lost phone and closed page: the button is let go")

        # ---- hide everything
        cam = Camera(h)
        cam.show((.5, .5, False), back=True)
        until(lambda: pictures() == 3, "no pictures")
        for hide, back in ((lambda: h.ask("phone", "/tv/dark", {"on": True}), lambda: h.ask("phone", "/tv/dark", {"on": False})),
                           (lambda: h.mirror.put(b'{"hide":1}'), lambda: h.mirror.put(b'{"yaw":1}')), (lambda: desk.click("#dark"), lambda: desk.click("#dark"))):
            hide()
            until(lambda: pictures() == 0 and "Everything is hidden" in seen("full"), "not hidden", 1)
            asked = []
            page.on("request", lambda r: asked.append(r.url))
            page.wait_for_timeout(500)
            assert not [u for u in asked if "/frame/" in u] and pictures() == 0
            back()
            until(lambda: pictures() == 3, "not shown again")
        h.room.darken(True)
        until(lambda: pictures() == 0, "not hidden")
        shot("hidden")
        h.room.darken(False)
        print("hiding ok from the camera page, the phone page and the PC")

        # ---- measuring, also in a window that is not 16:9
        setup = lambda **e: h.ask("phone", "/tv/setup", dict(e, id=cam.id))
        cam.show((.5, .5, False))
        setup(show="markers")
        until(lambda: seen("setup"), "no markers")
        where = {(.1, .1): (255, 0, 0), (.9, .1): (0, 255, 0), (.9, .9): (0, 0, 255), (.1, .9): (255, 255, 0)}
        for (x, y), want in where.items():
            for dx, dy in ((0, 0), (.0385, 0), (-.0385, 0), (0, .068), (0, -.068)):
                assert colour(x + dx, y + dy) == want, (x, y, dx, dy)
            for dx, dy in ((.0415, 0), (-.0415, 0), (0, .074), (0, -.074), (.03, .053)):
                assert colour(x + dx, y + dy) != want, (x, y, dx, dy)
        assert colour(.5, .3) == (0, 0, 0) and pictures() == 0
        shot("markers")
        page.set_viewport_size({"width": 1000, "height": 900})
        page.wait_for_timeout(200)
        left = (900 - 562.5) / 2 / 900
        assert all(colour(x, left + y * .625) == want for (x, y), want in where.items())
        page.set_viewport_size({"width": 1920, "height": 1080})
        for corner, (x, y) in enumerate(((.05, .05), (.95, .05), (.95, .95), (.05, .95))):
            setup(show="corner", corner=corner)
            until(lambda: page.evaluate("(function(){var r=document.getElementById('target').getBoundingClientRect();return [(r.left+r.width/2)/innerWidth,(r.top+r.height/2)/innerHeight].map(function(v){return v.toFixed(2)}).join()})()") == f"{x:.2f},{y:.2f}", corner)
            if corner == 2:
                shot("corner")
        setup(show="check", scale=1.5)
        until(lambda: page.evaluate("document.getElementById('target').style.left") == "50%", "no check")
        shot("check")
        setup(scale=1)
        until(lambda: pictures() == 3 and not seen("setup"), "the markers stayed")
        print("measuring pictures ok")

        # ---- the PC goes away and comes back
        real, h.net.get_request = h.net.get_request, lambda: (_ for _ in ()).throw(OSError())
        for c in list(h.net._open):
            c.shutdown(2)
        until(lambda: "does not answer" in seen("full") and pictures() == 0, "it did not notice", 8)
        shot("no-answer")
        h.net.get_request = real
        until(lambda: pictures() == 3, "it did not come back", 12)

        # ---- removed while watching
        desk.wait_for_selector("#tvs button")
        desk.click("#tvs button")
        until(lambda: pictures() == 0, "a removed TV still shows pictures", 1)
        until(lambda: page.query_selector("#code") and page.inner_text("#code"), "no new code after removal")
        assert "Removed" in desk.inner_text("#said")
        print("PC away, PC back and removal ok")

        # ---- the same view on the PC, for an HDMI cable
        desk.goto(local + "tv")
        page = desk
        until(lambda: pictures() == 3, "no pictures on the PC itself")
        assert not errors, errors
    finally:
        browser.close()
        h.close()
print("TV mode passed")
