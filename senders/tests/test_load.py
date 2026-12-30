"""How much is done, and what is left behind. Counts, not speeds: those are in tests/bench_load.py."""
import http.client
import io
import socket
import sys
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import phone
from PIL import Image
from server import Demand, Desk, server
from splicesend import encode, stream
from splicesend.monitors import CaptureError, Monitor
from splicesend.popout import Backend, Feed, Popouts
from splicesend.priority import Budget
from splicesend.relay import Relay
from splicesend.stream import Mailbox, Stream
from splicesend.wgc import WindowCapture


def wait(check, seconds=8):
    end = time.monotonic() + seconds
    while not check() and time.monotonic() < end:
        time.sleep(.005)
    return check()


class Window:
    """A window of a few pixels that can change, move away, be minimized or be closed."""

    def __init__(self, key=("a", 1), label="a", slot=6, welcome=None):
        self.key, self.id, self.size, self.n = key, f"window-{slot}", (64, 48), 0
        self.closed = self.minimized = False
        self.still, self.grabs = False, 0

    def thin(self, on):
        pass

    def gone(self):
        return self.closed

    def monitor(self):
        return None if self.minimized or self.closed else Monitor(self.id, "a", 0, 0, *self.size, False, True)

    def grab(self):
        self.grabs += 1
        self.n += not self.still
        w, h = self.size
        return w, h, bytes([self.n % 251, 120, 30, 0]) * (w * h)


def hint(budget=True):
    asked = Demand()
    if budget:
        asked.budget = Budget(asked)
    return SimpleNamespace(slot=None, asked=asked)


class Resting(unittest.TestCase):
    def setUp(self):
        p = patch.object(stream, "RESTING", .3)
        p.start()
        self.addCleanup(p.stop)
        self.priority, self.window = hint(), Window()
        self.window.id = "m"

    def go(self, slot, relay, backend):
        s = Stream(slot, "m", lambda: backend, relay, fps=60, priority=self.priority)
        self.addCleanup(s.stop)
        s.start()
        return s

    def serve(self, srv):
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv

    def ask(self, srv, slot, quality="full", **extra):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=9)
        c.request("GET", f"/frame/{slot}", headers={"X-Five-Quality": quality, "X-Splice-Page": "page0001", **extra})
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, data

    def test_a_window_nobody_asks_for_costs_nothing_and_comes_back_at_once(self):
        feed = Feed()
        self.go(6, feed, Backend(self.window, feed))
        srv = self.serve(phone.watch_server(SimpleNamespace(asked=self.priority.asked, lock=threading.Lock()), None, None, 0,
                                            SimpleNamespace(feed=lambda slot: feed)))
        for quality, extra in (("full", {"X-Splice-Viewer": "viewer001"}), ("preview", {"X-Splice-Size": "0"})):
            self.assertTrue(wait(lambda: 6 in self.priority.asked.resting))
            time.sleep(.05)
            grabs = self.window.grabs
            time.sleep(.3)
            self.assertEqual(self.window.grabs, grabs)
            before = self.window.n
            status, jpeg = self.ask(srv, 6, quality, **extra)
            self.assertEqual(status, 200)               # not a 503, and not what was there before
            self.assertGreater(self.window.n, before)

    def test_a_monitor_nobody_asks_for_too(self):
        closed = []

        class Screen:
            monitors = lambda _: [self.window.monitor()]        # noqa: E731
            grab = lambda _, m: self.window.grab()              # noqa: E731
            close = lambda _: closed.append(1)                  # noqa: E731
        relay = self.serve(server(0, share=True))
        relay.desk.asked = self.priority.asked
        self.go(1, Relay(relay.server_address[1]), Screen())
        self.assertTrue(wait(lambda: 1 in self.priority.asked.resting))
        self.assertTrue(closed)                         # no screen handle is kept
        grabs = self.window.grabs
        time.sleep(.3)
        self.assertLessEqual(self.window.grabs, grabs + 1)
        self.assertEqual(self.ask(relay, 1)[0], 200)
        self.assertGreater(self.window.grabs, grabs)

    def test_one_that_cannot_be_captured_answers_and_does_not_keep_anybody_waiting(self):
        feed = Feed()
        self.go(6, feed, Backend(self.window, feed))
        self.assertTrue(wait(lambda: 6 in self.priority.asked.resting))
        self.window.minimized = True
        self.priority.asked.record(6, True, "page0001", .5)
        self.priority.asked.rouse(6, 8)
        self.assertNotIn(6, self.priority.asked.resting)

    def test_stopping_while_it_rests(self):
        feed = Feed()
        s = self.go(6, feed, Backend(self.window, feed))
        self.assertTrue(wait(lambda: 6 in self.priority.asked.resting))
        self.assertTrue(s.stop())
        self.assertFalse(self.priority.asked.resting)

    def test_video_or_a_touch_keeps_it_awake(self):
        asked = Demand()
        self.assertTrue(asked.rest(1, 5))
        asked.risen(1)
        for used in (lambda: asked.hold(1), lambda: asked.touch(2), lambda: asked.record(3, False)):
            used()
        self.assertEqual([asked.rest(s, 5) for s in (1, 2, 3, 4)], [False, False, False, True])


class Encoding(unittest.TestCase):
    def test_only_what_somebody_wants(self):
        feed, asked, made = Feed(), hint(False), []
        s = Stream(6, "m", None, feed, priority=asked)
        real = feed.publish
        feed.publish = lambda slot, jpeg: (made.append(bytes(jpeg)), real(slot, jpeg))
        self.addCleanup(s.stop)
        with patch.object(stream, "encode", lambda w, h, data, **_: data):
            s._threads = [threading.Thread(target=f, daemon=True) for f in (s._encode, s._publish)]
            for t in s._threads:
                t.start()

            def shot(n):
                s.shots.put((time.monotonic(), (1, 1, b"%d" % n), True, s._valid))
            shot(0)
            self.assertTrue(wait(lambda: made == [b"0"]))
            feed.life = 60                      # so that keeping it alive does not count here
            for n in range(1, 6):
                shot(n)
                time.sleep(.01)
            self.assertTrue(wait(lambda: feed.behind))
            self.assertEqual(made, [b"0"])
            feed.latest()                       # somebody fetched it, so the next one is made, and it is the newest
            self.assertTrue(wait(lambda: len(made) == 2))
            self.assertEqual(made[1], b"5")
            number = feed.latest(False)[0]
            shot(6)
            self.assertTrue(wait(lambda: feed.behind))
            self.assertEqual(len(made), 2)      # looking alone is not fetching
            feed.wait_for_frame(number, 8)      # but waiting is wanting
            self.assertEqual(feed.latest(False)[1], b"6")

    def test_an_unwanted_one_stays_live(self):
        feed = Feed()
        feed.life = .2
        feed.latest()
        self.assertTrue(feed.wanted(0))
        feed.publish(6, b"a")
        self.assertFalse(feed.wanted(0))
        self.assertTrue(feed.wanted(5))         # in time, without anybody asking
        self.assertTrue(feed.fresh())

    def test_a_pipe_gives_the_same_jpeg_and_leaves_no_thread(self):
        im = Image.effect_noise((640, 360), 90).convert("RGB")      # more than a pipe holds
        memory = io.BytesIO()
        im.save(memory, "JPEG", quality=88, subsampling=0)
        self.assertGreater(memory.tell(), 100_000)
        self.assertEqual(encode._jpeg(im, quality=88, subsampling=0), memory.getvalue())
        raw = im.convert("RGBA").tobytes("raw", "BGRA")
        with patch.object(encode.os, "pipe", side_effect=OSError):
            without = encode.encode(640, 360, raw)
        self.assertEqual(encode.encode(640, 360, raw), without)
        self.assertRaises(ValueError, encode._jpeg, im, quality="none")
        self.assertFalse([t for t in threading.enumerate() if t.name == "jpeg"])

    def test_a_half_loaded_opencv_is_no_trouble(self):
        raw = bytes(1600 * 900 * 4)
        with patch.dict(sys.modules, cv2=SimpleNamespace(), numpy=SimpleNamespace()):
            with Image.open(io.BytesIO(encode.encode(1600, 900, raw, moving=True))) as im:
                self.assertEqual(im.size, (1280, 720))

    def test_mailbox_sleeps_until_it_is_closed(self):
        box, got = Mailbox(), []
        t = threading.Thread(target=lambda: got.append(box.take()))
        t.start()
        box.close()
        t.join(8)
        self.assertEqual(got, [None])


class Lifecycle(unittest.TestCase):
    def test_200_windows_leave_nothing(self):
        before, open_now, most = threading.active_count(), set(), [0]

        class Capture:
            method = last_method = "WGC"

            def __init__(self, window):
                self.window = window
                open_now.add(self)
                most[0] = max(most[0], len(open_now))

            def read(self, timeout, expected_size):
                time.sleep(.001)
                return self.window.grab()

            def close(self):
                open_now.discard(self)
        apps = Mock()
        apps.key.side_effect = lambda t: (t, 1)
        apps.resolve.side_effect = lambda t: (t, dict(title=str(t), minimized=False, group=None, slot=0))
        priority = hint()
        with patch("splicesend.popout.Backend.__init__.__defaults__", (lambda: False, Capture)):
            out = Popouts(apps, Mock(), priority, Window)
            for n in range(200):
                slot = out.open(n)["slot"]
                priority.asked.record(slot, True, "page0001", .5)
                feed, window = out.feed(slot), out._out[slot]["window"]
                if n % 20 == 0:
                    self.assertTrue(wait(feed.fresh))
                if n % 5 == 1:
                    window.size = 80, 40
                if n % 5 == 2:
                    window.minimized = True
                if n % 5 == 3:                  # closed on the PC, not sent back
                    window.closed = True
                    self.assertIsNone(out.feed(slot))
                else:
                    self.assertTrue(out.close(slot))
                self.assertIsNone(feed.latest())
        self.assertTrue(wait(lambda: threading.active_count() <= before))
        self.assertEqual(open_now, set())
        self.assertLessEqual(most[0], 10)

    def test_a_window_that_hangs_while_it_opens_does_not_hold_up_the_others(self):
        apps, hang, stuck = Mock(), threading.Event(), threading.Event()
        apps.key.side_effect = lambda t: (t, 1)
        apps.resolve.side_effect = lambda t: (t, dict(title=t, minimized=t == "b", group=None, slot=0))
        apps.desktop.activate.side_effect = lambda *_: (stuck.set(), hang.wait(8))
        out = Popouts(apps, Mock(), None, Window)
        self.addCleanup(out.stop)
        out.open("a")
        t = threading.Thread(target=out.open, args=("b",))
        t.start()
        self.assertTrue(stuck.wait(8))
        got = []
        other = threading.Thread(target=lambda: got.append((out.feed(6), out.listing(), out.streams())))
        other.start()
        other.join(4)
        self.assertTrue(got and got[0][0])
        hang.set()
        t.join(8)
        self.assertEqual([o["slot"] for o in out.listing()], [6, 7])

    def test_viewers_that_vanish_leave_no_threads(self):
        feed = Feed()
        srv = phone.watch_server(Desk(), None, None, 0, SimpleNamespace(feed=lambda slot: feed))
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        before = threading.active_count()
        feed.publish(6, bytes(1_900_000))
        for n in range(40):
            c = socket.create_connection(srv.server_address)
            c.sendall(b"GET /frame/6 HTTP/1.0\r\nHost: 127.0.0.1\r\nX-Splice-Viewer: vanish%02d\r\nX-Five-Quality: full\r\n\r\n" % n)
            if n % 2:
                c.recv(10)
            c.close()
        self.assertTrue(wait(lambda: threading.active_count() <= before))
        self.assertLessEqual(len(srv.given), 64)
        self.assertEqual(feed._waiting, 0)


class Sessions(unittest.TestCase):
    """Windows Graphics Capture on a simulated clock."""

    def setUp(self):
        self.now = 100.
        clock = patch("splicesend.wgc.monotonic", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.window = Mock(key=(17, 39))
        self.window.find.return_value = (17, "visible", "outer")
        self.window.capture.side_effect = lambda *_: (1, 1, b"%04d" % (self.now * 10 % 1e4))    # it goes on changing
        self.made = []

        def factory(**options):
            self.assertEqual(options, dict(window_hwnd=17, cursor_capture=False))
            session = Mock(handlers={})
            session.event.side_effect = lambda f: session.handlers.setdefault(f.__name__, f)
            self.made.append(session)
            return session
        self.capture = WindowCapture(self.window, factory=factory)
        self.addCleanup(self.capture.close)

    def emit(self, data=b"live", session=-1, size=(1, 1)):
        self.made[session].handlers["on_frame_arrived"](SimpleNamespace(width=size[0], height=size[1], frame_buffer=memoryview(data)), None)

    def read(self, later=.3):
        self.now += later
        return self.capture.read(0, expected_size=(1, 1))[2]

    def running(self):
        return sum(not s.start_free_threaded.return_value.stop.called for s in self.made)

    def test_one_that_dies_without_a_word_is_replaced(self):
        self.emit()
        self.assertEqual(self.read(.1), b"live")
        seen = [self.read() for _ in range(3)]
        self.assertEqual(len(set(seen)), 3)             # never the old picture
        self.assertEqual((self.capture.method, self.running()), ("PrintWindow", 0))
        self.read(2.1)
        self.assertEqual((len(self.made), self.capture.method), (2, "PrintWindow"))     # goes on until the new one shows
        self.emit(b"late", 0)                           # the dead one is not listened to
        self.assertNotEqual(self.read(.02), b"late")
        self.emit(b"back")
        self.assertEqual(self.read(.02), b"back")
        self.assertEqual((self.capture.method, self.running()), ("WGC", 1))
        self.made[0].handlers["on_closed"]()
        self.emit(b"more")
        self.assertEqual(self.read(.02), b"more")

    def test_a_quiet_window_keeps_its_session(self):
        self.window.capture.side_effect = lambda *_: (1, 1, b"same")
        self.emit()
        self.read(.1)
        for _ in range(50):
            self.read()
        self.assertEqual((self.capture.method, len(self.made)), ("WGC", 1))

    def test_it_is_tried_less_and_less_often(self):
        self.made[0].handlers["on_closed"]()
        for _ in range(3000):                           # ten minutes in which no session ever shows anything
            self.read(.2)
        self.assertEqual(self.capture.method, "PrintWindow")
        self.assertLessEqual(len(self.made), 16)
        self.assertLessEqual(self.running(), 1)
        self.capture.close()
        self.assertEqual(self.running(), 0)

    def test_the_wrong_size_for_long_is_no_use(self):
        for _ in range(WindowCapture.ODD):
            self.emit(b"12345678", size=(2, 1))
            self.assertNotEqual(self.read(.02), b"12345678")
        self.assertEqual((self.capture.method, self.running()), ("PrintWindow", 0))

    def test_a_closed_window_ends_it(self):
        self.window.find.return_value = None
        self.assertRaises(CaptureError, self.read)
        self.assertEqual(self.running(), 0)


if __name__ == "__main__":
    unittest.main()
