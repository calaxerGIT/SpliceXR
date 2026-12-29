"""TV mode: pairing, the three doors, the hands and the iPhone's screen. Nothing here is a real TV, phone or Windows PC."""
import json
import re
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import phone
from splicesend import tv, tvroom, tvsize
from splicesend.tv import Pairing, category, find_address, home_address, same_home
from splicesend.tvroom import Hides, upright
from tv_helpers import OTHER, PC, SCREENS, TELLY, Camera, House, jpeg, receiver, screen


class Clock:
    def __init__(self, now=1000.):
        self.now = now

    def __call__(self):
        return self.now


class PairingTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.file = Path(d.name) / "tvs.json"
        self.p = Pairing(self.file, self.clock)

    def let_in(self, address=TELLY):
        secret, code = self.p.start(address)
        self.assertEqual(self.p.approve(code), "yes")
        return self.p.collect(secret, address)

    def wrong(self):
        """A code that no TV shows."""
        return next(c for c in ("000000", "111111", "222222", "333333") if c not in [a["code"] for a in self.p._asking.values()])

    def test_a_code_works_once_and_only_after_the_owner(self):
        secret, code = self.p.start(TELLY)
        self.assertRegex(code, "^[0-9]{6}$")
        self.assertEqual(self.p.collect(secret, TELLY), "waiting")
        self.assertIsNone(self.p.collect(secret, OTHER))
        self.assertEqual(self.p.approve(code), "yes")
        self.assertIsNone(self.p.collect(secret, OTHER))
        key = self.p.collect(secret, TELLY)
        self.assertIsNone(self.p.collect(secret, TELLY))
        self.assertEqual(self.p.approve(code), "wrong")
        self.assertTrue(self.p.check(key, TELLY))
        self.assertIsNone(self.p.check(key, OTHER))         # the same cookie from another address
        self.assertNotIn(key, self.file.read_text())

    def test_it_expires(self):
        secret, code = self.p.start(TELLY)
        self.clock.now += Pairing.LIFE
        self.assertEqual(self.p.approve(code), "wrong")
        self.assertIsNone(self.p.collect(secret, TELLY))
        secret, code = self.p.start(TELLY)
        self.p.approve(code)
        self.clock.now += Pairing.LIFE                      # approved, but not collected in time
        self.assertIsNone(self.p.collect(secret, TELLY))
        key = self.let_in()
        self.clock.now += Pairing.DAYS * 86400
        self.assertIsNone(self.p.check(key, TELLY))

    def test_guesses_are_limited(self):
        secret, code = self.p.start(TELLY)
        self.assertEqual([self.p.approve(self.wrong()) for _ in range(5)], ["wrong"] * 4 + ["paused"])
        self.assertEqual(self.p.approve(code), "paused")
        self.clock.now += Pairing.PAUSE
        self.assertEqual(self.p.approve(code), "wrong")     # what was on show is spent
        self.assertIsNone(self.p.collect(secret, TELLY))
        for odd in (None, 5, [], "", "\ud800", "12345\u0661", "1" * 5000):
            self.p._wrong = 0
            self.assertEqual(self.p.approve(odd), "wrong")

    def test_flooding(self):
        secret, code = self.p.start(TELLY)
        for _ in range(12):
            self.assertTrue(self.p.start(OTHER))            # one device holds one place only
        self.assertIsNone(self.p.start(OTHER))
        self.assertEqual(len(self.p._asking), 1)            # its last code went when it asked again
        self.assertTrue(self.p.start("192.168.7.67") and self.p.start("192.168.7.68"))
        self.assertIsNone(self.p.start("192.168.7.69"))
        self.assertEqual(self.p.approve(code), "yes")       # the TV that was first is not pushed out
        self.assertTrue(self.p.collect(secret, TELLY))
        for i in range(200):
            self.p.start(f"192.168.7.{i}")
        self.assertLessEqual(len(self.p._starts), 40)

    def test_only_four_tvs(self):
        for i in range(4):
            self.assertTrue(self.let_in(f"192.168.7.{i + 10}"))
        self.assertEqual(self.p.approve(self.p.start(TELLY)[1]), "full")

    def test_restart_and_removal(self):
        key = self.let_in()
        self.p = Pairing(self.file, self.clock)
        name = self.p.check(key, TELLY)
        self.assertTrue(name)
        self.assertEqual(self.p.remove(name), "removed")
        self.assertIsNone(self.p.check(key, TELLY))
        self.assertIsNone(Pairing(self.file, self.clock).check(key, TELLY))
        self.assertEqual([self.p.remove(n) for n in (name, None, [])], ["gone"] * 3)

    def test_a_removed_tv_stays_out_when_the_file_cannot_be_written(self):
        key = self.let_in()
        with patch.object(Path, "replace", side_effect=PermissionError):
            self.assertEqual(self.p.remove(self.p.check(key, TELLY)), "removed")
        self.assertIsNone(Pairing(self.file, self.clock).check(key, TELLY))
        key = self.let_in()
        with patch.object(Path, "replace", side_effect=PermissionError), patch.object(Path, "unlink", side_effect=PermissionError):
            self.assertEqual(self.p.remove(self.p.check(key, TELLY)), "unsaved")
        self.assertIsNone(self.p.check(key, TELLY))

    def test_a_broken_file_lets_nobody_in(self):
        key = self.let_in()
        good = json.loads(self.file.read_text())[0]
        self.assertTrue(Pairing(self.file, self.clock).check(key, TELLY))
        for text in ("", "no", "{}", "[1]", "null", "7", "[" * 100000, "\udcff", json.dumps([good, {}]), json.dumps([{**good, "id": 5}]),
                     json.dumps([{**good, "address": "8.8.8.8"}]), json.dumps([{**good, "address": 3232237362}]),
                     json.dumps([{**good, "until": "never"}]), json.dumps([{**good, "until": 9e99}]), json.dumps([{**good, "until": float("nan")}])):
            self.file.write_bytes(text.encode("utf-8", "surrogateescape"))
            p = Pairing(self.file, self.clock)
            self.assertIsNone(p.check(key, TELLY), text[:60])
            self.assertEqual(p.listing()["tvs"], [])


class AddressTest(unittest.TestCase):
    def test_which_addresses_are_home(self):
        for good in ("192.168.1.9", "10.1.2.3", "172.16.0.1", "172.31.255.1"):
            self.assertTrue(home_address(good), good)
        for bad in ("100.64.0.1", "100.100.5.5", "8.8.8.8", "127.0.0.1", "0.0.0.0", "169.254.1.1", "172.32.0.1", "::1", "fe80::1", "", None, "x"):
            self.assertFalse(home_address(bad), bad)
        self.assertTrue(same_home("192.168.7.9", PC))
        for bad in ("192.168.8.9", "10.0.0.9", "100.100.5.5", "8.8.8.8", "127.0.0.1"):
            self.assertFalse(same_home(bad, PC), bad)

    def test_never_opens_elsewhere(self):
        door = tv.TV(Mock(), phone.ROOM)
        for bad in ("0.0.0.0", "", "127.0.0.1", "100.100.5.5", "8.8.8.8", "::"):
            with self.assertRaises(ValueError):
                door.open_network(bad, 0)
        with patch.object(tv, "Doors") as doors:
            doors.return_value.server_address = (PC, 8769)
            door.open_network(PC)
        self.assertEqual(doors.call_args.args[0], (PC, 8769))

    def test_a_public_network_does_not_count(self):
        with patch.object(tv.socket, "socket") as s:
            s.return_value.__enter__.return_value.getsockname.return_value = (PC, 5)
            self.assertEqual(find_address(lambda a: "Private"), PC)
            self.assertEqual(find_address(lambda a: None), PC)
            self.assertIsNone(find_address(lambda a: "Public"))
            s.return_value.__enter__.return_value.getsockname.return_value = ("100.100.5.5", 5)
            self.assertIsNone(find_address(lambda a: "Private"))
        run = Mock(return_value=SimpleNamespace(stdout=b"Public\r\n"))
        self.assertEqual(category(PC, run, "win32"), "Public")
        self.assertIn(PC, run.call_args.args[0][-1])
        self.assertIsNone(category(PC, run, "linux"))
        self.assertIsNone(category(PC, Mock(side_effect=OSError), "win32"))

    def test_off_unless_asked_for(self):
        """phone.py opens neither door without --tv, and the home network only with --tv-network."""
        srv = phone.phone_server(Mock(), "me@example.com", 0)
        srv.server_close()
        self.assertIsNone(srv.tv)
        for network in (False, True):
            with patch("phone.TV") as made, patch("phone.find_address", return_value=PC) as find, patch("builtins.print"):
                phone.tv_mode(Mock(), network)
            made.return_value.open_local.assert_called_once_with()
            self.assertEqual(made.return_value.open_network.call_args_list, [unittest.mock.call(PC)] if network else [])
            self.assertEqual(find.called, network)


class Together(unittest.TestCase):
    settings = {}

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name)
        self.h = House(store=self.folder / "tvs.json", **self.settings)
        self.addCleanup(lambda: self.h.close())

    def said(self, path, body):
        return json.loads(self.h.ask("local", path, body)[2])


class NetworkDoor(Together):
    LOOKS = ("/tv/state?v=0", "/tv/frame/0?n=0")

    def test_nothing_but_the_pairing_page_before_pairing(self):
        status, _, page = self.h.ask("net", "/")
        self.assertEqual(status, 200)
        self.assertEqual(page, (phone.ROOM / "tv-pair.html").read_bytes())
        for path in (*self.LOOKS, "/tv", "/tv.html", "/index.html", "/approve", "/list", "/camera", "/frame/0", "/../phone.py", "/?x"):
            status, headers, body = self.h.ask("net", path)
            self.assertEqual((status, body), (403, b""), path)
        self.assertNotIn("Python", str(headers))

    def test_a_paired_tv_can_only_look(self):
        cookie = self.h.pair()
        self.assertEqual(self.h.ask("net", "/", Cookie=cookie)[2], (phone.ROOM / "tv.html").read_bytes())
        status, _, body = self.h.ask("net", self.LOOKS[0], Cookie=cookie)
        self.assertEqual((status, [s["label"] for s in json.loads(body)["screens"]]), (200, ["PC 1", "PC 2", "PC 3"]))
        status, headers, body = self.h.ask("net", self.LOOKS[1], Cookie=cookie)
        self.assertEqual((status, headers["Content-Type"], body[:2]), (200, "image/jpeg", b"\xff\xd8"))
        self.assertEqual(headers["Cross-Origin-Resource-Policy"], "same-origin")
        every = {"Cookie": cookie, "X-Splice-Local": self.h.local.token, "X-Splice-Control": self.h.srv.token,
                 "Tailscale-User-Login": "me@example.com", "Origin": f"http://127.0.0.1:{self.h.local.server_address[1]}"}
        before = json.loads(self.h.ask("net", self.LOOKS[0], **every)[2])
        for path in ("/approve", "/remove", "/dark", "/list", "/tv/hands", "/tv/camera", "/tv/setup", "/tv/dark", "/tv/size", "/mouse", "/"):
            for body in ({"on": True}, {"open": True}, {"code": "123456"}):
                self.assertEqual(self.h.ask("net", path, body, **every)[0], 403, path)
        for path in ("/approve", "/remove", "/dark", "/camera", "/tv/frame/9?n=0", "/tv/hands"):
            self.assertIn(self.h.ask("net", path, **every)[0], (204, 404), path)
        self.assertEqual(json.loads(self.h.ask("net", self.LOOKS[0], **every)[2]), before)
        self.assertEqual(self.h.pointer.log, [])

    def test_removed_at_once(self):
        cookie = self.h.pair()
        seen, got = json.loads(self.h.ask("net", self.LOOKS[0], Cookie=cookie)[2])["v"], []
        # The clock goes on, so ask until a question is really waiting.
        t = threading.Thread(target=lambda: got.append((self.h.ask("net", f"/tv/state?v={seen}", Cookie=cookie)[0], time.monotonic())))
        t.start()
        time.sleep(.2)
        name = self.said("/list", {"list": 1})["tvs"][0]["id"]
        began = time.monotonic()
        self.assertEqual(self.said("/remove", {"id": name})["said"], "removed")
        t.join()
        self.assertEqual(got[0][0], 403)
        self.assertLess(got[0][1] - began, .4)
        for path in self.LOOKS:
            self.assertEqual(self.h.ask("net", path, Cookie=cookie)[0], 403)
        self.assertIn(b"type this code", self.h.ask("net", "/", Cookie=cookie)[2])

    def test_who_may_knock(self):
        cookie, port = self.h.pair(), self.h.net.server_address[1]
        for host in ("evil.example", f"evil.example:{port}", PC, f"{PC}:1", f"127.0.0.1:{port}", f"localhost:{port}", None):    # DNS rebinding
            self.assertIn(self.h.ask("net", "/", Host=host or "")[0], (400, 403), host)
            self.assertIn(self.h.ask("net", "/pair", {"tv": 1}, Host=host or "")[0], (400, 403), host)
        for address in ("192.168.8.50", "10.0.0.5", "100.100.5.5", "8.8.8.8", "127.0.0.1"):
            self.h.comes_from = address
            for path in ("/", *self.LOOKS):
                self.assertEqual(self.h.ask("net", path, Cookie=cookie)[0], 403, address)
            self.assertEqual(self.h.ask("net", "/pair", {"tv": 1})[0], 403)
        self.h.comes_from = OTHER                               # the same network, but not the TV that has the cookie
        self.assertEqual(self.h.ask("net", self.LOOKS[0], Cookie=cookie)[0], 403)
        self.assertIn(b"type this code", self.h.ask("net", "/", Cookie=cookie)[2])
        self.h.comes_from = TELLY
        for odd in (cookie + "; " + cookie, cookie[:-1], cookie + "x", "splice_tv=", "x" + cookie):
            self.assertEqual(self.h.ask("net", self.LOOKS[0], Cookie=odd)[0], 403, odd)
        self.assertEqual(self.h.ask("net", self.LOOKS[0], Cookie=cookie)[0], 200)

    def test_other_web_pages_cannot_ask(self):
        """The header cannot be sent across sites without a permission that is never given."""
        cookie = self.h.pair()
        for path in self.LOOKS:
            self.assertEqual(self.h.ask("net", path, Cookie=cookie, X_Splice_TV=None)[0], 403)
            self.assertEqual(self.h.ask("local", path, X_Splice_TV=None)[0], 403)
        self.assertEqual(self.h.ask("net", "/pair", {"tv": 1}, X_Splice_TV=None)[0], 403)
        self.assertEqual(self.h.tv.pairing.listing()["waiting"], 0)
        for server in (self.h.net, self.h.local):
            with socket.create_connection(server.server_address, 5) as s:
                s.sendall(b"OPTIONS /pair HTTP/1.1\r\nHost: x\r\nOrigin: http://evil.example\r\n\r\n")
                said = s.recv(4000)
            self.assertIn(b" 501 ", said)
            self.assertNotIn(b"Access-Control", said)

    def test_odd_bodies(self):
        for body in ("", "x", "[]", "5", "x" * 300, "[" * 200, "\ud83d".encode("utf-8", "surrogatepass")):
            self.assertEqual(self.h.ask("net", "/pair", body)[0], 400)
        for secret in (None, 5, [], {}, "", "x"):
            self.assertEqual(self.h.ask("net", "/paired", {"secret": secret})[2], b'{"state": "over"}')
        self.assertEqual(self.h.ask("net", "/pair", {"tv": 1}, Content_Length="-1")[0], 400)

    def test_too_many_and_too_slow(self):
        """Strangers cannot keep a paired TV out, and nobody can hold a connection by asking very slowly."""
        cookie = self.h.pair()
        held = []
        self.addCleanup(lambda: [s.close() for s in held])
        for i in range(30):
            self.h.comes_from = f"192.168.7.{100 + i // 10}"
            held.append(socket.create_connection(self.h.net.server_address, 5))
            time.sleep(.005)
        time.sleep(.1)
        self.assertEqual(len(self.h.net._open), tv.Doors.STRANGERS)
        self.h.comes_from = TELLY
        self.assertEqual(self.h.ask("net", self.LOOKS[0], Cookie=cookie)[0], 200)
        with patch.object(tv.Doors, "SLOW", .6):
            slow, began = held[0], time.monotonic()
            slow.settimeout(3)
            with self.assertRaises(OSError):
                while time.monotonic() - began < 4:
                    slow.sendall(b"G")                      # each letter alone would start the clock again
                    time.sleep(.1)
            self.assertLess(time.monotonic() - began, 3)
        time.sleep(.3)
        self.assertEqual(self.h.net._open, {})


class LocalDoor(Together):
    def test_only_this_pc_and_its_own_page(self):
        port = self.h.local.server_address[1]
        self.assertEqual(self.h.local.server_address[0], "127.0.0.1")
        self.assertIn(self.h.local.token.encode(), self.h.ask("local", "/")[2])
        self.assertEqual(self.h.ask("local", "/tv")[2], (phone.ROOM / "tv.html").read_bytes())
        code = self.h.tv.pairing.start(TELLY)[1]
        for bad in (dict(Host=f"evil.example:{port}"), dict(Host=f"{PC}:{port}"), dict(Origin="http://evil.example"), dict(Origin="null"), dict(Origin=None),
                    dict(Origin=f"http://localhost:{port}"), dict(X_Splice_Local="x"), dict(X_Splice_Local=None), dict(X_Splice_Local="\u00e9")):
            for path, body in (("/approve", {"code": code}), ("/dark", {"on": True}), ("/list", {"list": 1})):
                self.assertEqual(self.h.ask("local", path, body, **bad)[0], 403, bad)
        for host in ("evil.example", f"evil.example:{port}", "127.0.0.1", f"{PC}:{port}"):
            for path in ("/", "/tv", "/tv/state?v=0", "/tv/frame/0?n=0"):
                self.assertEqual(self.h.ask("local", path, Host=host)[0], 403)
        self.assertFalse(self.h.room.dark)
        self.assertEqual(self.said("/approve", {"code": code})["said"], "yes")

    def test_a_wrong_code_and_removing(self):
        self.assertEqual(self.said("/approve", {"code": "x"})["said"], "wrong")
        self.assertEqual(self.said("/approve", {})["said"], "wrong")
        self.assertEqual(self.h.ask("local", "/other", {"a": 1})[0], 404)
        self.assertEqual(self.said("/remove", {"id": ["x"]})["said"], "gone")


class Hidden(Together):
    def picture(self, cookie):
        return self.h.ask("net", "/tv/frame/0?n=0", Cookie=cookie)[0]

    def state(self, cookie):
        return json.loads(self.h.ask("net", "/tv/state?v=0", Cookie=cookie)[2])

    def test_hide_everything_on_the_phone_page(self):
        cookie = self.h.pair()
        self.assertEqual(self.picture(cookie), 200)
        self.h.mirror.put(b'{"w":1,"h":1,"hide":1}')
        time.sleep(.25)
        self.assertEqual(self.picture(cookie), 204)
        s = self.state(cookie)
        self.assertTrue(s["dark"])
        self.assertFalse({"screens", "chips", "target", "at"} & set(s))
        self.h.mirror._now = time.monotonic() - 60, b'{"hide":1}'       # the phone page was closed: still hidden
        time.sleep(.25)
        self.assertEqual(self.picture(cookie), 204)
        self.h.mirror.put(b'{"yaw":0}')
        time.sleep(.25)
        self.assertEqual(self.picture(cookie), 200)

    def test_hidden_from_the_camera_page_or_the_pc_also_after_a_restart(self):
        cookie = self.h.pair()
        self.assertEqual(self.h.ask("phone", "/tv/dark", {"on": True})[0], 200)
        self.assertEqual(self.picture(cookie), 204)
        self.h.close()
        self.h = House(store=self.folder / "tvs.json")
        self.assertTrue(self.state(cookie)["dark"])         # the TV is still let in, and still sees nothing
        self.assertEqual(self.picture(cookie), 204)
        self.assertFalse(self.said("/dark", {"on": False})["dark"])
        self.assertEqual(self.picture(cookie), 200)
        self.assertFalse((self.folder / "tvs.dark").exists())

    def test_a_picture_on_its_way_when_everything_is_hidden(self):
        real = self.h.room._smaller

        def slowly(*a):
            done = real(*a)
            self.h.room.darken(True)
            return done
        with patch.object(self.h.room, "_smaller", slowly):
            self.assertIsNone(self.h.room.picture("x", 0, 0))


class PhoneDoor(Together):
    def test_the_same_demands_as_the_mouse(self):
        paths = [("/tv/camera", {"open": True}), ("/tv/hands", {"id": "x", "n": 1, "h": []}), ("/tv/setup", {"id": "x"}), ("/tv/size", {"get": True}), ("/tv/dark", {"on": True})]
        for path, body in paths:
            for bad in (dict(Tailscale_User_Login="other@example.com"), dict(Tailscale_User_Login=None), dict(Tailscale_Funnel_Request="1"), dict(Origin="http://evil.example"),
                        dict(Origin=None), dict(X_Splice_Control="x"), dict(X_Splice_Control=None)):
                self.assertEqual(self.h.ask("phone", path, body, **bad)[0], 403, (path, bad))
        mouse, self.h.srv.mouse = self.h.srv.mouse, None        # view only was chosen
        for path, body in paths:
            self.assertEqual(self.h.ask("phone", path, body)[0], 403)
        self.h.srv.mouse = mouse
        for path in ("/camera", "/tv-setup.js"):
            self.assertEqual(self.h.ask("phone", path, Tailscale_User_Login="other@example.com")[0], 403)
        self.h.srv.tv = None                                    # not started with --tv
        self.assertEqual(self.h.ask("phone", "/camera")[0], 404)
        for path, body in paths:
            self.assertEqual(self.h.ask("phone", path, body)[0], 403)

    def test_odd_points(self):
        c = Camera(self.h)
        for h in ([[.5, .5]], [[.5, .5, 1]], [[.5, "x", True]], [[float("nan"), 0, True]], [[3, 0, True]], [[True, 0, True]], [[0, 0, True]] * 3, "x", None, {"a": 1}):
            self.assertEqual(self.h.ask("phone", "/tv/hands", dict(id=c.id, n=5, h=h))[0], 400, h)
        for body in ("[]", "", "x" * 600, '{"id":1}'):
            self.assertEqual(self.h.ask("phone", "/tv/hands", body)[0], 400)
        for e in (dict(show="x"), dict(corner=4), dict(corner=1.0), dict(inch=float("nan")), dict(inch=500), dict(scale=9), dict(what=1)):
            self.assertEqual(self.h.ask("phone", "/tv/setup", dict(e, id=c.id))[0], 400, e)
        self.assertEqual(self.h.ask("phone", "/tv/size", {"get": True})[2], b'{"tvs": []}')

    def test_setup_reaches_the_tv_and_ends_with_the_phone(self):
        c = Camera(self.h)
        ask = lambda **e: self.h.ask("phone", "/tv/setup", dict(e, id=c.id))[0]
        state = lambda: json.loads(self.h.room.state(-1))
        self.assertEqual(ask(show="corner", corner=2, inch=55, scale=1.3), 200)
        self.assertEqual((state()["setup"], state()["scale"]), ({"show": "corner", "corner": 2, "inch": 55}, 1.3))
        self.assertEqual(ask(), 200)
        self.assertEqual(state()["setup"], {})
        ask(show="markers")
        later = Camera(self.h)                                  # another page took over
        self.assertEqual((ask(), c.post((.5, .5, False)), later.post()), (409, 409, 200))
        with patch.object(tvroom, "GONE", .2):
            time.sleep(.5)
            self.assertEqual((state()["setup"], state()["phone"]), ({}, False))

    def test_a_lost_phone_lets_go_of_the_button(self):
        c = Camera(self.h)
        c.pinch(.18, .46)
        self.assertEqual(self.h.room._open, 0)
        c.slide((.3, .5), (.6, .6), let_go=False)
        self.assertTrue(self.h.pointer.held)
        began = time.monotonic()                                # nothing more arrives
        while self.h.pointer.held and time.monotonic() - began < 2:
            time.sleep(.02)
        self.assertLess(time.monotonic() - began, tvroom.LOST + .4)
        c.show((.6, .6, True), seconds=.5)                      # back, still pinched: that is no new press
        c.show((.6, .6, False))
        self.assertEqual(self.h.pointer.buttons(), [("left", True), ("left", False)])


class Hands(unittest.TestCase):
    """The room by itself, with a clock that the test moves."""
    windows = None

    def setUp(self):
        self.clock = Clock()
        self.h = House(windows=self.windows, watch=False, clock=self.clock)
        self.addCleanup(self.h.close)
        self.room, self.n = self.h.room, 0
        self.room.state(-1)                 # a TV is looking
        self.id = self.room.camera()["id"]

    def post(self, *hands, dt=.04, **more):
        self.clock.now += dt
        self.n += 1
        self.assertEqual(self.room.hands(dict(id=self.id, n=self.n, h=[list(h) for h in hands], **more)), {})
        return self.view

    @property
    def view(self):
        return self.room._view

    def tap(self, x, y, ms=120):
        self.post((x, y, False))
        for _ in range(max(1, ms // 40)):
            self.post((x, y, True))
        return self.post((x, y, False))

    def middle(self, slot):
        x, y, w, h = next(s["box"] for s in self.view["screens"] if s["slot"] == slot)
        return x + w / 2, y + h / 2

    def cross(self, slot):
        x, y, w, h = next(s["box"] for s in self.view["screens"] if s["slot"] == slot)
        return x + w - .03, y - .025

    def buttons(self):
        return self.h.pointer.buttons()

    def test_timing_is_that_of_the_phone_page(self):
        page = (phone.ROOM / "index.html").read_text(encoding="utf-8")
        hand = {k: float(v) for k, v in re.findall(r"(\w+):([\d.]+)", re.search(r"const HAND=\{(.*?)\}", page)[1])}
        for name, ours in (("drag", tvroom.DRAG), ("right", tvroom.RIGHT), ("ring", tvroom.RING), ("glimpse", tvroom.GLIMPSE), ("flash", tvroom.FLASH)):
            self.assertAlmostEqual(hand[name], ours * 1000, msg=name)
        self.assertAlmostEqual(hand["two"] / 852, tvroom.MOVED, places=3)       # px on a phone held sideways
        self.assertRegex(page, r"Math\.hypot\(m\.x-start\.x,m\.y-start\.y\)>18\)return 'scroll'")
        self.assertAlmostEqual(18 / 852, tvroom.SCROLL, places=3)

    def test_open_close_and_bring_back(self):
        x, y = self.middle(1)
        self.assertEqual(self.post((x, y, False))["target"], ("tile", 1))
        self.assertEqual(self.tap(x, y)["open"], 1)
        self.assertEqual([s["slot"] for s in self.view["screens"]], [1])
        self.assertEqual(self.tap(.07, .05)["open"], None)
        self.assertEqual(self.tap(*self.cross(1))["chips"][0]["label"], "PC 2")
        self.assertEqual([s["slot"] for s in self.view["screens"]], [0, 2])
        x, y, w, h = self.view["chips"][0]["box"]
        self.assertEqual(self.tap(x + w / 2, y + h / 2)["chips"], [])
        self.tap(*self.middle(0))
        self.assertEqual(self.post((.5, .5, False), back=True)["open"], None)
        self.tap(*self.middle(0))
        self.tap(.91, .05)                  # Close, on the opened screen
        self.assertEqual((self.view["open"], [c["what"] for c in self.view["chips"]]), (None, [0]))
        self.assertEqual(self.buttons(), [])

    def test_every_button_is_where_the_pinch_finds_it(self):
        """What is drawn and what is hit come from the same boxes, and no two buttons share a place."""
        self.tap(*self.cross(0))
        for c in self.view["chips"]:
            x, y, w, h = c["box"]
            for p in ((x + .001, y + .001), (x + w - .001, y + h - .001)):
                self.assertEqual(self.room._target(p), ("chip", c["what"]))
        for s in self.view["screens"]:
            self.assertEqual(self.room._target(self.cross(s["slot"])), ("shut", s["slot"]))
            x, y, w, h = s["box"]
            self.assertTrue(0 <= x and y >= .05 and x + w <= 1 and y + h <= .86, s)

    def test_move_a_screen(self):
        x, y = self.middle(0)
        self.post((x, y, False))
        for i in range(12):
            self.post((x + i * .02, y - i * .01, True))
        self.post((x + .22, y - .11, False))
        got = self.middle(0)
        self.assertAlmostEqual(got[0], x + .22, 2)
        self.assertAlmostEqual(got[1], y - .11, 2)
        self.assertIsNone(self.view["open"])
        for i in range(12):                 # never out of the picture
            self.post((.5, .3, False)) if not i else self.post((min(1, .5 + i * .1), 1, True))
        self.post((1, 1, False))
        for s in self.view["screens"]:
            self.assertLessEqual(max(s["box"][0] + s["box"][2], s["box"][1] + s["box"][3]), 1.0001)

    def test_click_right_click_and_drag(self):
        self.tap(*self.middle(1))
        self.tap(.5, .547)
        self.assertEqual(self.buttons(), [("left", True), ("left", False)])
        spot = next(e for e in self.h.pointer.log if e[0] == "move")
        self.assertAlmostEqual(spot[1], 1920 + 960, delta=3)    # the middle of the second monitor
        self.assertAlmostEqual(spot[2], 540, delta=3)
        self.h.pointer.log.clear()
        self.post((.5, .5, False))
        for _ in range(18):
            self.post((.5, .5, True))
        self.assertTrue(0 < self.view["ring"] < 1)
        self.assertEqual(self.buttons(), [])
        for _ in range(12):
            self.post((.5, .5, True))
        self.post((.5, .5, False))
        self.assertEqual(self.buttons(), [("right", True), ("right", False)])
        self.h.pointer.log.clear()
        self.post((.3, .5, False))
        for i in range(14):
            self.post((.3 + i * .01, .5, True))
        self.assertTrue(self.h.pointer.held)
        self.post((.45, .5, False))
        self.assertEqual(self.buttons(), [("left", True), ("left", False)])

    def dragging(self):
        self.room.hands(dict(id=self.id, n=self.n, h=[]))
        self.h.pointer.log.clear()
        if self.view.get("open") is None:
            self.post((*self.middle(0), False))
            self.tap(*self.middle(0))
        self.post((.3, .5, False))
        for i in range(12):
            self.post((.3 + i * .02, .5, True))
        self.assertTrue(self.h.pointer.held)

    def test_whatever_interrupts_a_drag_lets_go(self):
        def lost():
            self.clock.now += tvroom.LOST + .1
            self.room.tick()

        def hidden():
            self.h.mirror.put(b'{"hide":1}')
            self.room.tick()
            self.h.mirror.put(b"{}")
            self.addCleanup(self.room.tick)
        for name, stop in dict(
                no_hand=self.post, back=lambda: self.post((.5, .5, True), back=True), second_hand=lambda: self.post((.4, .5, True), (.6, .5, True)),
                lost=lost, setup=lambda: self.room.setup({"id": self.id, "show": "check"}), dark=lambda: self.room.darken(True),
                hidden=hidden, new_page=self.room.camera, refused=lambda: (setattr(self.h.pointer, "accept", False), self.post((.6, .6, True))),
                end=self.room.close).items():
            with self.subTest(name):
                self.dragging()
                stop()
                self.assertFalse(self.h.pointer.held)
                self.assertEqual(self.buttons(), [("left", True), ("left", False)])
                self.h.pointer.accept = True
                self.id = self.room.camera()["id"]
                self.n = 0
                self.room.setup({"id": self.id})
                self.room.darken(False)
                self.room.tick()

    def test_an_error_during_a_drag_lets_go(self):
        self.dragging()
        with patch.object(self.h.mouse, "act", side_effect=OSError):
            self.post((.6, .6, True))
        self.assertFalse(self.h.pointer.held)

    def test_a_hand_that_arrives_closed_does_nothing(self):
        for _ in range(5):
            self.post((*self.middle(0), True))
        self.assertIsNone(self.post((*self.middle(0), False))["open"])
        self.assertEqual(self.tap(*self.middle(0))["open"], 0)

    def test_a_late_message_is_not_used(self):
        self.tap(*self.middle(0))
        at = self.post((.4, .4, False))["at"]
        self.assertEqual(self.room.hands(dict(id=self.id, n=self.n - 1, h=[[.9, .9, True]])), {})
        self.assertEqual(self.view["at"], at)

    def test_both_hands_scroll(self):
        self.tap(*self.middle(0))
        self.post((.4, .5, False), (.6, .5, False))
        for i in range(8):
            self.post((.4, .5 + i * .02, True), (.6, .5 + i * .02, True))
        self.post((.4, .6, True))                       # one opens first: no click from the other
        self.post((.4, .6, False))
        self.assertTrue([e for e in self.h.pointer.log if e[0] == "wheel" and e[2] > 0])
        self.assertEqual(self.buttons(), [])

    def test_an_administrator_window(self):
        self.tap(*self.middle(0))
        self.h.pointer.above = True
        self.assertIn("administrator", self.tap(.5, .5)["hint"])
        self.assertEqual(self.buttons(), [])

    def test_pictures_only_of_what_is_shown_and_no_more_than_needed(self):
        number, small = self.room.picture("a", 0, 0)
        from PIL import Image
        import io
        self.assertEqual(max(Image.open(io.BytesIO(small)).size), 640)
        self.assertGreater(self.h.desk.asked.get(0, (0, 0))[0], 0)      # the sender knows that somebody looks
        self.tap(*self.middle(1))
        with patch.object(self.room, "_stop", Mock(is_set=Mock(side_effect=[False, True]))):
            self.assertIsNone(self.room.picture("a", 0, 0))             # not on the TV now
            self.assertIsNone(self.room.picture("a", 77, 0))
        self.assertEqual(max(Image.open(io.BytesIO(self.room.picture("a", 1, 0)[1])).size), 1280)


class ViewOnly(unittest.TestCase):
    def test_without_control(self):
        h = House(control=False)
        self.addCleanup(h.close)
        self.assertFalse(json.loads(h.room.state(-1))["control"])
        self.assertEqual(h.ask("phone", "/tv/camera", {"open": True})[0], 403)


class IPhone(Hands):
    windows = {5: dict(title="Whatever", program="5KPlayer.exe", picture=receiver()),
               6: dict(title="AirServer, reviews and prices", program="chrome.exe", picture=screen(1)),
               7: dict(title="Notes", program="notes.exe", picture=screen(2))}

    def settle(self, slot):
        """Until its first picture is there and has been measured."""
        for _ in range(100):
            self.clock.now += 1.1
            self.room.state(-1)
            self.room.tick()
            if self.room._shapes.get(slot):
                return self.room._shapes[slot]
            time.sleep(.03)
        self.fail("no picture")

    def show(self):
        self.clock.now += 4
        self.room.state(-1)
        self.room.tick()
        x, y, w, h = next(c["box"] for c in self.view["chips"] if c["label"] == "Show iPhone")
        self.tap(x + w / 2, y + h / 2)

    def test_offered_shown_cropped_and_never_clicked(self):
        self.show()
        self.assertEqual((self.view["open"], self.view["screens"][0]["label"]), (6, "iPhone"))
        shape, box = self.settle(6)[1:3]
        self.assertAlmostEqual(shape, 300 / 640, delta=.02)
        for got, want in zip(box, (300, 45, 600, 685)):
            self.assertAlmostEqual(got, want, delta=6)
        import io
        from PIL import Image
        small = Image.open(io.BytesIO(self.room.picture("a", 6, 0)[1]))
        self.assertAlmostEqual(small.width / small.height, 300 / 640, delta=.02)
        self.tap(.5, .5)
        self.assertIn("only be watched", self.view["hint"])
        self.post((.5, .5, False))
        for i in range(40):
            self.post((.5, .5 + i * .005, True))
        self.post((.5, .7, False))
        self.post((.45, .5, False), (.55, .5, False))
        for i in range(8):
            self.post((.45, .5 + i * .02, True), (.55, .5 + i * .02, True))
        self.assertEqual(self.h.pointer.log, [])
        self.post()
        self.clock.now += 4                                 # it stays an iPhone while Windows does not list its window
        self.room.state(-1)
        with patch.object(self.h.apps, "listing", return_value=[]):
            self.room.tick()
        self.assertTrue(self.room._only_look(6))
        self.post((.5, .5, False))
        self.tap(.91, .05)
        self.assertEqual(self.h.popouts.listing(), [])
        self.assertFalse(self.room._receivers)

    def test_a_window_pulled_out_by_the_phone_is_looked_at_before_it_can_be_clicked(self):
        ids = {c["title"]: c["id"] for c in self.h.apps.listing()}
        phone_, notes = (self.h.popouts.open(ids[t])["slot"] for t in ("Whatever", "Notes"))
        with patch.object(self.room, "_find_receiver"):
            self.room.tick()
        self.assertTrue(self.room._only_look(phone_) and self.room._only_look(notes))
        self.clock.now += 1.1
        self.room.state(-1)
        self.room.tick()
        self.assertTrue(self.room._only_look(phone_))
        self.assertFalse(self.room._only_look(notes))

    def test_only_a_receiver_is_offered(self):
        offer = lambda **w: (setattr(self.h.desktop, "open", {9: dict(dict(picture=screen(0)), **w)}), setattr(self.room, "_looked", -1e9),
                             self.room.state(-1), self.room.tick(), self.room._offer)[-1]
        self.assertTrue(offer(title="x", program="AirServer.exe"))
        self.assertTrue(offer(title="LonelyScreen", program="odd.exe", silent=True))        # Windows does not say which program
        self.assertFalse(offer(title="LonelyScreen", program="odd.exe"))
        self.assertFalse(offer(title="Reflector 4 review - Browser", program="firefox.exe"))
        self.assertFalse(offer(title="Reflector 4 review - Browser", program="firefox.exe", silent=True))
        self.assertFalse(offer(title="x", program="AirServer.exe", minimized=True))

    def test_the_shape(self):
        whole = upright(receiver())
        self.assertEqual(upright(receiver(bright=False), whole), whole)             # a dark app on the phone
        self.assertEqual(upright(receiver(bar=False)), whole)
        self.assertIsNone(upright(receiver(phone=(800, 380)), whole))               # turned sideways
        self.assertIsNone(upright(screen(0)))
        from PIL import Image
        self.assertEqual(upright(Image.new("RGB", (900, 700)), whole), whole)       # protected video is black
        self.assertIsNone(upright(Image.new("RGB", (900, 700))))


# The gestures were tested above already, without the program windows.
for name in [n for n in dir(Hands) if n.startswith("test_")]:
    setattr(IPhone, name, None) if name not in vars(IPhone) else None


class HidesTest(unittest.TestCase):
    def test_what_the_phone_page_said(self):
        m = phone.Mirror()
        h = Hides(m)
        self.assertIsNone(h.hides())
        for said, want in ((b'{"hide":1}', True), (b'{"yaw":1}', False), (b"x", None)):
            m.put(said)
            self.assertIs(h.hides(), want)
        self.assertFalse(m.put(b"{}"))      # asking did not look like the live view being open


class SizeTest(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(tvsize.plausible(121, 68), 54.6)
        for bad in ((16, 9), (0, 0), (None, 5), (68, 121), (500, 280)):
            self.assertIsNone(tvsize.plausible(*bad))
        run = lambda text: lambda *a, **k: SimpleNamespace(stdout=text)
        rows = b'[{"MaxHorizontalImageSize":121,"MaxVerticalImageSize":68},{"MaxHorizontalImageSize":60,"MaxVerticalImageSize":34},{}]'
        self.assertEqual(tvsize.reported(run(rows), "win32"), [54.6, 27.2])
        self.assertEqual(tvsize.reported(run(b"no"), "win32"), [])
        self.assertEqual(tvsize.reported(run(rows), "linux"), [])


if __name__ == "__main__":
    unittest.main()
