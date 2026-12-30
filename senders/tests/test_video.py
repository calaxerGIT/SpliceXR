"""Video without a phone, a graphics card or Tailscale. What needs the optional packages is skipped without them."""
import http.client
import json
import os
import sys
import threading
import time
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent / "sim"), str(HERE / "tests")]

import phone  # noqa: E402
from server import Demand, Desk  # noqa: E402
from splicesend import rtc  # noqa: E402
from splicesend.stream import Stream  # noqa: E402

WHY = rtc.missing()
if not WHY:
    import asyncio

    import aiortc
    from splicesend import video

HOME = "127.0.0.1"
PRINT = "a=fingerprint:sha-256 " + ":".join(["AB"] * 32)
OFFER = "\r\n".join(["v=0", "o=- 1 2 IN IP4 127.0.0.1", "s=-", "t=0 0", "m=video 9 UDP/TLS/RTP/SAVPF 96", "c=IN IP4 0.0.0.0", "a=ice-ufrag:abcd",
                     "a=ice-pwd:abcdefghijklmnopqrstuv", PRINT, "a=setup:actpass", "a=mid:0", "a=recvonly", "a=rtcp-mux",
                     "a=rtpmap:96 H264/90000", "a=fmtp:96 packetization-mode=1;profile-level-id=42e01f", ""])


class Screen:
    """A pretend monitor whose size can change."""

    def __init__(self, width=320, height=200):
        self.size, self.n = (width, height), 0

    def monitors(self):
        from helpers import mon
        return [mon(0, 0, *self.size)]

    def grab(self, m):
        self.n += 1
        w, h = self.size
        return w, h, bytes((self.n * 7 % 256, 90, 160, 0)) * (w * h)

    def close(self):
        pass


class Nowhere:
    def publish(self, slot, jpeg):
        pass


class Offers(unittest.TestCase):
    """What the PC accepts from the network. None of this needs the optional packages."""

    def test_tailscale_addresses_only(self):
        for a in ("100.64.0.1", "100.127.255.254", "fd7a:115c:a1e0::1"):
            self.assertTrue(rtc.tailnet(a), a)
        for a in ("0.0.0.0", "::", "127.0.0.1", "192.168.1.5", "10.0.0.1", "100.63.255.255", "100.128.0.1", "8.8.8.8", "fd00::1", "x.local", "", "100.64.0.1 "):
            self.assertFalse(rtc.tailnet(a), a)
        self.assertEqual(rtc.own_address({"Self": {"TailscaleIPs": ["fd7a:115c:a1e0::9", "100.100.1.2"]}}), "100.100.1.2")
        self.assertEqual(rtc.own_address({"Self": {"TailscaleIPs": ["fd7a:115c:a1e0::9"]}}), "fd7a:115c:a1e0::9")
        for status in ({}, {"Self": None}, {"Self": {"TailscaleIPs": None}}, {"Self": {"TailscaleIPs": ["192.168.1.2", 5]}}):
            self.assertIsNone(rtc.own_address(status))

    def test_other_addresses_are_left_out(self):
        def candidate(address, kind="host", protocol="udp"):
            return f"a=candidate:1 1 {protocol} 2122 {address} 5000 typ {kind}\r\n"
        bad = "".join(map(candidate, ["192.168.1.4", "8.8.8.8", "0a1b.local", "::1"])) + candidate("100.70.0.2", "srflx") + candidate("100.70.0.2", protocol="tcp")
        kept = rtc.clean_offer(OFFER + bad + candidate("100.70.0.2") * 9 + "a=end-of-candidates\r\n")
        self.assertEqual([x for x in kept.split("\r\n") if "candidate" in x], [candidate("100.70.0.2").strip()] * 4)

    def test_strict_offers(self):
        self.assertEqual(rtc.clean_offer(OFFER), OFFER)
        for bad in (None, 5, "", "x", OFFER + "\0", OFFER + "a=x:\u00e9\r\n", OFFER + "a=x:" + "y" * rtc.LONGEST_OFFER,
                    OFFER + "m=application 9 UDP/DTLS/SCTP webrtc-datachannel\r\n", OFFER + "m=video 9 UDP/TLS/RTP/SAVPF 96\r\n",
                    OFFER.replace("recvonly", "sendrecv"), OFFER.replace("H264", "VP8"), OFFER.replace(PRINT, ""),
                    OFFER.replace("a=ice-pwd", "a=x"), OFFER.replace("SAVPF", "AVP"), OFFER.replace("v=0", "v=1")):
            with self.assertRaises(ValueError, msg=repr(bad)[:80]):
                rtc.clean_offer(bad)

    def test_off_without_packages_or_address(self):
        srv = phone.phone_server(Desk(), "me@example.com", 0)
        self.addCleanup(srv.server_close)
        self.assertIsNone(srv.video)                                       # off unless asked for
        had = rtc.aiortc
        self.addCleanup(setattr, rtc, "aiortc", had)
        rtc.aiortc = None
        self.assertIsNone(phone.video_for(srv, {"Self": {"TailscaleIPs": ["100.64.0.9"]}}, []))
        rtc.aiortc = had
        self.assertIsNone(phone.video_for(srv, {"Self": {"TailscaleIPs": ["192.168.1.9"]}}, []))

    def test_only_enough_jpegs_while_video_plays(self):
        demand = Demand()
        s = Stream(0, "mon-0", Screen, Nowhere())
        tap = rtc.Tap(s, lambda: demand.get(0, (-1e9,))[0])
        seen = []
        viewer = type("Viewer", (), dict(playing=False, offer=lambda self, item: seen.append(item)))()
        tap.viewers.add(viewer)

        def passed():
            for n in range(5):
                s.shots.put((n, "shot", False, 0))
            return s.shots.take(0) is not None
        self.assertTrue(passed())
        viewer.playing = True
        self.assertFalse(passed())             # one was made just now
        tap._made -= 1
        self.assertTrue(passed())              # often enough to stay alive
        demand.record(0, True)                 # the live view, or another phone, wants JPEGs of the same screen
        self.assertTrue(passed())
        self.assertEqual(len(seen), 20)
        tap.off()
        s.shots.put("plain")
        self.assertEqual((len(seen), s.shots.take(0)), (20, "plain"))


class Fake:
    """Stands in for rtc.Video behind the web server."""

    Refused = rtc.Refused

    def __init__(self):
        self.calls = []

    def start(self, viewer, slot, sdp):
        if slot == 9:
            raise rtc.Refused(409, "full")
        self.calls.append((viewer, slot, rtc.clean_offer(sdp)))
        return "answer"

    def stop(self, viewer):
        self.calls.append((viewer, "stop"))


class Route(unittest.TestCase):
    def setUp(self):
        self.srv = phone.phone_server(Desk(), "me@example.com", 0, mouse=object(), origin="https://my.pc")
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.good = dict(viewer="abcdef123", slot=0, sdp=OFFER)

    def ask(self, body, path="/video", drop=(), **extra):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=5)
        h = {"Tailscale-User-Login": "me@example.com", "Origin": "https://my.pc", "X-Splice-Control": self.srv.token, **extra}
        c.request("POST", path, body if isinstance(body, str) else json.dumps(body), {k: v for k, v in h.items() if k not in drop})
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, data

    def test_the_same_checks_as_the_mouse(self):
        self.assertEqual(self.ask(self.good)[0], 403)                      # not offered on this PC
        fake = self.srv.video = Fake()
        for bad in ({"Tailscale-User-Login": "other@example.com"}, {"Origin": "https://bad.example"}, {"X-Splice-Control": "x"},
                    {"Tailscale-Funnel-Request": "?1"}):
            self.assertEqual(self.ask(self.good, **bad)[0], 403, bad)
        for name in ("Tailscale-User-Login", "Origin", "X-Splice-Control"):
            self.assertEqual(self.ask(self.good, drop=(name,))[0], 403, name)
        self.srv.mouse, mouse = None, self.srv.mouse                       # view only
        self.assertEqual(self.ask(self.good)[0], 403)
        self.srv.mouse = mouse
        self.assertEqual(fake.calls, [])
        self.assertEqual(self.ask(self.good), (200, b'{"sdp": "answer"}'))
        self.assertEqual(self.ask(dict(viewer="abcdef123", stop=True))[0], 200)
        self.assertEqual([c[1] for c in fake.calls], [0, "stop"])

    def test_strict_bodies(self):
        fake = self.srv.video = Fake()
        for bad in ("", "[]", "null", {}, dict(self.good, more=1), dict(self.good, slot="0"), dict(self.good, slot=True), dict(self.good, viewer="A"),
                    dict(self.good, viewer=5), dict(self.good, sdp=None), dict(self.good, sdp="v=0"), dict(viewer="abcdef123", stop=1),
                    dict(viewer="abcdef123"), dict(self.good, sdp=OFFER + "a=x:" + "y" * 21000)):
            self.assertEqual(self.ask(bad)[0], 400, str(bad)[:60])
        self.assertEqual(fake.calls, [])
        self.assertEqual(self.ask(dict(self.good, slot=9)), (409, b'{"why": "full"}'))
        self.assertEqual(self.ask(" " * 600, "/mouse")[0], 400)            # the others keep their small limit

    def test_page_is_told(self):
        def page():
            c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=5)
            c.request("GET", "/", headers={"Tailscale-User-Login": "me@example.com"})
            text = c.getresponse().read()
            c.close()
            return text
        self.assertIn(b"window.spliceVideo=false;", page())
        self.srv.video = Fake()
        self.assertIn(b"window.spliceVideo=true;", page())


@unittest.skipIf(WHY, WHY)
class Encoding(unittest.TestCase):
    SOFT = [e for e in video.ENCODERS if e[0] == "libx264"] if not WHY else []

    def shot(self, w, h, n=0):
        return w, h, os.urandom(4096) * (w * h * 4 // 4096 + 1)

    def picture(self, w, h):
        a, b, data = self.shot(w, h)
        return a, b, bytearray(data[:w * h * 4])

    def test_key_pictures_and_kind(self):
        e = video.Encoder(encoders=self.SOFT)
        keys = [e.encode(*self.picture(320, 240), key=k)[1] for k in (False, False, True, False)]
        self.assertEqual(keys, [True, False, True, False])
        data, _ = e.encode(*self.picture(320, 240), key=True)
        self.assertEqual([k for k in video.units(data) if k in (7, 8, 5)][:3], [7, 8, 5])
        self.assertTrue(video.baseline(data))
        e.close()

    def test_resize_odd_sizes_and_limit(self):
        e = video.Encoder(encoders=self.SOFT)
        decoder = video.av.CodecContext.create("h264", "r")
        for given, sent in (((320, 240), (320, 240)), ((333, 201), (332, 200)), ((2560, 1440), (1920, 1080)), ((401, 2001), (384, 1920))):
            data, key = e.encode(*self.picture(*given))
            self.assertTrue(key, "a new size needs a key picture")
            packet = video.av.Packet(data)
            shown = decoder.decode(packet) + decoder.decode(None)
            decoder = video.av.CodecContext.create("h264", "r")
            self.assertEqual((shown[0].width, shown[0].height), sent)
        with self.assertRaises(ValueError):
            e.encode(320, 240, b"short")
        with self.assertRaises(video.NoEncoder):
            e.encode(*self.picture(8, 8))

    def test_colours_and_no_shear(self):
        e, (w, h) = video.Encoder(encoders=self.SOFT), (335, 200)
        row = bytes((0, 0, 255, 0)) * 100 + bytes((255, 0, 0, 0)) * (w - 100)
        data, _ = e.encode(w, h, bytearray(row * h))
        decoder = video.av.CodecContext.create("h264", "r")
        im = (decoder.decode(video.av.Packet(data)) + decoder.decode(None))[0].to_image()
        for y in (5, 195):
            self.assertGreater(im.getpixel((50, y))[0], 200)
            self.assertGreater(im.getpixel((250, y))[2], 200)
            self.assertLess(im.getpixel((250, y))[0], 60)

    def test_bitrate_changes_without_a_key_picture(self):
        e = video.Encoder(8_000_000, 30, self.SOFT)
        e.encode(*self.picture(640, 360))
        big = sum(len(e.encode(*self.picture(640, 360))[0]) for _ in range(15))
        self.assertTrue(e.rate(1_000_000))
        made = [e.encode(*self.picture(640, 360)) for _ in range(15)]
        self.assertFalse(any(key for _, key in made))
        self.assertLess(sum(len(d) for d, _ in made), big / 3)

    def test_falls_through_encoders_that_do_not_work(self):
        broken = [("h264_nvenc", "nv12", True, 1, [{}]), ("no_such_encoder", "nv12", True, 1, [{}]),
                  ("libx264", "yuv420p", True, 1, [dict(preset="ultrafast", profile="high", bf="2")])]
        e = video.Encoder(encoders=broken + self.SOFT)
        self.assertTrue(e.encode(*self.picture(320, 240))[1])
        self.assertEqual(e.name, "libx264")
        self.assertEqual(e._pictures, 1.5)       # the good one, not the one that is late and of another kind
        with self.assertRaises(video.NoEncoder):
            video.Encoder(encoders=broken).encode(*self.picture(320, 240))

    def test_bitrate_follows_the_viewer(self):
        r = video.Rate(0)
        for n in range(20):
            r.sent(n / 20, 6_000_000 // 160)
        self.assertEqual(r.heard(1, remb=9_000_000), 6_000_000)
        self.assertAlmostEqual(r.heard(1, remb=3_000_000), 2_850_000)
        quiet = video.Rate(0)
        self.assertEqual(quiet.heard(5, remb=300_000), 6_000_000)           # a still screen says nothing about the link
        self.assertAlmostEqual(quiet.heard(6, loss=.3), 4_800_000)
        for t in range(7, 60):
            for n in range(20):
                quiet.sent(t + n / 20, int(quiet.target / 160))
            quiet.heard(t + 1)
        self.assertEqual(quiet.target, video.Rate.MOST)
        self.assertFalse(video.worth(6_000_000, 6_200_000))
        self.assertTrue(video.worth(6_000_000, 5_600_000))
        self.assertFalse(video.worth(6_000_000, 5_000_000, live=False))


@unittest.skipIf(WHY, WHY)
class Playing(unittest.TestCase):
    """A real viewer (aiortc's own) over 127.0.0.1, which is let in by hand."""

    def setUp(self):
        self.asked, self.screens = Demand(), [Screen(), Screen()]
        watched = type("Watched", (), dict(asked=self.asked, slot=None))()
        self.streams = [Stream(i, "mon-0", lambda s=s: s, Nowhere(), fps=30, priority=watched) for i, s in enumerate(self.screens)]
        for s in self.streams:
            s.start()
            self.addCleanup(s.stop)
        before = video.ENCODERS[:]
        video.ENCODERS[:] = Encoding.SOFT
        self.addCleanup(video.ENCODERS.__setitem__, slice(None), before)
        real = video.Encoder.__init__
        self.enterContext(unittest.mock.patch.object(video.Encoder, "__init__", lambda e, *a: real(e, *a, encoders=Encoding.SOFT)))
        self.video = rtc.Video(HOME, self.asked, [lambda: self.streams], welcome=lambda a: a == HOME)
        self.addCleanup(self.video.close)
        self.loop = asyncio.new_event_loop()
        runner = threading.Thread(target=self.loop.run_forever, daemon=True)
        runner.start()
        self.addCleanup(self.loop.close)
        self.addCleanup(runner.join, 3)
        self.addCleanup(lambda: self.loop.call_soon_threadsafe(self.loop.stop))

    def run_(self, work):
        return asyncio.run_coroutine_threadsafe(work, self.loop).result(12)

    async def view(self, viewer, slot):
        pc = aiortc.RTCPeerConnection(aiortc.RTCConfiguration(iceServers=[]))
        pc.addTransceiver("video", direction="recvonly")
        got = asyncio.get_running_loop().create_future()
        pc.on("track", got.set_result)
        await pc.setLocalDescription(await pc.createOffer())
        try:
            answer = await asyncio.to_thread(self.video.start, viewer, slot, pc.localDescription.sdp)
        except Exception:
            await pc.close()
            raise
        await pc.setRemoteDescription(aiortc.RTCSessionDescription(answer, "answer"))
        return pc, await got, answer

    def until(self, what, seconds=6):
        end = time.monotonic() + seconds
        while time.monotonic() < end and not what():
            time.sleep(.02)
        return what()

    def test_plays_switches_resizes_and_stops(self):
        pc, track, answer = self.run_(self.view("abcdef1", 0))
        self.assertIn("H264", answer)
        self.assertNotIn("VP8", answer)
        first = self.video.sessions()[0]
        frame = self.run_(asyncio.wait_for(track.recv(), 8))
        self.assertEqual((frame.width, frame.height), (320, 200))
        self.assertTrue(self.asked.selected(0))                            # the PC keeps this screen at full speed

        async def size(track, want):
            for _ in range(200):
                f = await asyncio.wait_for(track.recv(), 5)
                if (f.width, f.height) == want:
                    return True
        self.screens[0].size = (400, 300)
        self.assertTrue(self.run_(size(track, (400, 300))))

        made = []
        push = rtc.Session._push
        self.enterContext(unittest.mock.patch.object(rtc.Session, "_push", lambda s, m: (made.append((s.slot, m[1])), push(s, m))))
        first._keyed = -1e9
        first.key()                                                        # what a lost packet leads to
        self.assertTrue(self.until(lambda: (0, True) in made))
        first.key()
        self.assertFalse(first._key, "key pictures are asked for more than once a second")

        pc2, track2, _ = self.run_(self.view("abcdef1", 1))                # the same viewer opens another screen
        self.run_(asyncio.wait_for(track2.recv(), 8))
        self.assertEqual([s.slot for s in self.video.sessions()], [1])
        self.assertTrue(next(key for slot, key in made if slot == 1), "the new screen does not start with a key picture")
        self.assertNotIn("put", vars(self.streams[0].shots))               # and the old one is as it was

        self.video.stop("abcdef1")
        self.assertEqual(self.video.sessions(), [])
        self.assertNotIn("put", vars(self.streams[1].shots))
        self.assertTrue(self.until(lambda: pc2.connectionState in ("closed", "failed")))
        self.run_(pc.close())
        self.run_(pc2.close())

    def test_one_socket_on_the_given_address(self):
        from aioice import ice
        self.assertEqual(ice.get_host_addresses(use_ipv4=True, use_ipv6=True), [HOME])
        pc, track, answer = self.run_(self.view("abcdef1", 0))
        s = self.video.sessions()[0]
        c = s.pc.getTransceivers()[0].sender.transport.transport.iceGatherer._connection
        self.assertEqual([p.transport.get_extra_info("sockname")[0] for p in c._protocols], [HOME])
        self.assertIsNone(c.stun_server or c.turn_server)
        lines = [x.split()[4] for x in answer.splitlines() if x.startswith("a=candidate")]
        self.assertEqual(lines, [HOME])
        self.run_(asyncio.wait_for(track.recv(), 8))
        self.run_(pc.close())
        self.assertTrue(self.until(lambda: not self.video.sessions()), "it stays open after the viewer has left")

        ice.get_host_addresses = lambda use_ipv4, use_ipv6: ["0.0.0.0"]    # should the library ever choose for itself
        with self.assertRaises(RuntimeError):
            self.run_(self.view("abcdef2", 0))
        self.assertEqual(self.video.sessions(), [])
        with self.assertRaises(RuntimeError):
            rtc.Video("192.168.1.7", self.asked, [])

    def test_cap_and_unknown_screens(self):
        with self.assertRaises(rtc.Refused) as e:
            self.run_(self.view("abcdef1", 3))
        self.assertEqual(e.exception.status, 404)
        pcs = [self.run_(self.view(f"abcdef{n}", 0))[0] for n in range(rtc.MOST)]
        with self.assertRaises(rtc.Refused) as e:
            self.run_(self.view("abcdef9", 1))
        self.assertEqual(e.exception.status, 409)
        self.assertEqual(len(self.video.sessions()), rtc.MOST)
        self.streams.pop(0)                                                # the window was closed on the PC
        self.assertTrue(self.until(lambda: not self.video.sessions()))
        for pc in pcs:
            self.run_(pc.close())

    def test_nothing_from_before_the_screens_changed(self):
        pc, track, _ = self.run_(self.view("abcdef1", 0))
        self.run_(asyncio.wait_for(track.recv(), 8))
        s = self.video.sessions()[0]
        self.streams[0].stop()
        time.sleep(.3)
        n = s.frames
        s.offer((0, self.screens[0].grab(None), False, self.streams[0]._valid - 1))
        time.sleep(.5)
        self.assertEqual(s.frames, n)
        self.run_(pc.close())


if __name__ == "__main__":
    unittest.main()
