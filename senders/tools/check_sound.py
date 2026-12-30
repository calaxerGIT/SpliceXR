"""PC sound and the mixer on the phone page: a real phone server with a made-up 440 Hz tone, through a proxy
that adds delay and hiccups like a phone link. From senders: python3 tools/check_sound.py  (needs Playwright; CHROMIUM=path)"""
import array
import http.client
import math
import os
from pathlib import Path
import queue
import random
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2] / "sim")]
import phone  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ORIGIN, RATE = "https://my.pc", 48000


class Tone:
    def __init__(self):
        self.out, self.play, self.opened = [], True, 0
        self.tone = [array.array("h", [int(12000*math.sin(2*math.pi*440*((b*960+i//2) % RATE)/RATE)) for i in range(1920)]).tobytes() for b in range(50)]
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        began, n = time.monotonic(), 0
        while True:
            time.sleep(max(0, began + n*.02 - time.monotonic()))
            if self.play:
                for q in list(self.out):
                    if not q.full():
                        q.put((RATE, self.tone[n % 50]))
            n += 1

    def open(self):
        q = queue.Queue(25)
        self.opened += 1
        self.out.append(q)
        return q

    def close(self, q):
        self.out.remove(q)


class Mix:
    def __init__(self):
        self.pc = dict(volume=.8, muted=False)
        self.apps = {"aa": dict(name="Stremio", volume=1.0, muted=False, playing=True), "bb": dict(name="Brave", volume=.5, muted=True, playing=False)}
        self.said, self.asked = [], 0

    def listing(self):
        self.asked += 1
        return dict(pc=self.pc, apps=[dict(id=k, **v) for k, v in self.apps.items()])

    def change(self, ident, volume=None, muted=None):
        self.said.append((ident, volume, muted))
        a = self.pc if ident == "pc" else self.apps.get(ident)
        if a:
            a.update({k: v for k, v in (("volume", volume), ("muted", muted)) if v is not None})
        return bool(a)


tone, mix = Tone(), Mix()
srv = phone.phone_server(phone.server(port=0).desk, "me@example.com", port=0, mouse=object(), origin=ORIGIN)
srv.sound, srv.mixer = tone, mix
threading.Thread(target=srv.serve_forever, daemon=True).start()
hiccup = [0]


class Proxy(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def go(self):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_port)
        h = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "origin")}
        h |= {"Host": "my.pc", "Tailscale-User-Login": "me@example.com"} | ({"Origin": ORIGIN} if self.command == "POST" else {})
        n = int(self.headers.get("Content-Length", 0))
        c.request(self.command, self.path, self.rfile.read(n) if n else None, h)
        r = c.getresponse()
        try:
            self.send_response(r.status)
            for k, v in r.getheaders():
                if k.lower() not in ("date", "server"):
                    self.send_header(k, v)
            self.end_headers()
            while data := r.read1(65536):
                if self.path == "/sound":
                    time.sleep(random.random()*.03 + hiccup[0])
                    hiccup[0] = 0
                self.wfile.write(data)
                self.wfile.flush()
        except OSError:
            pass
        finally:
            r.close()
            c.close()
    do_GET = do_POST = go


proxy = ThreadingHTTPServer(("127.0.0.1", 0), Proxy)
threading.Thread(target=proxy.serve_forever, daemon=True).start()
LISTEN = """async s=>{const ears=window.EARS,gainer=window.GAIN,a=ears.createAnalyser();a.fftSize=2048;gainer.connect(a);const b=new Float32Array(2048),end=performance.now()+s*1000;let n=0,quiet=0,peak=0,ups=0,len=0
 while(performance.now()<end){await new Promise(f=>setTimeout(f,43));a.getFloatTimeDomainData(b);let p=0;for(let i=1;i<b.length;i++){p=Math.max(p,b[i]);if(b[i-1]<0&&b[i]>=0)ups++}n++;len+=b.length;peak=Math.max(peak,p);if(p<.02)quiet++}
 gainer.disconnect(a);return{quiet:quiet/n,peak,hz:Math.round(ups/len*ears.sampleRate),state:window.STATE}}"""

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM"), args=["--no-sandbox"])
    g = b.new_page(viewport={"width": 852, "height": 393}, has_touch=True)
    errors = []
    g.on("pageerror", lambda e: errors.append(str(e)))
    g.add_init_script("""{const c=AudioNode.prototype.connect;AudioNode.prototype.connect=function(d,...a){if(d instanceof AudioDestinationNode){window.GAIN=this;window.EARS=this.context}return c.call(this,d,...a)}
     const W=AudioWorkletNode;window.AudioWorkletNode=class extends W{constructor(...a){super(...a);this.port.addEventListener('message',e=>window.STATE=e.data)}}}""")
    g.goto(f"http://127.0.0.1:{proxy.server_port}/")
    g.wait_for_timeout(800)
    assert g.evaluate("[mixer.hidden,document.querySelector('#soundb').getAttribute('aria-pressed')]") == [False, "false"] and not tone.opened
    sound_tab = g.locator('[aria-controls="prefs-audio"]')
    assert sound_tab.is_visible()
    sound_tab.tap()
    g.wait_for_selector('[aria-controls="prefs-audio"][aria-current]', timeout=3000)
    assert g.locator("#listen").evaluate("b => b.getBoundingClientRect().bottom <= innerHeight")
    g.wait_for_selector('#listen[aria-pressed="true"]', timeout=3000)     # opening the tab was the first tap, which starts it
    g.wait_for_timeout(2500)
    a = g.evaluate(LISTEN, 4)
    print("playing:", a, g.inner_text("#soundNote"))
    assert abs(a["hz"]-440) < 6 and a["quiet"] < .02 and .3 < a["peak"] < .42
    hiccup[0] = .8
    g.wait_for_timeout(3000)
    a = g.evaluate(LISTEN, 3)
    print("after a 0.8 s hiccup:", a)
    assert a["quiet"] < .04 and a["state"][1] < .75
    tone.play = False
    g.wait_for_timeout(1500)
    print("PC silent:", g.evaluate(LISTEN, .5)["peak"], g.inner_text("#soundNote"))
    tone.play = True
    g.wait_for_timeout(1000)
    a = g.evaluate(LISTEN, 2)
    print("again:", a)
    assert a["quiet"] < .04
    g.evaluate("mine.value=50;mine.dispatchEvent(new Event('input'))")
    g.wait_for_timeout(400)
    a = g.evaluate(LISTEN, 1)
    print("this phone at 50%:", round(a["peak"], 2))
    assert .14 < a["peak"] < .22 and not mix.said
    # the mixer
    g.locator("#mixer").scroll_into_view_if_needed()
    g.wait_for_timeout(700)
    print("faders:", g.evaluate("[...document.querySelectorAll('#faders .fader')].map(e=>e.innerText.replace(/\\s+/g,' ')+(e.querySelector('button').getAttribute('aria-pressed')==='true'?' muted':''))"))
    g.locator("#mixer").screenshot(path=os.environ.get("SHOT", "/tmp/mixer.png"))
    fader = g.locator("#faders input").nth(1)
    fader.evaluate("e=>e.scrollIntoView({block:'center'})")
    g.wait_for_timeout(300)
    box = fader.bounding_box()
    g.mouse.move(box["x"]+box["width"]-9, box["y"]+box["height"]/2)
    g.mouse.down()
    for k in range(20):
        g.mouse.move(box["x"]+box["width"]*(1-k/40), box["y"]+box["height"]/2)
        g.wait_for_timeout(15)
    g.mouse.up()
    g.wait_for_timeout(500)
    print("Stremio dragged to", mix.apps["aa"]["volume"], "in", len(mix.said), "steps, page shows", g.locator("#faders output").nth(1).inner_text())
    assert .45 < mix.apps["aa"]["volume"] < .6 and g.locator("#faders output").nth(1).inner_text() == f"{round(mix.apps['aa']['volume']*100)}%"
    g.locator("#faders button").nth(2).click()
    g.wait_for_timeout(300)
    assert mix.apps["bb"]["muted"] is False
    mix.pc["volume"] = .3
    del mix.apps["bb"]
    g.wait_for_timeout(4500)
    print("changed on the PC:", g.locator("#faders output").nth(0).inner_text(), "| faders left", g.locator("#faders .fader").count())
    assert g.locator("#faders output").nth(0).inner_text() == "30%" and g.locator("#faders .fader").count() == 2
    # pinch sounds beside the PC's sound: the same context, and the tone goes on
    g.evaluate("navigator.audioSession||Object.defineProperty(navigator,'audioSession',{value:{type:'playback'}})")
    g.evaluate("window.ticking=setInterval(()=>chirp('click'),100)")
    a = g.evaluate(LISTEN, 2)
    print("with ticks:", a, g.evaluate("navigator.audioSession.type"))
    assert abs(a["hz"]-440) < 6 and a["quiet"] < .04 and g.evaluate("navigator.audioSession.type") == "playback"
    opened = tone.opened
    g.evaluate("document.querySelector('#soundb').click()")
    g.wait_for_timeout(600)
    a = g.evaluate(LISTEN, 1)
    print("ticks alone:", a["peak"], g.evaluate("navigator.audioSession.type"))
    assert a["peak"] == 0 and tone.opened == opened and not tone.out and g.evaluate("[navigator.audioSession.type,EARS.state]") == ["ambient", "running"]
    g.evaluate("clearInterval(ticking);document.querySelector('#soundb').click()")
    g.wait_for_timeout(1500)
    a = g.evaluate(LISTEN, 1)
    print("PC sound again:", a)
    assert abs(a["hz"]-440) < 9 and g.evaluate("navigator.audioSession.type") == "playback"
    # stops
    g.evaluate("setShade(true)")
    g.wait_for_timeout(1500)
    print("everything hidden: listeners", len(tone.out), g.locator("#listen").get_attribute("aria-pressed"))
    assert not tone.out and g.evaluate("chirp('click')||EARS.state") == "suspended"
    seen = mix.asked
    g.wait_for_timeout(3000)
    assert mix.asked == seen
    g.evaluate("setShade(false)")
    g.evaluate("scrollTo(0,0)")
    g.evaluate("document.querySelector('#soundb').click()")       # allowed now: the phone has already let sound start
    g.wait_for_timeout(1500)
    print("shortcut button: listeners", len(tone.out))
    assert len(tone.out) == 1
    g.close()
    time.sleep(1.5)
    print("page closed: listeners", len(tone.out), "| errors", errors)
    assert not tone.out and not errors
    b.close()
print("OK")
