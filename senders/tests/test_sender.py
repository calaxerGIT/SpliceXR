import io
import json
import os
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path

from PIL import Image
from splicesend import cli, stream
from splicesend.encode import MAX_BYTES, encode
from splicesend.locks import SlotBusy, acquire
from splicesend.monitors import ScreenBackend, identify, unsupported_reason
from splicesend.relay import Relay
from splicesend.stream import Mailbox, QualityControl, Stream
from helpers import COLORS, Desktop, StubRelay, color_of, mon, near, wait


class Streaming(unittest.TestCase):
    def setUp(self):
        self.desk = Desktop()
        self.relay = StubRelay()
        self.addCleanup(self.relay.close)
        self.streams = []

    def go(self, slots=(0, 1, 2, 3), **kw):
        for i in slots:
            s = Stream(i, f"mon-{i}", self.desk.backend, Relay(self.relay.port), **{"fps": 30, **kw})
            self.streams.append(s)
            self.addCleanup(s.stop)
            s.start()

    def has(self, slots, since=0):
        return all(any(t > since for t, _ in self.relay.frames[i]) for i in slots)

    def test_four_screens_map_to_their_own_slots(self):
        self.go()
        self.assertTrue(wait(lambda: all(len(self.relay.frames[i]) > 5 for i in range(4))))
        for i in range(4):
            for _, f in self.relay.frames[i]:
                self.assertTrue(near(color_of(f), COLORS[i]))
        self.assertEqual(self.relay.frames[4], [])
        self.assertEqual(self.relay.problems, [])

    def test_mapping_can_cross(self):
        for slot, ident in ((0, 2), (2, 0)):
            s = Stream(slot, f"mon-{ident}", self.desk.backend, Relay(self.relay.port), fps=30)
            self.addCleanup(s.stop)
            s.start()
        self.assertTrue(wait(lambda: self.has((0, 2))))
        self.assertTrue(near(color_of(self.relay.frames[0][-1][1]), COLORS[2]))
        self.assertTrue(near(color_of(self.relay.frames[2][-1][1]), COLORS[0]))

    def test_rearranged_monitors_keep_their_slot(self):
        self.go()
        self.assertTrue(wait(lambda: self.has(range(4))))
        a, b = self.desk.list[:2]
        self.desk.list = [replace(b, left=0), replace(a, left=640), *self.desk.list[2:]]
        mark = time.monotonic()
        self.assertTrue(wait(lambda: self.has(range(4), mark+.2)))
        for i in range(4):
            for _, f in self.relay.frames[i]:
                self.assertTrue(near(color_of(f), COLORS[i]))

    def test_layout_change_during_a_grab_never_leaks_another_monitor(self):
        def swap(_):
            a, b = self.desk.list[:2]
            self.desk.list = [replace(b, left=a.left), replace(a, left=b.left), *self.desk.list[2:]]
        self.desk.during_grab = swap      # every single grab races a rearrangement
        self.go((0,))
        time.sleep(1.2)
        self.assertEqual(self.relay.frames[0], [])
        self.desk.during_grab = None
        self.assertTrue(wait(lambda: self.has((0,))))
        self.assertTrue(all(near(color_of(f), COLORS[0]) for _, f in self.relay.frames[0]))

    def test_unplug_stops_one_screen_and_replug_resumes(self):
        self.go()
        self.assertTrue(wait(lambda: self.has(range(4))))
        gone = self.desk.list.pop(1)
        time.sleep(.4)
        mark = time.monotonic()
        time.sleep(1)
        self.assertFalse(self.has((1,), mark))
        self.assertTrue(self.has((0, 2, 3), mark))
        self.desk.list.append(gone)
        self.assertTrue(wait(lambda: self.has((1,), mark)))

    def test_capture_failure_is_isolated(self):
        self.desk.broken.add("mon-2")
        self.go()
        self.assertTrue(wait(lambda: self.has((0, 1, 3))))
        self.assertEqual(self.relay.frames[2], [])
        self.desk.broken.clear()
        self.assertTrue(wait(lambda: self.has((2,))))

    def test_resolution_change(self):
        self.go((0,))
        self.assertTrue(wait(lambda: self.has((0,))))
        self.desk.list[0] = replace(self.desk.list[0], width=360, height=640)
        def portrait():
            with Image.open(io.BytesIO(self.relay.frames[0][-1][1])) as im:
                return im.size == (360, 640)
        self.assertTrue(wait(portrait))

    def test_relay_restart_recovers(self):
        self.go((0, 3))
        self.assertTrue(wait(lambda: self.has((0, 3))))
        port = self.relay.port
        self.relay.close()
        self.assertTrue(wait(lambda: all("unreachable" in s.stats.state for s in self.streams)))
        time.sleep(1)
        self.assertTrue(all(s.stats.errors < 12 for s in self.streams))   # backoff, not a busy loop
        self.relay = StubRelay(port)
        self.assertTrue(wait(lambda: self.has((0, 3)), 10))
        for i in (0, 3):
            self.assertTrue(near(color_of(self.relay.frames[i][0][1]), COLORS[i]))

    def test_background_screens_slow_down_only_when_another_is_favoured(self):
        class Hint:
            slot = 1
        self.go((0, 1), fps=20, background_fps=4, priority=Hint)
        def rates(seconds=2):
            a = [s.stats.sent for s in self.streams]
            time.sleep(seconds)
            return [(s.stats.sent-x)/seconds for s, x in zip(self.streams, a)]
        time.sleep(.5)
        slow, fast = rates()
        self.assertLess(slow, 6)
        self.assertGreater(fast, 12)
        Hint.slot = None
        time.sleep(.5)
        self.assertGreater(rates()[0], 12)

    def test_rejection_is_reported(self):
        self.relay.status = 400
        self.go((0,))
        self.assertTrue(wait(lambda: "--share" in self.streams[0].stats.state))

    def test_static_screen_still_refreshes_within_a_second(self):
        self.desk.animate = False
        self.go((0,))
        time.sleep(5)
        times = [t for t, _ in self.relay.frames[0]]
        self.assertLess(max(b-a for a, b in zip(times, times[1:])), 1)
        self.assertLess(self.streams[0].stats.encoded, 3)          # re-sent, not re-encoded
        self.assertLess(len(times), 16)

    def test_slow_relay_drops_frames_and_lowers_quality(self):
        self.relay.delay = .15
        self.go((0,))
        self.assertTrue(wait(lambda: self.streams[0].stats.quality < 88))
        self.assertTrue(wait(lambda: self.streams[0].stats.replaced > 5))

    def test_old_frames_are_never_delivered(self):
        s = Stream(0, "mon-0", self.desk.backend, Relay(self.relay.port))
        s.box.put((time.monotonic()-1, encode(8, 8, bytes(256))))
        s._threads = [t := stream.threading.Thread(target=s._publish)]
        t.start()
        time.sleep(.5)
        self.assertTrue(s.stop())
        self.assertEqual(self.relay.frames[0], [])

    def test_stop_ends_threads_and_sending(self):
        self.go()
        self.assertTrue(wait(lambda: self.has(range(4))))
        self.assertTrue(all([s.stop() for s in self.streams]))
        time.sleep(.2)
        count = [len(f) for f in self.relay.frames.values()]
        time.sleep(.6)
        self.assertEqual(count, [len(f) for f in self.relay.frames.values()])


class Units(unittest.TestCase):
    def test_screen_handle_is_reopened_after_a_layout_change(self):
        opened = []
        class FakeMSS:
            ScreenShotError = RuntimeError
            layout = [{}, {"left": 0, "top": 0, "width": 4, "height": 4, "unique_id": "a"}]
            class MSS:
                def __init__(self, **kw):
                    self.monitors = FakeMSS.layout
                def __enter__(self):
                    return self
                def __exit__(self, *a):
                    pass
                def close(self):
                    pass
                def grab(self, rect):
                    opened.append(self)
                    return type("Shot", (), {"width": 4, "height": 4, "raw": bytearray(64)})
        b = ScreenBackend.__new__(ScreenBackend)
        b._mss, b._options, b._grabber, b._layout = FakeMSS, {}, None, None
        for _ in range(2):
            b.grab(b.monitors()[0])
        self.assertIs(opened[0], opened[1])
        FakeMSS.layout = [{}, {**FakeMSS.layout[1], "left": -4}]
        b.grab(b.monitors()[0])
        self.assertIsNot(opened[1], opened[2])

    def test_encode_limits(self):
        noise = os.urandom(3840*2160*4)
        for w, h, data in ((3840, 2160, noise), (1080, 1920, noise[:1080*1920*4]), (5120, 200, bytes(5120*200*4))):
            out = encode(w, h, data)
            self.assertLessEqual(len(out), MAX_BYTES)
            with Image.open(io.BytesIO(out), formats=["JPEG"]) as im:
                self.assertEqual(max(im.size), 1280)
                self.assertAlmostEqual(im.width/im.height, w/h, delta=.05*w/h)

    def test_video_is_smaller_and_sharp_again_when_it_stops(self):
        noise = os.urandom(1280*720*4)
        self.assertLess(len(encode(1280, 720, noise, moving=True)), .6*len(encode(1280, 720, noise)))
        desk, relay = Desktop(1), StubRelay()
        self.addCleanup(relay.close)
        s = Stream(0, "mon-0", desk.backend, Relay(relay.port), fps=30)
        self.addCleanup(s.stop)
        s.start()

        def soft():
            with Image.open(io.BytesIO(relay.frames[0][-1][1])) as im:
                return im.layer[0][1:3] == (2, 2)
        self.assertTrue(wait(lambda: relay.frames[0] and soft()))
        desk.animate = False
        self.assertTrue(wait(lambda: not soft(), 2))

    def test_screens_nobody_sees_are_left_alone(self):
        class Hint:
            slot, asked = 0, {}
        one, two = (Stream(n, "mon-0", None, None, fps=40, background_fps=10, priority=Hint) for n in (0, 1))
        now = time.monotonic()
        self.assertEqual(one._pace(), 1/40)                       # selected
        self.assertEqual(two._pace(), stream.UNSEEN)              # never asked for
        Hint.asked[1] = now, .1
        self.assertAlmostEqual(two._pace(), .1)                   # visible beside it
        Hint.asked[1] = now, .01
        self.assertAlmostEqual(two._pace(), .1)
        Hint.asked[1] = now, 1.2
        self.assertEqual(two._pace(), stream.UNSEEN)              # asked for now and then
        Hint.asked[1] = now-9, .1
        self.assertEqual(two._pace(), stream.UNSEEN)              # no longer
        Hint.slot = None
        self.assertEqual(one._pace(), stream.UNSEEN)              # nobody is watching at all
        self.assertLess(stream.UNSEEN + .3, 1.5)                  # the relay must not think that it stopped

    def test_old_pictures_are_dropped_before_encoding(self):
        from unittest.mock import patch
        s = Stream(0, "mon-0", None, None)
        old, new = (4, 4, b"old"), (4, 4, b"new")
        made = []

        def fake(w, h, data, **_):
            made.append(data)
            s._halt.set()
            return b"jpeg"
        s.shots.put((time.monotonic()-60, old, False, 0))
        with patch("splicesend.stream.encode", fake):
            t = threading.Thread(target=s._encode)
            t.start()
            self.assertTrue(wait(lambda: s.stats.aged == 1))
            s.shots.put((time.monotonic(), new, False, 0))
            t.join(3)
        self.assertEqual(made, [b"new"])

    def test_small_screens_are_not_enlarged(self):
        with Image.open(io.BytesIO(encode(320, 200, bytes(320*200*4)))) as im:
            self.assertEqual(im.size, (320, 200))

    def test_mailbox_keeps_only_newest(self):
        box = Mailbox()
        self.assertFalse(box.put(1))
        self.assertTrue(box.put(2))
        self.assertEqual(box.take(0), 2)
        self.assertIsNone(box.take(0))

    def test_quality_recovers(self):
        q = QualityControl(.05)
        q.record(1)
        self.assertEqual(q.quality, 88)      # one slow send is not a trend
        for _ in range(9):
            q.record(1)
        low = q.quality
        for _ in range(1000):
            q.record(.001)
        self.assertGreater(q.quality, low)

    def test_ids(self):
        def raw(left, **kw):
            return {"left": left, "top": 0, "width": 1920, "height": 1080, **kw}
        def ids(*raws):
            return [m.id for m in identify(list(raws))]
        # Windows paths and serialised EDIDs survive moving and reordering.
        a, b = {"unique_id": r"\\?\DISPLAY#A#UID1"}, {"unique_id": "model=B&serial=7", "output": "DP-1"}
        self.assertEqual(ids(raw(0, **a), raw(1920, **b)), ids(raw(0, **b), raw(1920, **a))[::-1])
        # Twins without a serial: distinct by connector, and unchanged when one is unplugged.
        t1, t2 = ({"unique_id": "model=T", "output": o} for o in ("DP-1", "DP-2"))
        both = ids(raw(0, **t1), raw(1920, **t2))
        self.assertEqual(len(set(both)), 2)
        self.assertEqual(ids(raw(0, **t2)), both[1:])
        # Nothing to go on: the id is tied to geometry and flagged.
        x, y = identify([raw(0), raw(1920)])
        self.assertFalse(x.persistent)
        self.assertNotEqual(x.id, y.id)
        self.assertNotEqual(ids(raw(5)), [x.id])

    def test_session_support(self):
        self.assertIsNone(unsupported_reason({"DISPLAY": ":0"}, "linux"))
        self.assertIsNone(unsupported_reason({}, "win32"))
        self.assertIn("Wayland", unsupported_reason({"DISPLAY": ":0", "XDG_SESSION_TYPE": "wayland"}, "linux"))
        self.assertIn("DISPLAY", unsupported_reason({}, "linux"))
        self.assertIn("Only", unsupported_reason({}, "darwin"))

    def test_slot_lock(self):
        with tempfile.TemporaryDirectory() as d:
            held = acquire(0, 1, d)
            with self.assertRaises(SlotBusy):
                acquire(0, 1, d)
            acquire(1, 1, d).close()
            held.close()
            acquire(0, 1, d).close()


class CommandLine(unittest.TestCase):
    def test_mapping_rules(self):
        self.assertEqual(cli.parse_mapping(["pc3=a", "LINUX=b"]), {2: "a", 3: "b"})
        for bad in ([], ["pc1"], ["pc1="], ["pc4=a"], ["iphone=a"], ["pc1=a", "pc1=b"], ["pc1=a", "pc2=a"]):
            with self.assertRaises(cli.UsageError):
                cli.parse_mapping(bad)

    def test_nothing_is_captured_without_confirmation(self):
        desk = Desktop()
        grabs = []
        desk.during_grab = grabs.append
        args = cli.build_parser().parse_args(["run", "--map", "pc1=mon-0"])
        real, cli.sys.stdin = cli.sys.stdin, io.StringIO("share\n")   # not a terminal
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(cli.run(args, desk.backend), 1)
        finally:
            cli.sys.stdin = real
        self.assertEqual(grabs, [])

    def test_confirm_needs_the_word(self):
        class Terminal(io.StringIO):
            def isatty(self):
                return True
        import builtins
        real = builtins.input
        try:
            for answer, expected in (("", False), ("y", False), ("share", True)):
                builtins.input = lambda _: answer
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(cli.confirm({0: "mon-0"}, [mon(0)], False, Terminal()), expected)
        finally:
            builtins.input = real

    def test_saved_config_round_trip(self):
        relay = StubRelay()
        self.addCleanup(relay.close)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"splice.json"
            args = ["run", "--yes", "--port", str(relay.port), "--seconds", "1"]
            with redirect_stdout(io.StringIO()):
                first = cli.build_parser().parse_args(args+["--map", "pc2=mon-1", "--save", str(path)])
                self.assertEqual(cli.run(first, Desktop().backend), 0)
                self.assertEqual(json.loads(path.read_text()), {"map": {"pc2": "mon-1"}})
                relay.frames[1].clear()
                self.assertEqual(cli.run(cli.build_parser().parse_args(args+["--config", str(path)]), Desktop().backend), 0)
        self.assertTrue(relay.frames[1])


if __name__ == "__main__":
    unittest.main()
