"""Sliding on the speaker button changes the PC's volume: a real phone server with a made-up, slow mixer.
Run from senders with Playwright Chromium (CHROMIUM=path)."""
import http.client
import os
from pathlib import Path
import queue
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2] / "sim")]
import phone  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ORIGIN = "https://test.invalid"


class Sound:
    def open(self):
        return queue.Queue(25)

    def close(self, q):
        pass


class Mix:
    said, inside, most = [], 0, 0

    def __init__(self):
        self.pc = dict(volume=.6, muted=False)

    def listing(self):
        time.sleep(.05)
        return dict(pc=self.pc, apps=[])

    def change(self, ident, volume=None, muted=None):
        self.inside += 1
        self.most = max(self.most, self.inside)
        time.sleep(.08)
        self.said.append((ident, volume, muted))
        self.pc["volume"] = volume
        self.inside -= 1
        return True


mix = Mix()
srv = phone.phone_server(phone.server(port=0).desk, "owner", port=0, mouse=object(), origin=ORIGIN)
srv.sound, srv.mixer = Sound(), mix
threading.Thread(target=srv.serve_forever, daemon=True).start()


class Proxy(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def go(self):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_port)
        h = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "origin")}
        h |= {"Host": "pc", "Tailscale-User-Login": "owner"} | ({"Origin": ORIGIN} if self.command == "POST" else {})
        n = int(self.headers.get("Content-Length", 0))
        c.request(self.command, self.path, self.rfile.read(n) if n else None, h)
        r = c.getresponse()
        body = r.read1(1 << 20) if self.path == "/sound" else r.read()
        try:
            self.send_response(r.status)
            for k, v in r.getheaders():
                if k.lower() not in ("date", "server", "content-length", "transfer-encoding"):
                    self.send_header(k, v)
            self.end_headers()
            if self.path == "/":
                body = body.replace(b"function watch(now){", DRIVER.encode() + b"\nfunction watch(now){", 1)
            self.wfile.write(body)
        except OSError:
            pass
        finally:
            c.close()
    do_GET = do_POST = go


DRIVER = """
window.ready=()=>{window.spliceApps=true;handed=2;active=true;facing='user';$('handReach').value=0;$('handReach').oninput();closeOne();seeAll(true);layout()
 Object.defineProperties($('cam'),{videoWidth:{configurable:true,value:room.clientWidth},videoHeight:{configurable:true,value:room.clientHeight}})}
window.unready=()=>{control(false,true)}
const fake=(x,y,c)=>{const b=room.getBoundingClientRect(),W=b.width,H=b.height,m=Array.from({length:21},()=>({x:1-(x-b.left)/W,y:(y-b.top)/H,z:0}));m[0].y+=.16;m[5].x-=.04;m[17].x+=.04;m[20].y+=.15;const g=c?.005:.04;m[4].x-=g;m[8].x+=g;return m}
// to: how far sideways it goes, one stop after another. end: open, lost, or two (the other hand pinches as well)
window.slideHand=async(id,to,end='open',down=0)=>{const b=$(id).getBoundingClientRect(),x=b.left+b.width/2,y=b.top+b.height/2
 const go=async(n,...h)=>{for(let i=0;i<n;i++){readHands(h.map(a=>fake(...a)),performance.now());await new Promise(f=>setTimeout(f,30))}}
 await go(16,[x,y,false]);await go(4,[x,y,true]);let at=0,bar=[]
 for(const t of to){for(let i=1;i<=10;i++)await go(1,[x+at+(t-at)*i/10,y+down*i/10,true]);at=t;await go(6,[x+at,y+down,true]);bar.push($('level').hidden?null:$('level').innerText.trim())}
 if(end==='open')await go(4,[x+at,y+down,false]);if(end==='lost')await go(12);if(end==='two'){await go(3,[x+at,y,true],[x+at<400?700:100,150,false]);await go(5,[x+at,y,true],[x+at<400?700:100,150,true]);await go(4,[x+at,y,false],[x+at<400?700:100,150,false])}
 readHands([],performance.now()+1000);return{bar,gone:$('level').hidden}}
"""
proxy = ThreadingHTTPServer(("127.0.0.1", 0), Proxy)
threading.Thread(target=proxy.serve_forever, daemon=True).start()

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM"), args=["--no-sandbox"])
    g = b.new_page(viewport={"width": 852, "height": 393}, has_touch=True)
    errors = []
    g.on("pageerror", lambda e: errors.append(str(e)))

    def fresh(volume=.6):
        g.wait_for_timeout(500)
        mix.pc, mix.said, mix.most = dict(volume=volume, muted=False), [], 0

    def pressed():
        return g.locator("#soundb").get_attribute("aria-pressed")

    def row(is_open=True):
        if g.evaluate("!appTree.hidden") != is_open:
            g.evaluate("document.querySelector('#apps').click()")
            g.wait_for_timeout(300)

    def hand(*a):
        got = g.evaluate("a=>slideHand(...a)", list(a))
        g.wait_for_timeout(500)
        print(a, got, "PC at", mix.pc["volume"], "after", len(mix.said), "requests, sound", pressed())
        assert got["gone"] and mix.most <= 1 and all(s[0] == "pc" and s[2] is None for s in mix.said), (got, mix.said)
        return got

    g.goto(f"http://127.0.0.1:{proxy.server_port}/")
    g.wait_for_timeout(800)
    g.touchscreen.tap(200, 20)
    g.evaluate("ready()")
    row()
    fresh()
    before = g.evaluate("appTree.scrollLeft")
    a = hand("soundb", [62])
    assert g.evaluate("appTree.scrollLeft") == before
    assert mix.pc["volume"] == .85 and a["bar"] == ["85%"] and len(mix.said) < 12 and pressed() == "false" and g.evaluate("!appTree.hidden")
    fresh()
    hand("soundb", [-92])
    assert mix.pc["volume"] == .2 and pressed() == "false"
    fresh(.63)
    a = hand("soundb", [70, 4])
    assert mix.pc["volume"] == .63 and len(mix.said) > 1 and a["bar"] == ["92%", "63%"] and pressed() == "false"
    fresh()
    hand("soundb", [62], "lost")
    assert mix.pc["volume"] == .6 and len(mix.said) > 1 and pressed() == "false"
    fresh()
    hand("soundb", [0])                    # a plain pinch switches the sound, and again
    assert not mix.said and pressed() == "true"
    hand("soundb", [8])
    assert not mix.said and pressed() == "false"
    a = hand("layouts", [-60])             # any other button slides the row, as before
    assert not mix.said and a["bar"] == [None]
    row()
    # the switch off: the row slides, and nothing else happens
    g.evaluate("document.querySelectorAll('#gestures label').forEach(l=>{if(l.innerText.includes('Volume slide'))l.querySelector('input').click()})")
    a = hand("soundb", [62])
    assert not mix.said and a["bar"] == [None] and pressed() == "false"
    g.evaluate("document.querySelectorAll('#gestures label').forEach(l=>{if(l.innerText.includes('Volume slide'))l.querySelector('input').click()})")

    # a finger
    touch = g.context.new_cdp_session(g)

    def finger(sel, to, end="touchEnd"):
        q = g.locator(sel).bounding_box()
        x, y, at = q["x"]+q["width"]/2, q["y"]+q["height"]/2, 0
        send = lambda kind, *pt: touch.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [dict(x=pt[0], y=pt[1])] if pt else []})  # noqa: E731
        send("touchStart", x, y)
        for t in to:
            for k in range(1, 11):
                send("touchMove", x+at+(t-at)*k/10, y)
                g.wait_for_timeout(16)
            at = t
        g.wait_for_timeout(200)
        shown = None if g.evaluate("level.hidden") else g.inner_text("#level").strip()
        if os.getenv("SHOT") and shown:
            g.screenshot(path=os.environ["SHOT"])
        send(end)
        g.wait_for_timeout(500)
        print("finger", sel, to, end, shown, "PC at", mix.pc["volume"], "after", len(mix.said), "requests, sound", pressed())
        assert mix.most <= 1 and g.evaluate("level.hidden")
        return shown
    row()
    fresh()
    assert finger("#soundb", [62]) == "85%" and mix.pc["volume"] == .85 and pressed() == "false"
    fresh()
    assert finger("#soundb", [62, 3]) == "60%" and mix.pc["volume"] == .6 and pressed() == "false"
    fresh()
    finger("#soundb", [62], "touchCancel")
    assert mix.pc["volume"] == .6 and pressed() == "false"
    fresh()
    g.locator("#soundb").tap()
    g.wait_for_timeout(300)
    assert not mix.said and pressed() == "true"
    g.locator("#soundb").tap()
    g.wait_for_timeout(300)
    assert pressed() == "false"

    # a speaker button among the tools of the room, if there is one
    row(False)
    g.evaluate("""if(!document.querySelector('#heard')){const b=document.createElement('button');b.id='heard';b.textContent='S';tools.append(b)}
     window.heardClicks=0;document.querySelector('#heard').onclick=()=>{heardClicks++};0""")
    fresh()
    hand("heard", [-72])
    assert mix.pc["volume"] < .4 and g.evaluate("heardClicks") == 0
    fresh()
    hand("heard", [-72], "two")            # the older two-hand pinch wins
    assert mix.pc["volume"] == .6 and g.evaluate("heardClicks") == 0
    hand("heard", [0])
    assert g.evaluate("heardClicks") == 1
    fresh()
    finger("#heard", [-72])
    assert mix.pc["volume"] < .4 and g.evaluate("heardClicks") == 1
    # A locked view or backgrounded phone must not commit a raised preview.
    for interrupt in ("lock(true)", "window.dispatchEvent(new Event('pagehide'))"):
        row()
        fresh()
        g.evaluate("window.sliding=slideHand('soundb',[62,80,62,80]);0")
        g.wait_for_function("!level.hidden && level.innerText.includes('%') && parseInt(level.innerText)>60")
        g.evaluate(interrupt)
        g.evaluate("window.sliding")
        g.wait_for_timeout(3500)
        assert mix.pc["volume"] == .6 and g.evaluate("level.hidden")
    g.evaluate("ready()")  # pagehide also shuts down hand tracking
    # hiding everything in the middle of a slide gives the old volume back
    row()
    fresh()
    g.evaluate("window.sliding=slideHand('soundb',[62,80,62,80]);0")
    g.wait_for_timeout(1600)
    assert mix.said and mix.pc["volume"] != .6
    g.evaluate("setShade(true)")
    g.wait_for_timeout(1500)
    print("hidden in the middle: PC at", mix.pc["volume"])
    assert mix.pc["volume"] == .6 and g.evaluate("level.hidden")
    assert not errors, errors
    b.close()
print("Volume slide passed")
