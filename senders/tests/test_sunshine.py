"""Finding a Sunshine host, against a stand-in on this machine. No real host is used."""
import json
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from splicesend import sunshine
from splicesend.halo import Halo
from splicesend.store import Store
from splicesend.sunshine import LONGEST, UNKNOWN, Sunshine, fetch, parse

SECRETS = ("LIVING-ROOM", "02:00:00:00:00:01", "192.0.2.7", "SOME-UNIQUE-ID")
INFO = f"""<?xml version="1.0" encoding="utf-8"?>
<root status_code="200"><hostname>{SECRETS[0]}</hostname><appversion>7.1.431.-1</appversion><uniqueid>{SECRETS[3]}</uniqueid>
<mac>{SECRETS[1]}</mac><LocalIP>{SECRETS[2]}</LocalIP><PairStatus>0</PairStatus><currentgame>0</currentgame>
<state>SUNSHINE_SERVER_FREE</state></root>""".encode()
OK = b"HTTP/1.1 200 OK\r\nContent-Type: application/xml\r\n\r\n"


class Fake:
    """Sends the parts to each caller, with a pause after each, and keeps the line open when asked."""

    def __init__(self, test, *parts, pause=0, hold=False):
        self.parts, self.pause, self.hold, self.asked = parts, pause, hold, []
        self.done = threading.Event()
        self.s = socket.create_server(("127.0.0.1", 0))
        self.port = self.s.getsockname()[1]
        test.addCleanup(self.s.close)
        test.addCleanup(self.done.set)
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            try:
                c, _ = self.s.accept()
            except OSError:
                return
            with c:
                try:
                    self.asked.append(c.recv(4096))
                    for part in self.parts:
                        c.sendall(part)
                        self.done.wait(self.pause)
                    if self.hold:
                        self.done.wait(5)
                except OSError:
                    pass


class Fetch(unittest.TestCase):
    def test_a_host(self):
        host = Fake(self, OK, INFO[:50], INFO[50:], hold=True)      # in pieces, and the line stays open
        began = time.monotonic()
        self.assertEqual(parse(fetch(host.port)), dict(protocol="7.1.431.-1", busy=False, paired=None))
        self.assertLess(time.monotonic() - began, .9)
        self.assertTrue(host.asked[0].startswith(b"GET /serverinfo HTTP/1.1\r\n"))
        self.assertNotIn(b"uthorization", host.asked[0])

    def test_nobody_there(self):
        with socket.create_server(("127.0.0.1", 0)) as s:
            port = s.getsockname()[1]
        self.assertIsNone(fetch(port))

    def test_time_and_size_have_a_limit(self):
        slow = Fake(self, OK, *[b"<a/>"] * 100, pause=.05)
        began = time.monotonic()
        self.assertIsNone(fetch(slow.port, .3))
        self.assertLess(time.monotonic() - began, 1)
        silent = Fake(self, hold=True)
        self.assertIsNone(fetch(silent.port, .2))
        self.assertIsNone(fetch(Fake(self, OK, b"x" * LONGEST * 3, hold=True).port))

    def test_another_answer_is_not_followed(self):
        for head in (b"HTTP/1.1 302 Found\r\nLocation: http://192.0.2.1/\r\n\r\n", b"HTTP/1.1 401 No\r\n\r\n", b"SSH-2.0-x\r\n\r\n"):
            self.assertIsNone(fetch(Fake(self, head + INFO).port))


class Parse(unittest.TestCase):
    def test_busy_and_paired(self):
        made = parse(INFO.replace(b"_FREE", b"_BUSY").replace(b"<PairStatus>0", b"<PairStatus>1"))
        self.assertEqual((made["busy"], made["paired"]), (True, True))

    def test_only_a_sunshine_answer_counts(self):
        bomb = b'<!DOCTYPE root [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]>'
        for body in (b"", b"<root", b"\xff\xfe", b"<html/>", INFO.replace(b'"200"', b'"401"'), INFO.replace(b"SUNSHINE", b"MJOLNIR"),
                     INFO.replace(b"<root ", bomb + b"<root ").replace(b"7.1.431.-1", b"&b;"), INFO.decode().encode("utf-16"),
                     INFO.replace(b"<state>", b"<x>").replace(b"</state>", b"</x>"), INFO + b" " * LONGEST):
            self.assertIsNone(parse(body), body[:80])

    def test_a_strange_version_is_left_out(self):
        self.assertIsNone(parse(INFO.replace(b"7.1.431.-1", b"&lt;img onerror=x&gt;"))["protocol"])


class Cached(unittest.TestCase):
    def settle(self, s):
        end = time.monotonic() + 3
        while s._busy and time.monotonic() < end:
            time.sleep(.005)
        self.assertFalse(s._busy)

    def make(self, found, body, **more):
        self.now, self.find, self.ask = [0], Mock(return_value=found), Mock(return_value=body)
        return Sunshine(self.find, self.ask, clock=lambda: self.now[0], **more)

    def test_absent_is_looked_for_once_a_minute(self):
        s = self.make((None, None), None)
        self.assertEqual(s.read(), UNKNOWN)
        self.settle(s)
        for self.now[0] in range(0, 60, 2):
            self.assertEqual(s.read(), dict(UNKNOWN, installed=False, running=False))
        self.assertEqual((self.find.call_count, self.ask.call_count), (1, 1))
        self.now[0] = 61
        s.read()
        self.settle(s)
        self.assertEqual(self.ask.call_count, 2)

    def test_stopped_then_running(self):
        s = self.make(("Apollo", "0.4.6"), None)
        s.read()
        self.settle(s)
        self.assertEqual(s.read(), dict(UNKNOWN, installed=True, running=False, name="Apollo", version="0.4.6"))
        self.ask.return_value, self.now[0] = INFO, 11
        s.read()
        self.settle(s)
        self.assertEqual(s.read(), dict(installed=True, running=True, name="Apollo", version="0.4.6", protocol="7.1.431.-1", busy=False, paired=None))

    def test_a_slow_host_does_not_hold_up_the_page(self):
        gate = threading.Event()
        self.addCleanup(gate.set)
        s = Sunshine(lambda: (None, None), lambda: gate.wait(5) and INFO)
        began = time.monotonic()
        for _ in range(50):
            self.assertIsNone(s.read()["running"])
        self.assertLess(time.monotonic() - began, .5)
        self.assertEqual(sum(t.name == "sunshine" for t in threading.enumerate()), 1)
        gate.set()
        self.settle(s)
        self.assertTrue(s.read()["running"] and s.read()["installed"])      # a copy that was only unpacked

    def test_a_registry_that_refuses_is_not_installed(self):
        s = self.make((None, None), None)
        self.find.side_effect = PermissionError
        s.read()
        self.settle(s)
        self.assertEqual(s.read()["installed"], False)


class Device(unittest.TestCase):
    def test_the_pc_tells_it_and_nothing_private(self):
        host = Fake(self, OK + INFO)
        s = Sunshine(lambda: ("Sunshine", None), lambda: fetch(host.port))
        srv = Mock(apps=None, music=None, side=None, popouts=None)
        srv.desk.snapshot.return_value = dict(live=None)
        srv.desk.asked.resting = {}
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        halo = Halo(srv, Store(Path(home.name) / "halo.json"), sunshine=s)
        s.read()
        Cached.settle(self, s)
        pc, *others = halo._devices()["devices"]
        self.assertEqual((pc["id"], pc["online"], pc["sunshine"]["running"]), ("pc", True, True))
        self.assertTrue(all("sunshine" not in o for o in others))
        self.assertFalse([x for x in SECRETS if x in json.dumps(pc)])


class Installed(unittest.TestCase):
    def test_elsewhere_than_windows(self):
        with patch.object(sunshine.sys, "platform", "linux"), patch.object(sunshine.shutil, "which", return_value=None):
            self.assertEqual(sunshine.installed(), (None, None))

    def test_windows_registry(self):
        """A stand-in registry: the version entry still needs a real PC."""
        class Key:
            def __init__(self, path): self.path = path      # noqa: E704
            def __enter__(self): return self                # noqa: E704
            def __exit__(self, *a): pass                    # noqa: E704
            def Close(self): pass                           # noqa: E704
        opened = []

        def open_key(root, path, *a):
            opened.append(path)
            if "Apollo" not in path:
                raise FileNotFoundError
            return Key(path)
        reg = Mock(OpenKey=open_key, QueryValueEx=lambda k, n: ("0.4.6", 1), KEY_READ=1, KEY_WOW64_64KEY=256)
        with patch.object(sunshine.sys, "platform", "win32"), patch.dict("sys.modules", winreg=reg), \
                patch.dict(sunshine.os.environ, ProgramW6432="/nowhere"):
            self.assertEqual(sunshine.installed(), ("Apollo", "0.4.6"))
        self.assertTrue(all(p.startswith((r"SYSTEM\CurrentControlSet\Services", r"SOFTWARE\Microsoft\Windows")) for p in opened))


if __name__ == "__main__":
    unittest.main()
