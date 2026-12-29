"""The opened screen as video, end to end, in Chrome on this computer. No real screen, phone or Tailscale.

From senders run  python tools/check_video.py  with Playwright and requirements-video.txt installed. Add
--bench to compare JPEG and video. The test address 127.0.0.1 is given to Video by hand, which phone.py never does.
"""
import os
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent / "sim")]

from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

import phone  # noqa: E402
from server import Desk  # noqa: E402
from splicesend import rtc  # noqa: E402
from splicesend.monitors import CaptureError, Monitor  # noqa: E402
from splicesend.stream import Stream  # noqa: E402

BITS = 8


def scenes(w, h, n=24):
    """Scrolling text beside a moving colour picture. Eight squares at the top left number each one."""
    font, made = ImageFont.load_default(15), []
    noise = Image.effect_noise((w // 8, h // 6), 90).resize((w // 2, h * 2 // 3), Image.Resampling.BICUBIC)
    for i in range(n):
        im = Image.new("RGB", (w, h), "#1e1e1e")
        d = ImageDraw.Draw(im)
        for y in range(0, h + 20, 20):
            row = y // 20 + i
            d.text((12, y), f"{row % 97:04} def capture_{row % 13}(self, frame): return monitor[{row * 7 % 31}]  # relay", font=font,
                   fill=("#d4d4d4", "#9cdcfe", "#ce9178", "#6a9955")[row % 4])
        art = Image.merge("RGB", [noise.transform(noise.size, Image.Transform.AFFINE, (1, 0, k * i % 90, 0, 1, i * 3)) for k in (5, 7, 11)])
        im.paste(art, (w // 2, h // 6))
        for b in range(BITS):
            d.rectangle((b * 40, 0, b * 40 + 39, 39), fill="white" if i >> b & 1 else "black")
        made.append(im.tobytes("raw", "BGRX"))
    return made


class Screen:
    """A pretend monitor. Moving, still, or gone."""

    def __init__(self, slot, w, h, pictures):
        self.monitor, self.size, self.pictures = Monitor(f"m{slot}", "Fake", 0, 0, w, h, True), (w, h), pictures
        self.moving, self.gone, self.n, self.at = True, False, 0, {}

    def monitors(self):
        if self.gone:
            raise CaptureError("gone")
        return [self.monitor]

    def grab(self, monitor):
        self.n += self.moving
        i = self.n % len(self.pictures)
        if self.moving:
            self.at[i] = time.time() * 1000
        return *self.size, self.pictures[i]

    def close(self):
        pass


class Straight:
    """Publishes to the desk without the relay's own web server."""

    def __init__(self, desk):
        self.desk = desk

    def publish(self, slot, jpeg):
        self.desk.publish(slot, jpeg)


class Rig:
    def __init__(self, sizes, video=True, pictures=24):
        self.desk = Desk()
        self.watched = type("Watched", (), dict(asked=self.desk.asked, slot=None))()
        self.screens = [Screen(i, w, h, scenes(w, h, pictures)) for i, (w, h) in enumerate(sizes)]
        self.streams = [Stream(i, s.monitor.id, lambda s=s: s, Straight(self.desk), fps=45, background_fps=10, priority=self.watched)
                        for i, s in enumerate(self.screens)]
        self.srv = phone.phone_server(self.desk, "me@example.com", 0, mouse=object(), mirror=phone.Mirror())
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        self.srv.origin, self.srv.screens = self.url, len(sizes)
        self.srv.video = rtc.Video("127.0.0.1", self.desk.asked, [lambda: self.streams], sent=self.srv.sent,
                                   welcome=lambda a: a == "127.0.0.1") if video else None
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        for s in self.streams:
            s.start()

    def close(self):
        if self.srv.video:
            self.srv.video.close()
        for s in self.streams:
            s.stop()
        self.srv.shutdown()
        self.srv.server_close()


def bridge(route):
    """The page's own names are private to it, so let run() reach them."""
    r = route.fetch()
    route.fulfill(response=r, body=r.text().replace("function watch(now){", "window.run=code=>eval(code)\nfunction watch(now){", 1))


WATCHER = """
 window.seen=[];const c=document.createElement('canvas');c.width=80;c.height=10;const g=c.getContext('2d',{willReadFrequently:true}),was=frame
 frame=(s,pic)=>{was(s,pic);if(!pic||s!==S[cur])return
  g.drawImage(pic,0,0,pic.width*320/WIDE,pic.width*40/WIDE,0,0,80,10);const d=g.getImageData(0,5,80,1).data
  let n=0;for(let b=0;b<8;b++)if(d[(b*10+5)*4]>127)n|=1<<b
  seen.push([n,performance.timeOrigin+performance.now(),pic===film?.v])}"""


def browser_page(pw, rig):
    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/google-chrome"),
                                 args=["--allow-loopback-in-peer-connection", "--autoplay-policy=no-user-gesture-required"])
    page = browser.new_page(viewport={"width": 852, "height": 393}, extra_http_headers={"Tailscale-User-Login": "me@example.com"})
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.route(rig.url + "/", bridge)
    page.goto(rig.url)
    js = lambda code: page.evaluate("code=>run(code)", code)
    page.until = lambda code, seconds=8: page.wait_for_function("code=>run(code)", arg=code, timeout=seconds * 1000)
    page.until("!!S[0].live")
    return browser, page, js


def bench(pw, size, video, seconds=8):
    import statistics
    rig = Rig([size], video)
    browser, page, js = browser_page(pw, rig)
    try:
        js(WATCHER.replace("WIDE", str(size[0])))
        js("openOne(0)")
        if video:
            page.until("!!(S[0].film)")
        time.sleep(3)
        js("seen.length=0")
        s = rig.streams[0].stats
        first, cpu, began, took, made = js("S[0].bytes||0"), time.process_time(), time.time(), s.captured, s.encoded
        session = rig.srv.video.sessions()[0] if video else None
        size0, frames0 = (session.size, session.frames) if video else (0, 0)
        time.sleep(seconds)
        spent, cpu = time.time() - began, time.process_time() - cpu
        seen, sent = js("seen"), (session.size - size0 if video else js("S[0].bytes") - first)
        late = []
        for n, at, was_video in seen:
            t = rig.screens[0].at.get(n)
            if t and 0 <= at - t < 400:        # the number comes round again, so older than that is unknown
                late.append(at - t)
        assert all(x[2] == video for x in seen), "the wrong kind was measured"
        print(f"{size[0]}x{size[1]} {'video' if video else 'JPEG ':5} shown {len(seen)/spent:5.1f}/s  taken {(s.captured-took)/spent:4.1f}/s  "
              f"JPEGs made {(s.encoded-made)/spent:4.1f}/s  {sent*8/spent/1e6:5.1f} Mbit/s  delay median {statistics.median(late):.0f} ms, "
              f"95% {statistics.quantiles(late, n=20)[18]:.0f} ms  sender CPU {100*cpu/spent:.0f}% of a core"
              + (f"  encoded {(session.frames-frames0)/spent:.1f}/s, aiming at {session._rate.target/1e6:.1f} Mbit/s" if video else ""), flush=True)
        assert not page.errors, page.errors
    finally:
        browser.close()
        rig.close()


def check(pw):
    rig = Rig([(1280, 720), (1602, 901)])
    browser, page, js = browser_page(pw, rig)
    video, asked = rig.srv.video, []
    page.on("request", lambda r: asked.append(r.url.rsplit("/", 2)[-1] if "/frame/" in r.url else r.url))

    def until(what, seconds=8):
        end = time.time() + seconds
        while time.time() < end:
            page.wait_for_timeout(50)
            if what():
                return True
        return False
    try:
        page.wait_for_timeout(800)
        assert not video.sessions(), "video started in the room, where nothing is opened"
        js("openOne(0)")
        assert until(lambda: js("S[0].film&&S[0].live===film.v")), "video did not start"
        page.wait_for_timeout(1200)
        asked.clear()
        n = js("S[0].count")
        page.wait_for_timeout(1500)
        assert "0" not in asked and "1" in asked, "JPEGs of the opened screen were still asked for, or none of the other"
        assert js("S[0].count") - n > 15, "video does not move"
        made = rig.streams[0].stats.encoded
        page.wait_for_timeout(1000)
        assert rig.streams[0].stats.encoded - made <= 4, "JPEGs are still made for nobody"
        print("plays, and its JPEGs stop:", video.sessions()[0].encoder_name)

        js("sz=2;paint()")
        assert js("big.style.transform.includes('scale(2)')&&big.width===1280")
        page.set_viewport_size({"width": 393, "height": 852})
        page.wait_for_timeout(500)
        assert js("S[0].film&&big.width===1280"), "turning the phone stopped it"
        page.set_viewport_size({"width": 852, "height": 393})

        rig.screens[0].moving = False
        page.wait_for_timeout(4000)
        assert js("S[0].film&&film.fails===0"), "a still screen was taken for a stuck one"
        rig.screens[0].moving = True

        first = video.sessions()[0]
        js("openOne(1)")
        assert until(lambda: js("S[1].film&&!S[0].film&&S[1].live===film.v")), "switching did not follow"
        assert len(video.sessions()) == 1 and video.sessions()[0] is not first and video.sessions()[0].slot == 1
        assert js("[big.width,big.height]") == [1602, 900] and js("S[0].live!==film.v")

        js("setShade(true)")
        assert js("!film.s&&!S[1].live&&!big.getContext('2d').getImageData(9,9,1,1).data[3]"), "still visible while hidden"
        assert until(lambda: not video.sessions(), 3), "the PC still sends to a hidden page"
        n = js("S[1].count")
        page.wait_for_timeout(700)
        assert js("!film.s&&!S[1].live") and js("S[1].count") == n
        js("setShade(false)")
        page.until("!!(S[1].live)")
        js("openOne(1)")
        assert until(lambda: js("S[1].film")), "it did not come back after hiding"

        js("closeOne()")
        assert until(lambda: not video.sessions(), 3) and js("S[1].live&&S[1].live!==film.v"), "closing left it running"

        js("film.next=0;openOne(0)")
        assert until(lambda: js("S[0].film"))
        # The network goes quiet without a goodbye, as it does when a phone changes networks.
        session = video.sessions()[0]
        session.offer = lambda item: None
        session._again, session._last, session._new = 99, None, None
        began = time.time()
        assert until(lambda: js("!S[0].film"), 4), "a stuck video was not noticed"
        n = js("S[0].count")
        assert until(lambda: js("S[0].count") > n and js("S[0].live instanceof ImageBitmap"), 3), "JPEG did not take over"
        print(f"stuck video replaced by JPEG after {time.time() - began:.1f} s")
        assert until(lambda: js("S[0].film"), 9), "video was not tried again"

        js("Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});document.dispatchEvent(new Event('visibilitychange'))")
        assert until(lambda: not video.sessions(), 3), "it kept playing in the background"
        js("delete document.hidden")

        rig.srv.video = None            # a PC that no longer offers it
        js("film.next=0;S[0].wake?.()")
        page.wait_for_timeout(1500)
        n = js("S[0].count")
        page.wait_for_timeout(800)
        assert js("S[0].count") > n and not js("S[0].film"), "JPEG does not carry on without video"
        assert not page.errors, page.errors
        print("video checks passed")
    finally:
        rig.srv.video = video
        browser.close()
        rig.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        if "--bench" in sys.argv:
            for size in ((1600, 900), (1920, 1080)):
                for kind in (False, True):
                    bench(pw, size, kind)
        else:
            check(pw)
