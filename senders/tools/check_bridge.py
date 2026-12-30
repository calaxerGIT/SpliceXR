"""The Halo bridge script in Chrome against the real phone.py server on this computer. The screen, the players and the
programs are made up, so this says nothing about Windows or an iPhone.

From senders run  python tools/check_bridge.py  with Playwright installed.
"""
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import Mock

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE / "tests"), str(HERE.parent / "sim")]

from PIL import Image  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

import phone  # noqa: E402
from server import Desk  # noqa: E402
from splicesend.catalog import Catalog  # noqa: E402
from splicesend.consent import Consent  # noqa: E402
from splicesend.halo import Halo  # noqa: E402
from splicesend.media import Media  # noqa: E402
from splicesend.monitors import Monitor  # noqa: E402
from splicesend.store import Store  # noqa: E402
from splicesend.stream import Stream  # noqa: E402
from test_halo import INSTALLED, FakeApps, Popouts, session, until  # noqa: E402

INCLUDE = '<script src="/halo/bridge.js"></script>'
RECORD = """<script>window.got=[];for(const t of ['media','devices','gaze','workspaces','streams','windows','input','health','connection'])
 addEventListener('splice:'+t,e=>got.push([t,e.detail]))</script>"""


class Screen:
    """A pretend monitor whose colour changes."""
    def __init__(self):
        self.monitor, self.n = Monitor("m0", "Fake", 0, 0, 640, 360, True), 0

    def monitors(self):
        return [self.monitor]

    def grab(self, monitor):
        self.n += 1
        return 640, 360, Image.new("RGB", (640, 360), (self.n % 256, 80, 160)).tobytes("raw", "BGRX")

    def close(self):
        pass


class PC:
    """phone.py's own server. cut() ends every connection, as when the program is closed."""
    def __init__(self, desk, store, port=0, token=None, halo=True):
        self.players = Mock()
        self.players.read.return_value = [session()]
        self.players.command.return_value = True
        self.srv = srv = phone.phone_server(desk, "me@example.com", port, mouse=Mock(admin=False), mirror=phone.Mirror())
        self.port = srv.server_address[1]
        self.url = srv.origin = f"http://127.0.0.1:{self.port}"
        srv.apps, srv.popouts, srv.screens, srv.token = FakeApps(), Popouts(), 1, token or srv.token
        mixer = Mock()
        mixer.listing.return_value = dict(apps=[])
        if halo:
            srv.halo = Halo(srv, store, Catalog(store, lambda: INSTALLED, lambda i: b"png", Mock()), Media(self.players, mixer),
                            Consent(lambda *a: False, freeze=srv.mouse.freeze))
        self.open, take = [], srv.process_request
        srv.process_request = lambda sock, address: (self.open.append(sock), take(sock, address))
        srv.handle_error = lambda *a: None
        threading.Thread(target=srv.serve_forever, daemon=True).start()

    def listeners(self):
        return len(self.srv.halo.hub._subs)

    def cut(self):
        self.srv.shutdown()
        self.srv.server_close()
        for s in self.open:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def main():
    desk, home = Desk(), tempfile.TemporaryDirectory()
    store = Store(Path(home.name) / "halo.json")
    stream = Stream(0, "m0", Screen, desk, fps=10, background_fps=5)
    stream.start()
    pc = PC(desk, store)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))

        def visit(include=True):
            page = browser.new_page(viewport={"width": 852, "height": 393}, extra_http_headers={"Tailscale-User-Login": "me@example.com"})
            page.errors, page.asked = [], []
            page.on("pageerror", lambda e: page.errors.append(str(e)))
            page.on("request", lambda r: "/halo/" in r.url and page.asked.append((r.url.split("/halo/")[1], r.post_data)))

            def add(route):
                r = route.fetch()
                body = r.text().replace("offered=!!window.spliceHalo", "offered=false", 1)      # the page's own client stays out of this
                assert "bridge.js" not in body and body.count("</body>") == 1
                route.fulfill(response=r, body=body.replace("<style>", RECORD + "<style>", 1).replace("</body>", (INCLUDE if include else "") + "</body>"))
            page.route(pc.url + "/", add)
            page.goto(pc.url)
            page.state = lambda name, seconds=8: page.wait_for_function("n=>SpliceHalo.connection.state===n", arg=name, timeout=seconds * 1000)
            page.of = lambda topic: page.evaluate("t=>got.filter(g=>g[0]===t).map(g=>g[1])", topic)
            return page

        page = visit()
        page.state("live")
        page.wait_for_function("SpliceHalo.get('media')?.artUrl&&SpliceHalo.get('devices')&&SpliceHalo.get('streams')&&SpliceHalo.get('windows')")
        m = page.of("media")[-1]
        assert (m["title"], m["artist"], m["playing"], m["artUrl"][:11]) == ("A", "B", True, "data:image/"), m
        assert [(d["id"], d["name"]) for d in page.of("devices")[-1]] == [("pc", "PC"), ("linux", "Linux"), ("phone", "Phone")]
        assert page.wait_for_function("SpliceHalo.get('streams').streams[0].live")
        print("live, media with artwork, devices and the other topics: ok")

        page.evaluate("SpliceHalo.media('next',{revision:SpliceHalo.get('media').revision})")
        pc.players.command.assert_called_once_with("s1", "next", None)
        pc.players.read.return_value = [session(title="Two", track="t2")]
        page.wait_for_function("SpliceHalo.get('media').title==='Two'")
        assert page.evaluate("SpliceHalo.launch('nothing').catch(e=>[e.code,e.status])") in (["not_found", 404], ["not_approved", 403])
        page.evaluate("SpliceHalo.select(0)")
        assert pc.srv.halo.lease.state()["slot"] == 0
        page.evaluate("SpliceHalo.workspaces.save({name:'Desk'})")
        page.wait_for_function("JSON.stringify(SpliceHalo.get('workspaces')).includes('Desk')")
        page.evaluate("SpliceHalo.gaze({x:.123456,y:.5,confidence:1})")
        page.wait_for_function("got.filter(g=>g[0]==='gaze').length===2")      # and null, when nothing follows
        gaze = page.of("gaze")
        assert abs(gaze[0]["x"] - .123456 * 852) < .01 and gaze[1] is None, gaze
        assert not any("123456" in (body or "") or "gaze" in (body or "") for _, body in page.asked)
        print("commands, gaze and no gaze in any request: ok")

        # Headless pages are never hidden, so the page is told that it is.
        hide = "h=>{Object.defineProperty(document,'hidden',{value:h,configurable:true});document.dispatchEvent(new Event('visibilitychange'))}"
        page.evaluate(hide, True)
        page.state("paused")
        assert until(lambda: pc.listeners() == 0, 12), "the PC still has a listener"
        page.evaluate(hide, False)
        page.state("live")
        print("hidden and back: ok")

        token, old = pc.srv.token, pc
        pc.cut()
        page.state("waiting")
        time.sleep(1.5)
        pc = PC(desk, store, old.port, token)
        page.state("live", 20)
        assert old.players.command.call_count == 1 and pc.players.command.call_count == 0
        print("the PC closed and came back: ok")

        pc.cut()
        pc = PC(desk, store, old.port)          # a new token: this page is from before
        page.state("stopped", 30)
        n = len(page.asked)
        time.sleep(3)
        assert len(page.asked) == n and page.of("connection")[-1]["status"] == 403
        assert not page.errors, page.errors
        page.close()
        print("refused, said so and went quiet: ok")

        # The page as it is, and with the script on a PC without Halo
        page = visit(include=False)
        page.wait_for_timeout(1500)
        assert not any("bridge" in a for a, _ in page.asked) and not page.errors and page.evaluate("typeof SpliceHalo") == "undefined", page.errors
        page.close()
        pc.cut()
        pc = PC(desk, store, old.port, halo=False)
        page = visit()
        page.state("off")
        page.wait_for_timeout(1000)
        assert [a for a, _ in page.asked] == ["bridge.js"] and not page.errors, (page.asked, page.errors)
        assert page.evaluate("SpliceHalo.media('next').catch(e=>e.code)") in ("unavailable", "not_found")
        page.close()
        print("without the script, and without Halo on the PC: ok")
        browser.close()
    pc.cut()
    stream.stop()
    home.cleanup()


if __name__ == "__main__":
    main()
