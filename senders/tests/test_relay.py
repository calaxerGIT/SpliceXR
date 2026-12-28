"""Integration with an untouched Splice XR relay, v0.4 or later.

Uses ../sim, or the folder in SPLICE_SIM.
"""
import http.client
import os
import sys
import threading
import time
import unittest
from pathlib import Path

from splicesend.priority import Priority
from splicesend.relay import Relay, RelayRejected
from splicesend.stream import Stream
from helpers import COLORS, Desktop, color_of, near, wait

SIM = os.environ.get("SPLICE_SIM") or str(Path(__file__).resolve().parents[2]/"sim")


@unittest.skipUnless(Path(SIM, "server.py").exists(), "relay source not found")
class RealRelay(unittest.TestCase):
    def serve(self, share=True, port=0):
        sys.path.insert(0, SIM)
        from server import server
        srv = server(port, share=share)
        threading.Thread(target=srv.serve_forever, args=(.05,), daemon=True).start()
        def close():
            srv.shutdown()
            srv.server_close()
        self.addCleanup(close)
        return srv

    def test_live_isolated_view_only_and_expiring(self):
        srv, desk = self.serve(), Desktop(width=1920, height=1080)
        streams = [Stream(i, f"mon-{i}", desk.backend, Relay(srv.server_port), fps=10) for i in range(4)]
        for s in streams:
            self.addCleanup(s.stop)
            s.start()
        snap = srv.desk.snapshot
        self.assertTrue(wait(lambda: all(snap(i)["live"] for i in range(4))))
        for i in range(4):
            self.assertTrue(near(color_of(snap(i)["live"][1]), COLORS[i]))
            self.assertIsNone(srv.desk.event(i, "focus"))          # still view only
        self.assertIsNone(snap(4)["live"])                         # iPhone slot untouched
        self.assertIsNotNone(srv.desk.event(4, "focus"))
        streams[1].stop()
        time.sleep(1.8)
        self.assertEqual([bool(snap(i)["live"]) for i in range(5)], [True, False, True, True, False])

    def test_static_screen_never_expires(self):
        srv, desk = self.serve(), Desktop(1)
        desk.animate = False
        s = Stream(0, "mon-0", desk.backend, Relay(srv.server_port))
        self.addCleanup(s.stop)
        s.start()
        self.assertTrue(wait(lambda: srv.desk.snapshot(0)["live"]))
        for _ in range(100):
            self.assertTrue(srv.desk.snapshot(0)["live"])
            time.sleep(.05)

    def get(self, srv, path, **headers):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=3)
        c.request("GET", path, headers=headers)
        r = c.getresponse()
        body = r.read()
        c.close()
        return r, body

    def test_v05_additions(self):
        srv, desk = self.serve(), Desktop(4)
        if self.get(srv, "/priority")[0].status == 404:
            self.assertIsNone(Priority(srv.server_port).ask())      # v0.4: no preference
            self.skipTest("relay is older than v0.5")
        hint = Priority(srv.server_port, .1).start()
        self.addCleanup(hint.stop)
        streams = [Stream(i, f"mon-{i}", desk.backend, Relay(srv.server_port), fps=20, priority=hint) for i in range(4)]
        for s in streams:
            self.addCleanup(s.stop)
            s.start()
        self.assertTrue(wait(lambda: all(srv.desk.snapshot(i)["live"] for i in range(4))))
        self.get(srv, "/frame/2", **{"X-Five-Quality": "full"})
        self.assertTrue(wait(lambda: hint.slot == 2))
        time.sleep(.3)
        before = [s.stats.sent for s in streams]
        time.sleep(3)
        rate = [(s.stats.sent-b)/3 for s, b in zip(streams, before)]
        self.assertGreater(rate[2], 14)
        self.assertTrue(all(rate[i] < 7 for i in (0, 1, 3)), rate)
        # A static screen is re-sent byte for byte, so the viewer gets 304 and no image.
        desk.animate = False
        time.sleep(.5)
        tag = self.get(srv, "/frame/2")[0].headers["ETag"]
        time.sleep(1.2)
        r, body = self.get(srv, "/frame/2", **{"If-None-Match": tag})
        self.assertEqual((r.status, body), (304, b""))
        # An expired live screen says so instead of showing the simulation.
        streams[0].stop()
        time.sleep(1.8)
        self.assertEqual(self.get(srv, "/frame/0")[0].status, 503)

    def test_share_disabled(self):
        srv = self.serve(share=False)
        from splicesend.encode import encode
        with self.assertRaises(RelayRejected):
            Relay(srv.server_port).publish(0, encode(8, 8, bytes(256)))


if __name__ == "__main__":
    unittest.main()
