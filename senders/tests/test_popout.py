import json
import threading
import time
import unittest
from unittest.mock import Mock

import phone
from server import Desk
from splicesend.monitors import CaptureError, Monitor
from splicesend.popout import LOOKING, Backend, Feed, OneWindow, Popouts, short


class Window:
    """Stands in for OneWindow."""
    def __init__(self, key, label, slot, welcome):
        self.key, self.label, self.id, self.welcome = key, label, f"window-{slot}", welcome
        self.closed = self.hidden = self.thinned = False

    def thin(self, on):
        self.thinned = on

    def gone(self):
        return self.closed

    def monitor(self):
        return None if self.hidden else Monitor(self.id, self.label, 0, 0, 64, 48, False, True)

    def grab(self):
        return 64, 48, bytes([90, 120, 30, 0]) * (64 * 48)


class Desktop:
    """As much of Windows as OneWindow.thin() uses, for one window."""
    def __init__(self, style=0x100, attributes=None, works=True):
        self.style, self.attributes, self.works, self.moves, self.alive = style, attributes, works, [], True

    def GetWindowThreadProcessId(self, hwnd, pid):
        pid._obj.value = 7
        return int(self.alive)

    def GetWindowLongPtrW(self, hwnd, which):
        return self.style

    def SetWindowLongPtrW(self, hwnd, which, style):
        self.style = style

    def SetLayeredWindowAttributes(self, hwnd, colour, alpha, flags):
        self.attributes = (alpha, flags) if self.works else None
        return self.works

    def GetLayeredWindowAttributes(self, hwnd, colour, alpha, flags):
        if self.attributes:
            alpha._obj.value, flags._obj.value = self.attributes
        return bool(self.attributes)

    def GetWindowRect(self, hwnd, rect):
        rect._obj.left, rect._obj.top = 40, 50
        return True

    def IsIconic(self, hwnd):
        return False

    def SetWindowPos(self, hwnd, after, x, y, w, h, flags):
        assert flags & 0x15 == 0x15       # keeps its size and its place in the stack, and is not activated
        self.moves.append((x, y))


class ThinTest(unittest.TestCase):
    def window(self, **desktop):
        w = OneWindow.__new__(OneWindow)
        w.key, w._u = (5, 7), Desktop(**desktop)
        return w

    def test_there_and_back(self):
        w = self.window()
        self.assertTrue(w.thin(True))
        self.assertEqual((w._u.style, w._u.attributes), (0x80100, (254, 2)))
        self.assertEqual(w._u.moves, [(40, 51), (40, 50)])       # ends where it was
        self.assertTrue(w.thin(True))                            # twice changes nothing
        self.assertEqual(len(w._u.moves), 2)
        self.assertTrue(w.thin(False))
        self.assertEqual(w._u.style, 0x100)

    def test_left_over_from_a_crash_is_put_right(self):
        w = self.window(style=0x80100, attributes=(254, 2))
        self.assertTrue(w.thin(True))
        w.thin(False)
        self.assertEqual(w._u.style, 0x100)

    def test_others_are_left_alone(self):
        for attributes in ((200, 2), (254, 3), None):
            w = self.window(style=0x80100, attributes=attributes)
            self.assertFalse(w.thin(True))
            self.assertFalse(w.thin(False))
            self.assertEqual((w._u.style, w._u.attributes, w._u.moves), (0x80100, attributes, []))

    def test_never_half_made_and_never_a_closed_window(self):
        w = self.window(works=False)
        self.assertFalse(w.thin(True))
        self.assertEqual(w._u.style, 0x100)
        w = self.window()
        w._u.alive = False
        self.assertFalse(w.thin(True))
        self.assertEqual(w._u.style, 0x100)


class PopoutTest(unittest.TestCase):
    def setUp(self):
        self.apps, self.mouse = Mock(), Mock()
        self.apps.key.side_effect = lambda t: (t, 1)
        self.apps.resolve.side_effect = lambda t: (t, dict(title=f"file - {t}", minimized=False, group=None, slot=1))
        self.out = Popouts(self.apps, self.mouse, window=Window)
        self.addCleanup(self.out.stop)

    def wait(self, check):
        end = time.monotonic() + 3
        while not check() and time.monotonic() < end:
            time.sleep(.02)
        return check()

    def test_out_and_back(self):
        got = self.out.open("Notepad")
        self.assertEqual(got, dict(slot=6, label="Notepad", near=1))
        self.assertEqual(self.out.open("Notepad"), got)   # not twice
        self.assertTrue(self.wait(self.out.feed(6).latest))
        self.mouse.attach.assert_called_once()
        self.assertEqual(self.out.mark([dict(id="Notepad"), dict(id="Other")]),
                         [dict(id="Notepad", out=6), dict(id="Other", out=None)])
        window = self.out._out[6]["window"]
        self.assertTrue(window.thinned)
        self.assertTrue(self.out.close(6))
        self.assertFalse(window.thinned)
        self.mouse.detach.assert_called_once_with(6)
        self.assertIsNone(self.out.feed(6))
        self.assertFalse(self.out.close(6))

    def test_five_at_most_and_closed_ones_make_room(self):
        self.assertEqual([self.out.open(n)["slot"] for n in "abcef"], [6, 7, 8, 9, 10])
        self.assertRaisesRegex(CaptureError, "full", self.out.open, "d")
        self.out._out[7]["window"].closed = True
        self.assertIsNone(self.out.feed(7))
        self.assertEqual(self.out.open("d")["slot"], 7)

    def test_minimized_stops_but_stays(self):
        self.out.open("a")
        self.assertTrue(self.wait(self.out.feed(6).latest))
        self.out._out[6]["window"].hidden = True
        self.assertTrue(self.wait(lambda: self.out.feed(6).latest() is None))
        self.out._out[6]["window"].hidden = False
        self.assertTrue(self.wait(self.out.feed(6).latest))

    def test_not_captured_when_nobody_looks(self):
        feed = Feed()
        backend = Backend(Window(("a", 1), "a", 6, None), feed)
        self.assertEqual(len(backend.monitors()), 1)
        feed.asked -= LOOKING + 1
        self.assertRaises(CaptureError, backend.monitors)

    def test_icons_only_for_known_programs(self):
        from splicesend.icons import Icons, code
        drawn = []
        paths = {code(r"C:\A\a.exe"): r"C:\A\a.exe"}
        icons = Icons(paths, find=lambda k: {"explorer": "x.exe"}.get(k), draw=lambda p: drawn.append(p) or b"png")
        self.assertEqual(icons.get(code(r"c:\a\A.EXE")), b"png")
        self.assertEqual(icons.get("explorer"), b"png")
        self.assertEqual(icons.get("explorer"), b"png")
        self.assertIsNone(icons.get("ableton"))         # not installed
        self.assertIsNone(icons.get(r"C:\Windows\notepad.exe"))
        self.assertEqual(drawn, [r"C:\A\a.exe", "x.exe"])

    def test_site_icon_is_fetched_once_and_retried_after_a_while(self):
        from splicesend import icons
        answers, asked = [None, b"png"], []
        made = icons.Icons({}, fetch=lambda k: asked.append(k) or answers.pop(0))
        self.assertIsNone(made.get("youtube"))
        self.assertIsNone(made.get("youtube"))
        self.assertEqual(asked, ["youtube"])
        made._sites["youtube"] = None, 0
        self.assertEqual([made.get("youtube"), made.get("youtube")], [b"png", b"png"])
        self.assertEqual(len(asked), 2)

    def test_names(self):
        self.assertEqual(short("notes.txt - Notepad"), "Notepad")
        self.assertEqual(short("Song \u2014 Mozilla Firefox"), "Mozilla Firefox")
        self.assertEqual(short("cats - YouTube - Google Chrome", "YouTube"), "YouTube")
        self.assertEqual(len(short("x" * 90)), 20)
        self.assertEqual(short("Play Chess Online - Chess.com - Brave", None, True), "Chess.com")
        self.assertEqual(short("(3) Inbox \u2014 Mozilla Firefox", None, True), "Inbox")
        self.assertEqual(short("Brave", None, True), "Brave")
        self.assertEqual(short("cats - YouTube - Brave", "YouTube", True), "YouTube")

    def test_routes(self):
        srv = phone.phone_server(Desk(), "me@example.com", 0, self.mouse, "https://my.pc")
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        import http.client

        def ask(path, body=None, **extra):
            c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
            h = {"Tailscale-User-Login": "me@example.com", "Origin": "https://my.pc", "X-Splice-Control": srv.token, **extra}
            c.request("GET" if body is None else "POST", path, body and json.dumps(body), h)
            r = c.getresponse()
            data = r.read()
            c.close()
            return r.status, data
        self.assertEqual(ask("/popout", dict(id="a"))[0], 403)   # off unless control was chosen
        self.assertEqual(ask("/frame/6")[0], 404)
        srv.popouts = self.out
        for path in ("/popout", "/popin", "/popouts"):
            self.assertEqual(ask(path, dict(id="a"), **{"X-Splice-Control": "x"})[0], 403)
            self.assertEqual(ask(path, dict(id="a"), Origin="https://bad.example")[0], 403)
            self.assertEqual(ask(path, dict(id="a"), **{"Tailscale-User-Login": "other@example.com"})[0], 403)
        self.assertEqual(json.loads(ask("/popout", dict(id="a"))[1]), dict(slot=6, label="a", near=1))
        self.assertEqual(ask("/frame/6", **{"Tailscale-User-Login": "other@example.com"})[0], 403)
        self.assertTrue(self.wait(lambda: ask("/frame/6")[1][:2] == b"\xff\xd8"))
        self.assertEqual(json.loads(ask("/popouts", dict(id=None))[1]), [dict(slot=6, label="a", near=1)])
        self.assertEqual(ask("/popout", dict(id=5))[0], 400)
        self.assertEqual(ask("/popin", dict(id="6"))[0], 400)
        for n in "bcef":
            ask("/popout", dict(id=n))
        self.assertEqual(ask("/popout", dict(id="d"))[0], 409)
        self.assertEqual(ask("/popin", dict(id=6)), (200, b"{}"))
        self.assertEqual(ask("/frame/6")[0], 404)


if __name__ == "__main__":
    unittest.main()
