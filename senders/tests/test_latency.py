"""Where the time goes in video, and what is done about it. No graphics card, phone or real network."""
import asyncio
import json
import shutil
import subprocess
import time
import unittest
from unittest.mock import Mock

import test_video
from splicesend import rtc
from splicesend.health import BASIS, Health
from splicesend.latency import Frames, Path, Stages
from test_video import WHY

if not WHY:
    from splicesend import video

JS = test_video.HERE / "room" / "rtc-stats.js"


class Numbers(unittest.TestCase):
    def test_stages(self):
        s = Stages(100)
        self.assertIsNone(s.read(100)["encode_ms"])
        for n in range(20):
            s.made(100 + n / 10, .010 if n % 2 else None, .004, 1250)      # every other one is an old picture again
            s.left(100 + n / 10, .002)
        r = s.read(102)
        self.assertEqual((r["capture_age_ms"], r["encode_ms"], r["queue_ms"], r["encoded_fps"], r["sent_fps"], r["mbps"]), (10, 4, 2, 10, 10, .1))
        self.assertEqual(s.read(110)["encoded_fps"], 0)
        self.assertIsNone(s.read(110)["capture_age_ms"])

    def test_path(self):
        p = Path()
        self.assertEqual(p.read(0), dict(rtt_ms=None, jitter_ms=None, loss=None, network_ms=None))
        p.heard(1, .01, .003, .040)
        self.assertEqual(p.read(2), dict(rtt_ms=40, jitter_ms=3, loss=.01, network_ms=20))
        self.assertIsNone(p.read(60)["rtt_ms"])
        p.heard(2, 0, 0, .180)
        self.assertFalse(p.rough, "one slow report is not enough")
        p.heard(3, 0, 0, .190)
        self.assertTrue(p.rough and not p.bad)
        p.heard(4, 0, 0)                                     # nothing about time
        self.assertTrue(p.rough)
        p.heard(5, 0, 0, .600)
        self.assertTrue(p.bad)
        for t in range(6, 14):                               # another way there, not a queue
            p.heard(t, 0, 0, .200)
        self.assertFalse(p.rough)
        p.heard(20, .2, 0, .200)
        self.assertTrue(p.rough and not p.bad)
        p.heard(21, .5, 0, .200)
        self.assertTrue(p.bad)

    def test_frames_down_at_once_and_up_slowly(self):
        f = Frames(0)
        f.fit(1, 6e6)
        self.assertEqual(f.limit, 45)
        f.fit(2, 1.1e6)
        self.assertEqual(f.limit, 20)
        seen = []
        for t in range(3, 20):
            f.fit(t, 6e6)
            seen.append(f.limit)
        self.assertEqual(seen[:4], [20] * 4)
        self.assertEqual(sorted(set(seen)), [20, 30, 45])
        f.fit(21, 5e5)
        self.assertEqual((f.limit, f.wait), (10, 10))        # that was too soon after a step up

    def test_frames_follow_the_viewer(self):
        f = Frames(0)
        f.viewed(2, dict(fps=40, dropped=1, decode_ms=30))
        self.assertEqual(f.limit, 45)
        f.viewed(4, dict(fps=30, dropped=30))
        self.assertEqual(f.limit, 30)
        self.assertTrue(f.busy(5))
        f.viewed(6, dict(fps=30, dropped=0, decode_ms=90))
        self.assertEqual(f.limit, 20)
        f.viewed(8, dict(fps=20, dropped=0, decode_ms=5))
        f.fit(60, 6e6)
        self.assertEqual(f.limit, 30)


class Reports(unittest.TestCase):
    """streams/report and the health topic, with a pretend Video."""

    GOOD = dict(jitter_buffer_ms=12, decode_ms=4, fps=40, dropped=0)

    def setUp(self):
        self.film = dict(viewer="viewer01", slot=6, encoder="libx264", hardware=False, capture_age_ms=20, encode_ms=5, queue_ms=1, rtt_ms=30,
                         network_ms=15, jitter_ms=2, loss=0, target_mbps=6, fps_limit=30, encoded_fps=30, sent_fps=30, mbps=3)
        self.video = Mock()
        self.video.measured.side_effect = lambda: [self.film]
        self.does = dict(rough=False, fps=30)
        self.video.heard.side_effect = lambda viewer, slot, m: self.does if (viewer, slot) == ("viewer01", 6) else None
        n = dict(taken=0, made=0, grab=0.0, encode=0.0, overlap=0.0, bytes=0, sent=0, wgc=0)
        self.health = Health(lambda: {"0": n, "6": n}, machine=Mock(read=dict), video=lambda: self.video)

    def test_numbers_reach_health(self):
        self.assertEqual(self.health.report("viewer01", 6, self.GOOD)["fps"], 30)
        self.health.report("viewer02", 0, dict(rtt_ms=20, load_ms=5))
        r = self.health.read()
        s, v = r["streams"]["6"], r["viewers"]["viewer01"]
        self.assertEqual((s["transport"], s["encoder"], s["hardware"], s["encode_ms"], s["capture_age_ms"], s["network_ms"]),
                         ("webrtc", "libx264", False, 5, 20, 15))
        self.assertEqual((r["streams"]["0"]["transport"], r["streams"]["0"]["queue_ms"]), ("jpeg", None))
        self.assertEqual((v["transport"], v["rtt_ms"], v["latency_estimate_ms"]), ("webrtc", 30, 20 + 5 + 1 + 15 + 12 + 4))
        self.assertEqual(r["viewers"]["viewer02"]["transport"], "jpeg")
        for k in ("network_ms", "latency_estimate_ms"):
            self.assertIn("estimate", BASIS[k])
        json.dumps(r, allow_nan=False)
        self.health.report("viewer01", 6, dict(jitter_buffer_ms=12, fps=40))         # it does not say how long decoding takes
        self.assertIsNone(self.health.read()["viewers"]["viewer01"]["latency_estimate_ms"])

    def test_bounds(self):
        for bad in (dict(jitter_buffer_ms=1), dict(self.GOOD, rtt_ms=5), dict(self.GOOD, more=1), dict(self.GOOD, fps=True), dict(self.GOOD, fps="4"),
                    dict(self.GOOD, fps=241), dict(self.GOOD, decode_ms=-1), dict(self.GOOD, jitter_buffer_ms=float("nan")),
                    dict(self.GOOD, dropped=float("inf")), dict(self.GOOD, jitter_buffer_ms=None), [self.GOOD], None):
            with self.assertRaises(ValueError, msg=str(bad)):
                self.health.report("viewer01", 6, bad)
        self.video.heard.assert_not_called()

    def test_trouble_lowers_the_level_and_unknown_video_does_not(self):
        self.does = dict(rough=True, fps=10)
        for _ in range(3):
            told = self.health.report("viewer01", 6, self.GOOD)
        self.assertGreater(told["level"], 0)
        self.assertEqual(told["fps"], 10)
        for _ in range(3):
            told = self.health.report("viewer09", 6, self.GOOD)
        self.assertEqual(told["level"], 0)


@unittest.skipUnless(shutil.which("node"), "needs node")
class Page(unittest.TestCase):
    def test_measures(self):
        script = """const {measures:m}=require(process.argv[1]),a={id:'a',ssrc:1,timestamp:1000,jitterBufferEmittedCount:10,framesDecoded:10,
 jitterBufferDelay:.1,totalDecodeTime:.05,framesDropped:1},b={...a,timestamp:3000,jitterBufferEmittedCount:70,framesDecoded:70,jitterBufferDelay:.7,
 totalDecodeTime:.29,framesDropped:4},{totalDecodeTime,framesDropped,...old}=b
console.log(JSON.stringify([m(b,a),m(old,a),m(b,b),m(b,null),m({...b,ssrc:2},a),m({...b,jitterBufferDelay:1e9},a)]))"""
        full, old, *none, wild = json.loads(subprocess.run(["node", "-e", script, str(JS)], capture_output=True, text=True, check=True, timeout=20).stdout)
        self.assertEqual(full, dict(jitter_buffer_ms=10, fps=30, decode_ms=4, dropped=3))
        self.assertEqual(old, dict(jitter_buffer_ms=10, fps=30))
        self.assertEqual(none, [None] * 3)
        self.assertEqual(wild["jitter_buffer_ms"], 10000)


@unittest.skipIf(WHY, WHY)
class Steering(unittest.TestCase):
    def session(self, slot, *used):
        owner = Mock(spec=rtc.Video, chosen=lambda: used[0] if used else None)
        owner._asked = Mock(touched=lambda s: False)
        s = rtc.Session(owner, f"viewer{slot}", slot, Mock(priority=None))
        s.playing = True
        return s

    def test_rate_reacts_to_waiting(self):
        r = video.Rate(0)
        self.assertAlmostEqual(r.heard(5, rough=True), 4_800_000)
        self.assertAlmostEqual(r.heard(5.5, rough=True), 4_800_000)        # the last cut has to show first
        self.assertAlmostEqual(r.heard(7, rough=True, bad=True), 2_400_000)
        self.assertAlmostEqual(r.heard(9, loss=.2, rough=True, hold=True), 2_400_000)

    def test_the_screen_in_use_gives_way_last(self):
        a, b = self.session(0, 0), self.session(6, 0)
        for s in (a, b):
            s.owner.sessions = lambda: [a, b]
            s.owner.in_use = lambda x: rtc.Video.in_use(s.owner, x)
            s.owner.others_first = lambda x, now: rtc.Video.others_first(s.owner, x, now)
        sender = Mock(_ssrc=1, _RTCRtpSender__lsr=7, _RTCRtpSender__lsr_time=0)

        def report(s, now, loss):
            s._report(now, Mock(fraction_lost=int(loss * 256), jitter=900, lsr=7, dlsr=int((now - .05) * 65536)), sender)
            s._rate.heard(now, None, s.path.loss, s.path.rough, s.path.bad, s._held)
        t = time.monotonic() + 10
        report(a, t, .2)
        self.assertEqual((a._rate.target, b._rate.target), (6_000_000, 4_800_000))
        self.assertAlmostEqual(a.path.rtt, .05, 3)
        report(a, t + 1.1, .2)
        self.assertEqual((a._rate.target, b._rate.target), (4_800_000, 4_800_000))
        report(b, t + 2.2, .2)                               # the other one never makes the one in use pay
        self.assertEqual(a._rate.target, 4_800_000)
        self.assertLess(b._rate.target, 4_800_000)
        report(a, t + 5, 0)
        report(a, t + 6.1, .5)                               # as bad as this, nothing waits
        self.assertEqual(a._rate.target, 2_400_000)

    def test_fewer_pictures_but_always_the_last(self):
        s = self.session(0)
        s._key, s.pictures.step, taken, now = False, 2, [], 1000.0          # 20 a second
        for n in range(90):                                  # 45 a second for two seconds
            s._new = now, ("shot", n), False, 0
            for _ in range(4):
                if item := s._due(now):
                    taken.append(item[1][1])
                now += 1 / 180
        self.assertTrue(38 <= len(taken) <= 42, len(taken))
        while s._new:
            now += .01
            item = s._due(now)
        self.assertTrue(taken[-1] == 89 or item[1][1] == 89)


@unittest.skipIf(WHY, WHY)
class Encoders(unittest.TestCase):
    SOFT = test_video.Encoding.SOFT if not WHY else None

    def test_order(self):
        self.assertEqual([e[0] for e in video.ENCODERS], ["h264_nvenc", "h264_amf", "h264_qsv", "h264_mf", "libx264"])
        self.assertEqual(video.ENCODERS[3][4][0]["hw_encoding"], "1")

    def fake(self, e, breaks):
        """An encoder that is called h264_nvenc, is libx264, and stops working when told to."""
        start, run = e._start, e._run
        cards = []

        def begin(name, pixels, pictures, options, size):
            if name == "h264_nvenc" and min(size) < 145:
                raise ValueError("too small")
            c = start("libx264", pixels, pictures, options, size)
            if name == "h264_nvenc":
                cards.append(c)
            return c

        def go(codec, frame, key):
            if codec in cards and breaks():
                raise video.av.error.ExternalError(1, "the driver restarted")
            return run(codec, frame, key)
        e._start, e._run = begin, go
        e._encoders = [("h264_nvenc", "yuv420p", True, 1, self.SOFT[0][4]), *self.SOFT]

    def test_the_next_one_takes_over(self):
        broken = []
        e = video.Encoder(encoders=self.SOFT)
        self.fake(e, lambda: broken)
        shot = 320, 240, bytes(320 * 240 * 4)
        self.assertTrue(e.encode(*shot)[1])
        self.assertEqual(e.name, "h264_nvenc")
        broken.append(1)
        self.assertTrue(e.encode(*shot)[1], "the new encoder has to begin with a key picture")
        self.assertEqual(e.name, "libx264")
        self.assertIn("stopped", e.tried["h264_nvenc"])
        self.assertFalse(e.encode(*shot)[1])
        e._encoders = []
        e.close()
        with self.assertRaises(video.NoEncoder):
            e.encode(*shot)

    def test_a_small_window_does_not_rule_out_the_card(self):
        e = video.Encoder(encoders=self.SOFT)
        self.fake(e, lambda: False)
        e.encode(200, 100, bytes(200 * 100 * 4))
        self.assertEqual(e.name, "libx264")
        e.encode(640, 360, bytes(640 * 360 * 4))
        self.assertEqual(e.name, "h264_nvenc")
        e.close()


@unittest.skipIf(WHY, WHY)
class Live(test_video.Playing):
    """aiortc on both ends, over 127.0.0.1."""

    test_plays_switches_resizes_and_stops = test_one_socket_on_the_given_address = None
    test_cap_and_unknown_screens = test_nothing_from_before_the_screens_changed = None

    def test_measured_from_end_to_end(self):
        pc, track, _ = self.run_(self.view("abcdef1", 0))

        async def play():
            while True:
                await track.recv()
        playing = asyncio.run_coroutine_threadsafe(play(), self.loop)
        self.assertTrue(self.until(lambda: (m := self.video.measured()) and m[0]["rtt_ms"] is not None, 10), "no round trip")
        m = self.video.measured()[0]
        self.assertEqual((m["viewer"], m["slot"], m["encoder"], m["hardware"]), ("abcdef1", 0, "libx264", False))
        for k in ("capture_age_ms", "encode_ms", "queue_ms", "jitter_ms"):
            self.assertTrue(0 <= m[k] < 500, (k, m[k]))
        self.assertTrue(0 <= m["rtt_ms"] < 200, m["rtt_ms"])
        self.assertAlmostEqual(m["network_ms"], m["rtt_ms"] / 2, delta=.1)
        self.assertGreater(m["sent_fps"], 5)
        self.assertIsNone(self.video.heard("abcdef1", 1, dict(jitter_buffer_ms=1, fps=1)))
        s = self.video.sessions()[0]
        # Said again and again, as a viewer does: in the first second of a session it does not count yet
        self.assertTrue(self.until(lambda: self.video.heard("abcdef1", 0, dict(jitter_buffer_ms=1, fps=10, dropped=50)) and s.pictures.limit < 45))
        playing.cancel()
        self.run_(pc.close())

    def test_a_lossy_network_costs_bits_at_once(self):
        pc, track, _ = self.run_(self.view("abcdef1", 0))
        self.run_(asyncio.wait_for(track.recv(), 8))
        s = self.video.sessions()[0]
        link, count = s.pc.getTransceivers()[0].sender.transport, [0]
        send = link._send_rtp

        async def lossy(data):
            count[0] += 1
            if count[0] % 4 or 192 <= data[1] <= 208:        # every fourth packet is lost, reports are not
                await send(data)
        link._send_rtp = lossy
        self.assertTrue(self.until(lambda: s.path.loss > .1 and s._rate.target < 5_000_000, 8), (s.path.loss, s._rate.target))
        link._send_rtp = send
        self.run_(pc.close())


if __name__ == "__main__":
    unittest.main()
