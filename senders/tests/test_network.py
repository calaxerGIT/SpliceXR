"""The connection layer: limits, dead and slow connections, pairing, and coming back. Loopback only."""
import http.client
import io
import json
import os
import queue
import socket
import subprocess
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import Mock, patch

import phone
from faults import Proxy, Viewer
from server import Desk
from splicesend import events, sound
from splicesend.assist import Refused
from splicesend.consent import Consent
from splicesend.halo import Halo
from splicesend.health import Adapt, Health
from splicesend.mouse import Mouse
from splicesend.net import Link, Server
from splicesend.pairing import COOKIE, Pairing
from splicesend.relay import RelayError
from splicesend.store import Store
from splicesend.stream import Picture, Stream
from test_halo import Base, FakeApps, until   # noqa: F401

LOGIN = "me@example.com"


def conns(srv):
    return srv.MOST - srv._room._value


class Phone(Base):
    limit = {}

    def setUp(self):
        super().setUp()
        self.srv = srv = phone.phone_server(Desk(), LOGIN, 0, mouse=Mock(admin=False), origin="https://my.pc")
        for k, v in self.limit.items():
            setattr(srv, k, v)
        srv.mouse.act.return_value = True
        srv.mouse.where.return_value = ""
        srv.apps = FakeApps()
        self.say = Mock(return_value=True)
        srv.halo = Halo(srv, self.store, Mock(), Mock(), Consent(self.say, freeze=srv.mouse.freeze))
        self.port = srv.server_address[1]
        self.server = threading.Thread(target=srv.serve_forever, args=(.05,), daemon=True)
        self.server.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.auth = {"Tailscale-User-Login": LOGIN, "Origin": srv.origin, "X-Splice-Control": srv.token}

    def ask(self, method, path, body=None, port=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", port or self.port, timeout=5)
        try:
            c.request(method, path, None if body is None else json.dumps(body),
                      {**self.auth, **{k.replace("_", "-"): v for k, v in headers.items()}})
            r = c.getresponse()
            return r.status, r.read(), r.headers
        finally:
            c.close()

    def halo(self, route, body=None, **headers):
        status, data, h = self.ask("POST", "/halo/v1/" + route, body or {}, **headers)
        answer = json.loads(data)
        return answer.get("data") if answer["ok"] else answer["error"]["code"], h

    def raw(self, text=b""):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        self.addCleanup(s.close)
        s.sendall(text)
        return s


class Door(Phone):
    def test_only_our_own_name(self):
        for host, status in (("my.pc", 200), ("MY.PC:443", 200), ("my.pc.", 200), ("127.0.0.1:8767", 200), ("localhost", 200),
                             ("evil.example", 403), ("my.pc.evil.example", 403), ("127.0.0.1.evil.example:8767", 403), ("my.pc:x", 403)):
            self.assertEqual(self.ask("GET", "/check", Host=host)[0], status, host)
        self.assertNotIn(self.srv.token.encode(), self.ask("GET", "/", Host="evil.example")[1])
        s = self.raw(f"GET /check HTTP/1.1\r\nHost: my.pc\r\nHost: evil.example\r\nTailscale-User-Login: {LOGIN}\r\n\r\n".encode())
        self.assertIn(b" 403 ", s.recv(100))

    def test_tokens_are_not_passed_on_to_other_programs(self):
        with patch.dict(os.environ, {"SPLICE_TOKENS": "a" * 32 + " " + "b" * 32}):
            srv = phone.phone_server(Desk(), LOGIN, 0)
            srv.server_close()
            self.assertEqual((srv.mirror_token, srv.token), ("a" * 32, "b" * 32))
            self.assertNotIn("SPLICE_TOKENS", os.environ)

    def test_a_body_that_is_too_long_is_not_read(self):
        head = "".join(f"{k}: {v}\r\n" for k, v in self.auth.items())
        for path, size in (("/mouse", 513), ("/halo/v1/hello", 262_145), ("/mirror", 16_385), ("/mouse", -1), ("/mouse", "x")):
            s = self.raw(f"POST {path} HTTP/1.1\r\nHost: my.pc\r\nX-Splice-Mirror: {self.srv.mirror_token}\r\n{head}Content-Length: {size}\r\n\r\n".encode())
            self.srv.mirror = Mock()
            self.assertIn(b" 400 ", s.recv(100), (path, size))

    def test_a_cut_off_command_does_nothing(self):
        head = "".join(f"{k}: {v}\r\n" for k, v in self.auth.items())
        body = b'{"slot":0,"kind":"click","x":0.5,"y":0.5}'
        s = self.raw(f"POST /mouse HTTP/1.1\r\nHost: my.pc\r\n{head}Content-Length: {len(body) + 4}\r\n\r\n".encode() + body)
        s.shutdown(socket.SHUT_WR)
        self.assertEqual(s.recv(100), b"")
        self.srv.mouse.act.assert_not_called()

    def test_a_click_the_phone_gave_up_does_nothing(self):
        held, go = threading.Event(), threading.Event()
        self.srv.halo.assist.owner_moved = lambda: (held.set(), go.wait(5))
        s = self.raw()
        head = "".join(f"{k}: {v}\r\n" for k, v in self.auth.items())
        body = b'{"slot":0,"kind":"down","x":0.5,"y":0.5}'
        s.sendall(f"POST /mouse HTTP/1.1\r\nHost: my.pc\r\n{head}Content-Length: {len(body)}\r\n\r\n".encode() + body)
        self.assertTrue(held.wait(5))
        s.close()
        go.set()
        self.assertTrue(until(lambda: conns(self.srv) == 0))
        self.srv.mouse.act.assert_not_called()


class Limits(Phone):
    limit = dict(MOST=8, READ=.4)

    def setUp(self):
        with patch.object(Server, "MOST", 8):
            super().setUp()

    def test_slow_requests_are_ended_and_make_room(self):
        idle = [self.raw(b"GET /che") for _ in range(8)]
        self.assertTrue(until(lambda: conns(self.srv) == 8))
        self.assertIn(b"503", self.raw(b"").recv(100))
        end = time.monotonic() + .6
        while time.monotonic() < end:        # one letter at a time does not help
            for s in idle:
                try:
                    s.sendall(b"c")
                except OSError:
                    pass
            time.sleep(.05)
        self.assertTrue(until(lambda: conns(self.srv) == 0))
        self.assertEqual(self.ask("GET", "/check")[0], 200)

    def test_a_long_answer_is_not_cut_off(self):
        s = self.raw(b"")
        head = "".join(f"{k}: {v}\r\n" for k, v in self.auth.items())
        body = b'{"topics":["streams"]}'
        s.sendall(f"POST /halo/v1/events HTTP/1.1\r\nHost: my.pc\r\n{head}Content-Length: {len(body)}\r\n\r\n".encode() + body)
        time.sleep(.9)
        self.srv.halo.hub.publish("streams", "later")
        got = b""
        while b"later" not in got:
            got += s.recv(4096)
        s.close()

    def test_a_reader_that_stands_still(self):
        feed = self.srv.side = Mock()
        feed.latest.return_value = 5, bytes(12_000_000), 1.0
        feed.stale.return_value = False
        with patch.object(phone.Phone, "timeout", .5):
            s = socket.socket()
            self.addCleanup(s.close)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
            s.connect(("127.0.0.1", self.port))
            s.sendall(f"GET /frame/5 HTTP/1.1\r\nHost: my.pc\r\nTailscale-User-Login: {LOGIN}\r\n"
                      "X-Splice-Viewer: abcdef12\r\nX-Five-Quality: full\r\n\r\n".encode())
            self.assertTrue(until(lambda: conns(self.srv) == 1))
            self.assertTrue(until(lambda: conns(self.srv) == 0, 5))
        self.assertEqual(self.srv.sent, {})
        self.assertEqual(self.srv.given["abcdef12", 5], 4)       # still to be had by the next request

    def test_noise_from_lost_viewers(self):
        err = io.StringIO()
        with redirect_stderr(err):
            s = self.raw(b"GET / HTTP/1.1\r\n")
            s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\1\0\0\0\0\0\0\0")
            s.close()
            self.assertTrue(until(lambda: conns(self.srv) == 0))
        self.assertEqual(err.getvalue(), "")


class Port(unittest.TestCase):
    def test_waits_for_an_exclusive_port(self):
        """Linux has no SO_EXCLUSIVEADDRUSE. SO_KEEPALIVE stands in for it, so only the waiting is tested."""
        first = socket.create_server(("127.0.0.1", 0))
        threading.Timer(.4, first.close).start()
        srv = Server(first.getsockname(), None, exclusive=socket.SO_KEEPALIVE)
        self.assertFalse(srv.allow_reuse_address)
        srv.server_close()

    def test_a_busy_port_is_said(self):
        out = io.StringIO()
        with patch.multiple(phone, find_tailscale=lambda: "ts", account=lambda s: (LOGIN, "pc"), phone_server=Mock(side_effect=OSError),
                            subprocess=Mock(run=Mock(return_value=Mock(stdout="{}")))), redirect_stdout(out):
            self.assertIsNone(phone.phone_link(None))
        self.assertIn("8767", out.getvalue())


class LinkTest(unittest.TestCase):
    def test_comes_back_until_ended(self):
        made = []

        def start():
            if len(made) == 1:
                made.append(None)
                raise OSError
            made.append(subprocess.Popen(["sleep", "60" if len(made) > 2 else "0"]))
            return made[-1]
        link = Link(start, .01, .02, lambda text: None)
        self.assertTrue(until(lambda: len(made) == 4))
        time.sleep(.1)
        link.terminate()
        link.wait(5)
        link._thread.join(5)
        self.assertFalse(link._thread.is_alive())
        self.assertEqual(len(made), 4)


class Listeners(unittest.TestCase):
    def test_a_page_has_one_and_old_ones_make_room(self):
        hub = events.Hub()
        hub.publish("a", 1)
        first = hub.listen(["a"], .05, "viewer01")
        next(first)
        again = hub.listen(["a"], .05, "viewer01")
        with self.assertRaises(StopIteration):
            next(first)
        first.close()
        self.assertEqual(next(again)["data"], 1)
        rest = [hub.listen(["a"], .05) for _ in range(3)]
        with self.assertRaises(events.Busy):
            hub.listen(["a"])
        again.began -= events.SETTLED
        new = hub.listen(["a"], .05)
        self.assertRaises(StopIteration, next, again)
        self.assertEqual((next(new)["data"], len(hub._subs)), (1, 4))
        for x in (new, *rest):
            x.close()
        self.assertFalse(hub._subs)

    def test_sound(self):
        s = sound.Listener.__new__(sound.Listener)
        s._lock, s._out, s._thread = threading.Lock(), [], object()
        qs = [s.open() for _ in range(sound.MOST)]
        self.assertRaises(sound.SoundError, s.open)
        qs[0].put((1, b"old"))
        qs[0].began -= 60
        s.open()
        self.assertIsNone(qs[0].get_nowait())
        self.assertRaises(queue.Empty, qs[0].get_nowait)
        self.assertEqual(len(s._out), sound.MOST)


class Devices(Phone):
    def pair(self, name="Phone"):
        made, h = self.halo("pairing/ask", dict(name=name))
        cookie = h["Set-Cookie"]
        for part in ("Secure", "HttpOnly", "SameSite=Strict", "Path=/"):
            self.assertIn(part, cookie)
        self.assertTrue(until(lambda: self.srv.halo.consent.state["state"] != "waiting"))
        return made, cookie.partition(";")[0]

    def test_off_changes_nothing(self):
        self.srv.desk.publish(0, b"jpeg")
        self.assertEqual(self.halo("pairing")[0], dict(required=False, devices=[], this=None))
        self.assertEqual(self.ask("GET", "/frame/0")[0], 200)
        self.assertEqual(self.halo("pairing/require", dict(on=True))[0], "not_paired")

    def test_pair_require_revoke(self):
        self.srv.desk.publish(0, b"jpeg")
        self.srv.video = Mock()
        self.srv.video.sessions.return_value = [Mock(viewer="v")]
        made, cookie = self.pair()
        self.assertIn(made["code"], self.say.call_args[0][1])
        saved = self.path.read_text()
        self.assertNotIn(cookie.split(".")[1], saved)
        self.assertEqual(self.halo("pairing", Cookie="a=b; " + cookie)[0]["this"], made["id"])
        self.assertIsNone(self.halo("pairing/ask", dict(name="x"), Cookie=cookie)[0]["consent"])
        self.assertTrue(self.halo("pairing/require", dict(on=True), Cookie=cookie)[0]["required"])

        forged = [cookie[:-1] + ("a" if cookie[-1] != "a" else "b"), f"{COOKIE}={'0' * 12}.{'a' * 43}", cookie + "; " + cookie, "", "x=" + cookie]
        for bad in forged:
            self.assertEqual(self.ask("GET", "/frame/0", Cookie=bad)[0], 403, bad)
            self.assertEqual(self.ask("GET", "/speed", Cookie=bad)[0], 403)
            self.assertEqual(self.halo("hello", Cookie=bad)[0], "not_paired")
            self.assertEqual(self.ask("POST", "/mouse", dict(slot=0, kind="click", x=.5, y=.5), Cookie=bad)[0], 403)
        self.srv.mouse.act.assert_not_called()
        self.assertEqual(self.halo("pairing")[0], dict(required=True, devices=[], this=None))      # no names for strangers
        self.assertEqual(self.ask("GET", "/")[0], 200)
        self.assertEqual(self.ask("GET", "/frame/0", Cookie=cookie)[0], 200)
        self.assertEqual(self.halo("hello", Cookie=cookie)[0]["version"], 1)

        # A second one takes it from the first, whose open events end
        _, second = self.pair("Tablet")
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=8)
        self.addCleanup(c.close)
        c.request("POST", "/halo/v1/events", '{"topics":["pairing"]}', {**self.auth, "Cookie": cookie})
        r = c.getresponse()
        self.assertIn(b"hello", r.readline())
        self.assertIn(b"Tablet", r.readline())
        self.srv.halo.lease.choose("viewer01", 1)
        self.assertEqual(self.halo("pairing/revoke", dict(id=made["id"]), Cookie=second)[0], {})
        self.assertEqual(r.read(), b"")
        self.assertIsNone(self.srv.halo.lease.state()["viewer"])
        self.srv.video.stop.assert_called_with("v")
        self.assertEqual(self.ask("GET", "/frame/0", Cookie=cookie)[0], 403)
        self.assertEqual(self.halo("pairing/revoke", dict(id=made["id"]), Cookie=second)[0], "not_found")

        # It holds over a restart, also when only sharing. Loosening is asked at the PC
        self.assertTrue(Pairing(Store(self.path)).required())
        self.halo("pairing/require", dict(on=False), Cookie=second)
        self.assertTrue(until(lambda: not self.srv.halo.pairing.required()))
        self.assertEqual(self.ask("GET", "/frame/0")[0], 200)

    def test_a_no(self):
        self.say.return_value = False
        made, cookie = self.pair()
        self.assertEqual(self.store.get("devices"), [])
        self.assertIsNone(self.halo("pairing", Cookie=cookie)[0]["this"])
        self.assertEqual(self.halo("pairing/ask", dict(name="again"))[0], "slow_down")

    def test_only_so_many(self):
        p = Pairing(self.store, Mock())
        for i in range(16):
            self.store.pair(dict(id=f"{i:012}", name="x", hash="y"))
        with self.assertRaises(Refused) as e:
            p.answer("pairing/ask", dict(name="x"), http.client.HTTPMessage())
        self.assertEqual(e.exception.code, "limit")

    def test_it_needs_the_login_and_token_too(self):
        for k in self.auth:
            self.assertEqual(self.ask("POST", "/halo/v1/pairing/ask", dict(name="x"), **{k: "wrong"})[0], 403)
        self.say.assert_not_called()


class Quality(unittest.TestCase):
    def test_well_arriving_small_pictures_do_not_hide_a_slow_large_one(self):
        h, chosen = Health(dict, machine=Mock()), lambda slot: slot == 0
        slow, quick = dict(rtt_ms=50, load_ms=900), dict(rtt_ms=50, load_ms=15)
        for _ in range(4):
            big = h.report("viewer01", 0, slow, chosen)
            small = h.report("viewer01", 1, quick, chosen)
        self.assertEqual((big["level"], small["level"]), (2, 2))         # and the others do not get more than the chosen one
        for _ in range(4):
            small = h.report("viewer01", 1, slow, chosen)
        self.assertEqual(small["level"], 2)
        for _ in range(4):
            big = h.report("viewer01", 0, quick, chosen)
        self.assertEqual(big["level"], 2)
        for _ in range(8):
            big = h.report("viewer01", 0, quick, chosen)
        self.assertEqual(big["level"], 0)                                # a slow one that is not chosen holds nothing back

    def test_after_a_bad_spell_it_is_sharp_again_soon(self):
        a = Adapt()
        a.level, a.need = 4, 48              # the worst it can come to
        self.assertLess(next(i for i in range(200) if a.heard(i, 3, 40) == 0), 70)     # it was 4 times 48

    def test_pictures_that_never_get_through_become_smaller(self):
        relay = Mock()
        s = Stream(0, "m", None, relay, fps=100)

        def slow(slot, jpeg):
            time.sleep(.03)
            raise RelayError("timed out")
        relay.publish = slow
        s._halt.wait = lambda t=None: False
        t = threading.Thread(target=s._publish, daemon=True)
        t.start()
        for _ in range(8):
            s.box.put((time.monotonic(), Picture(b"x", 0), s._valid))
            time.sleep(.05)
        self.assertGreater(s.control.level, 0)
        s._halt.set()
        t.join(2)


class Faults(Phone):
    """Through a proxy that fails. tests/bench_network.py measures the same for longer."""

    def setUp(self):
        super().setUp()
        self.proxy = Proxy(self.port)
        self.addCleanup(self.proxy.close)
        self.go = threading.Event()
        self.addCleanup(self.go.set)

        def film():
            n = 0
            while not self.go.wait(.03):
                n += 1
                self.srv.desk.publish(0, b"%06d" % n + bytes(20_000))
        threading.Thread(target=film, daemon=True).start()
        self.assertTrue(until(lambda: self.srv.desk.snapshot(0)["live"]))

    def test_pictures_come_back(self):
        v = Viewer(self.proxy.port, 0, LOGIN, again=.1, patience=1)
        self.addCleanup(v.stop)
        self.assertIsNotNone(v.new_after(time.monotonic(), 3))
        self.proxy.cut()
        self.assertLess(v.new_after(time.monotonic(), 5), 2)
        self.proxy.hole = True
        time.sleep(1.5)
        self.proxy.hole = False
        self.assertLess(v.new_after(time.monotonic(), 5), 2)
        v.stop()
        self.proxy.cut()
        self.assertTrue(until(lambda: conns(self.srv) == 0))

    def test_a_held_button_is_let_go_and_the_lease_ends(self):
        pointer = Mock(admin=False)
        pointer.refused.return_value = False
        self.srv.mouse = Mouse({0: "m"}, lambda: [Mock(id="m", left=0, top=0, width=100, height=100)], pointer)
        self.halo("input/select", dict(viewer="viewer01", slot=0))
        told = self.srv.halo.hub.listen(["input"], .1)
        self.addCleanup(told.close)
        self.assertEqual(next(told)["data"]["viewer"], "viewer01")
        self.assertEqual(self.ask("POST", "/mouse", dict(slot=0, kind="down", x=.5, y=.5), self.proxy.port, X_Splice_Viewer="viewer01")[0], 200)
        pointer.button.assert_called_once_with(True)
        self.proxy.hole = True
        self.assertTrue(until(lambda: pointer.button.call_args[0] == (False,)))
        self.srv.halo.lease._now["until"] = 0        # ten seconds later, without a word
        end = time.monotonic() + 3
        gone = False
        while not gone and time.monotonic() < end:
            item = next(told)
            gone = bool(item) and item["data"]["viewer"] is None
        self.assertTrue(gone)
        self.proxy.hole = False
        self.assertEqual(self.ask("POST", "/mouse", dict(slot=0, kind="up", x=.5, y=.5), self.proxy.port, X_Splice_Viewer="viewer01")[0], 409)
        self.assertEqual(pointer.button.call_count, 2)

    def test_lost_event_pages_never_lock_the_next_one_out(self):
        for _ in range(8):           # each time the phone is gone without a word, and comes back
            p = Proxy(self.port)
            self.addCleanup(p.close)
            c = http.client.HTTPConnection("127.0.0.1", p.port, timeout=5)
            self.addCleanup(c.close)
            c.request("POST", "/halo/v1/events", '{"topics":["streams"],"viewer":"viewer01"}', self.auth)
            r = c.getresponse()
            self.assertEqual(r.status, 200)
            self.assertIn(b"hello", r.readline())
            p.hole = True
            self.assertEqual(len(self.srv.halo.hub._subs), 1)
        self.srv.halo.hub._subs[0].close()
        self.assertTrue(until(lambda: conns(self.srv) == 0))
        self.assertTrue(until(lambda: not self.srv.halo.hub._running))


del Base, Phone
if __name__ == "__main__":
    unittest.main()
