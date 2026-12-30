from pathlib import Path
import http.client
import json
import threading
import time
import unittest

import phone
from server import Desk


class PhoneLink(unittest.TestCase):
    def setUp(self):
        self.srv = phone.phone_server(Desk(), "me@example.com", 0)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def ask(self, path, method="GET", body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=5)
        c.request(method, path, body, headers={k.replace("_", "-"): v for k, v in headers.items()})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, body

    def test_window_routes_require_control(self):
        from unittest.mock import Mock
        self.srv.origin = "https://my.pc"
        auth = dict(Tailscale_User_Login="me@example.com", Origin=self.srv.origin,
                    X_Splice_Control=self.srv.token)
        self.srv.apps = Mock()
        self.srv.apps.focus.return_value = 2
        self.srv.apps.listing.return_value = []
        self.srv.apps.preview.return_value = b"jpeg"
        for path in ("/apps", "/preview", "/focus", "/launch"):
            self.srv.mouse = None
            self.assertEqual(self.ask(path, "POST", "{}", **auth)[0], 403)
            self.srv.mouse = Mock()
            for key in auth:
                self.assertEqual(self.ask(path, "POST", "{}", **{**auth, key: "wrong"})[0], 403)
            self.assertEqual(self.ask(path, "POST", "{}", **auth, Tailscale_Funnel_Request="1")[0], 403)
            self.assertEqual(self.ask(path, "GET", **auth)[0], 404)
        self.assertFalse(self.srv.apps.mock_calls)
        self.assertEqual(self.ask("/apps", "POST", "{}", **auth), (200, b"[]"))
        self.assertEqual(self.ask("/preview", "POST", '{"id":"abc"}', **auth), (200, b"jpeg"))
        import hashlib
        tag = '"' + hashlib.sha256(b"jpeg").hexdigest() + '"'
        unchanged = json.dumps(dict(id="abc", tag=tag))
        self.assertEqual(self.ask("/preview", "POST", unchanged, **auth), (204, b""))
        self.assertEqual(self.ask("/focus", "POST", '{"id":"abc"}', **auth), (200, b'{"slot": 2}'))
        self.srv.mouse.release.assert_called_once()
        self.srv.mouse.act.assert_not_called()

    def test_a_picture_nobody_received_is_not_counted(self):
        from unittest.mock import patch
        self.srv.side = side = phone.SideFeed()
        side.publish(5, b"one")
        mine = dict(Tailscale_User_Login="me@example.com", X_Splice_Viewer="abcdef12", X_Five_Quality="full")
        with patch.object(phone.Phone, "reply", return_value=False):
            try:
                self.ask("/frame/5", **mine)
            except http.client.HTTPException:
                pass
        self.assertEqual(self.srv.sent, {})
        self.assertEqual(self.ask("/frame/5", **{**mine, "X_Splice_Viewer": "other123"})[0], 200)
        # The client can finish reading before flow() records the successful write.
        deadline = time.monotonic() + 1
        while 5 not in self.srv.sent and time.monotonic() < deadline:
            time.sleep(.005)
        self.assertEqual(self.srv.sent, {5: 1})

    def test_show_friends_opens_only_our_own_window(self):
        from unittest.mock import Mock, patch
        from splicesend.friends import Friends
        self.srv.origin = "https://my.pc"
        auth = dict(Tailscale_User_Login="me@example.com", Origin=self.srv.origin, X_Splice_Control=self.srv.token)
        self.srv.mouse, self.srv.log = Mock(admin=False), Mock()
        go = '{"open": true}'
        self.assertEqual(self.ask("/friends", "POST", go, **auth)[0], 403)
        run = Mock()
        run.return_value.poll.return_value = None
        self.srv.friends = Friends(find=lambda: "C:/edge.exe", run=run, home="H")
        for key in auth:
            self.assertEqual(self.ask("/friends", "POST", go, **{**auth, key: "wrong"})[0], 403)
        for body in ("{}", '{"open": false}', '{"open": true, "url": "http://x"}', '["open"]'):
            self.assertEqual(self.ask("/friends", "POST", body, **auth)[0], 400, body)
        run.assert_not_called()
        with patch("phone.is_admin", return_value=False):
            self.assertEqual(self.ask("/friends", "POST", go, **auth), (200, b'{"new": true}'))
            self.assertEqual(self.ask("/friends", "POST", go, **auth), (200, b'{"new": false}'))      # still open
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0][:3], ["C:/edge.exe", "--app=http://127.0.0.1:8768/", "--user-data-dir=H"])
            run.return_value.poll.return_value = 0                                                    # closed by hand
            self.assertEqual(self.ask("/friends", "POST", go, **auth), (200, b'{"new": true}'))
            self.srv.friends = Friends(find=lambda: None, run=run)
            self.assertEqual(self.ask("/friends", "POST", go, **auth)[0], 409)
        with patch("phone.is_admin", return_value=True):
            self.assertEqual(self.ask("/friends", "POST", go, **auth)[0], 403)

    def test_live_view_opens_once_when_asked(self):
        import tempfile
        from unittest.mock import Mock
        from splicesend.friends import Friends
        with tempfile.TemporaryDirectory() as d:
            run, note = Mock(), Path(d) / "once.txt"
            f = Friends(find=lambda: "e", run=run, home="H")
            self.assertFalse(f.show_if_asked(note))
            note.write_text("x")
            self.assertTrue(f.show_if_asked(note))
            self.assertFalse(note.exists() or f.show_if_asked(note))
            run.assert_called_once()

    def test_names_in_the_mixer(self):
        from splicesend.sound import program
        tree = {1: ("explorer", 0), 2: ("stremio-shell-ng", 1), 3: ("msedgewebview2", 2), 4: ("msedgewebview2", 3), 5: ("brave", 1),
                6: ("ableton live 12 suite", 1), 7: ("msedgewebview2", 99), 8: ("winamp", 1), 9: ("msedgewebview2", 9)}
        self.assertEqual([program(n, tree) for n in (3, 4, 5, 6, 7, 8, 9, 50)],
                         ["Stremio", "Stremio", "Brave", "Ableton Live", "Msedgewebview2", "Winamp", "Msedgewebview2", None])

    def test_the_mixer_counts_the_windows_of_each_program(self):
        """Two windows of one program are one row, a helper process counts for its program, and no path leaves the PC."""
        import threading
        from unittest.mock import MagicMock, Mock, patch
        from splicesend import sound
        tree = {1: ("explorer", 0), 5: ("chrome", 1), 6: ("chrome", 5), 7: ("spotify", 1), 8: ("stremio-shell-ng", 1), 9: ("msedgewebview2", 8)}
        com = MagicMock()
        com.__enter__.return_value = com
        com.number.return_value = 0

        def listing(owners):
            m = sound.Mixer.__new__(sound.Mixer)
            m._lock, m._codes, m._owners = threading.Lock(), {}, owners
            m._sessions = lambda com, processes: (None, {sound.program(n, processes): [1] for n in (6, 7, 9)}, {"Chrome"})
            with patch.object(sound, "_processes", return_value=tree), patch.object(sound, "_Com", return_value=com):
                return m.listing()["apps"]
        apps = listing(lambda: [5, 5, 8, 1])
        self.assertEqual([(a["name"], a["windows"]) for a in apps], [("Chrome", 2), ("Spotify", 0), ("Stremio", 1)])
        self.assertEqual({k for a in apps for k in a}, {"id", "name", "volume", "muted", "playing", "windows"})
        gone = Mock(side_effect=OSError)
        self.assertTrue(all("windows" not in a for a in listing(gone) + listing(None)))

    def test_sound_and_mixer_need_control_and_stop_with_the_page(self):
        import queue
        from unittest.mock import Mock
        self.srv.origin = "https://my.pc"
        auth = dict(Tailscale_User_Login="me@example.com", Origin=self.srv.origin, X_Splice_Control=self.srv.token)
        self.srv.mouse, self.srv.log = Mock(), Mock()
        play, get = '{"play": true}', '{"get": true}'
        self.assertEqual(self.ask("/sound", "POST", play, **auth)[0], 403)      # not offered on this PC
        self.srv.sound, self.srv.mixer = sound, mixer = Mock(), Mock()
        for path, body in (("/sound", play), ("/mixer", get)):
            for key in auth:
                self.assertEqual(self.ask(path, "POST", body, **{**auth, key: "wrong"})[0], 403)
            self.assertEqual(self.ask(path, "POST", body, **auth, Tailscale_Funnel_Request="1")[0], 403)
            self.assertEqual(self.ask(path, "GET", **auth)[0], 404)
            self.assertEqual(self.ask(path, "POST", "{}", **auth)[0], 400)
        for body in ('{"id": "a"}', '{"id": "a", "volume": 2}', '{"id": "a", "volume": -1}', '{"id": "a", "volume": true}',
                     '{"id": "a", "volume": NaN}', '{"id": "a", "muted": 1}', '{"id": 1, "volume": 1}', '{"id": "a", "volume": 1, "x": 1}', '[]'):
            self.assertEqual(self.ask("/mixer", "POST", body, **auth)[0], 400, body)
        self.assertFalse(sound.mock_calls + mixer.mock_calls)
        mixer.listing.return_value = {"pc": {}, "apps": []}
        self.assertEqual(self.ask("/mixer", "POST", get, **auth), (200, b'{"pc": {}, "apps": []}'))
        mixer.change.return_value = True
        self.assertEqual(self.ask("/mixer", "POST", '{"id": "a", "volume": 0.5}', **auth), (200, b"{}"))
        mixer.change.assert_called_once_with("a", .5, None)
        mixer.change.return_value = False
        self.assertEqual(self.ask("/mixer", "POST", '{"id": "a", "muted": true}', **auth)[0], 409)
        sound.open.return_value = q = queue.Queue()
        q.put((48000, b"\1\2\3\4"))
        q.put(None)                                                             # recording failed
        self.assertEqual(self.ask("/sound", "POST", play, **auth), (200, b"\4\0\0\0\x80\xbb\0\0\1\2\3\4"))
        sound.close.assert_called_once_with(q)
        sound.open.side_effect = phone.SoundError("no speakers")
        self.assertEqual(self.ask("/sound", "POST", play, **auth), (409, b'{"why": "no speakers"}'))

    def test_clipboard_only_on_request_and_never_logged(self):
        from unittest.mock import Mock
        self.srv.origin = "https://my.pc"
        auth = dict(Tailscale_User_Login="me@example.com", Origin=self.srv.origin, X_Splice_Control=self.srv.token)
        self.srv.mouse, self.srv.log = Mock(), Mock()
        get = '{"get": true}'
        self.assertEqual(self.ask("/clip", "POST", get, **auth)[0], 403)        # not offered on this PC
        self.srv.clip = clip = Mock()
        clip.read.return_value = "my secret"
        for key in auth:
            self.assertEqual(self.ask("/clip", "POST", get, **{**auth, key: "wrong"})[0], 403)
        self.assertEqual(self.ask("/clip", "POST", get, **auth, Tailscale_Funnel_Request="1")[0], 403)
        self.assertEqual(self.ask("/clip", "GET", **auth)[0], 404)
        self.srv.mouse = None
        self.assertEqual(self.ask("/clip", "POST", get, **auth)[0], 403)        # view only
        self.srv.mouse = Mock()
        long = "x" * (phone.LONGEST + 1)
        for body in ("{}", '{"get": false}', '{"text": ""}', '{"text": 1}', '{"text": "a", "id": 1}', json.dumps({"text": long})):
            self.assertEqual(self.ask("/clip", "POST", body, **auth)[0], 400)
        self.assertFalse(clip.mock_calls)
        self.assertEqual(self.ask("/clip", "POST", get, **auth), (200, b'{"text": "my secret"}'))
        self.assertEqual(self.ask("/clip", "POST", json.dumps({"text": "h\u00e9 \n" * 20000}), **auth), (200, b"{}"))
        clip.write.assert_called_once_with("h\u00e9 \n" * 20000)
        clip.read.side_effect = phone.ClipError("private")
        self.assertEqual(self.ask("/clip", "POST", get, **auth), (409, b'{"why": "private"}'))
        self.assertNotIn("secret", str(self.srv.log.mock_calls))

    def test_launch_is_fixed_and_pc_only(self):
        from unittest.mock import Mock, patch
        self.srv.origin = "https://my.pc"
        self.srv.apps = Mock()
        self.srv.apps.listing.return_value = []
        self.srv.mouse = Mock(admin=False)

        def launch(**payload):
            return self.ask("/launch", "POST", json.dumps(payload), Tailscale_User_Login="me@example.com",
                            Origin=self.srv.origin, X_Splice_Control=self.srv.token)[0]

        with patch("phone.is_admin", return_value=False), patch("splicesend.launch.open_local") as start:
            for device in ("linux", "iphone", "pc2"):
                self.assertEqual(launch(device=device, id="youtube"), 400)
            self.assertEqual(launch(device="pc", id="other.exe"), 400)
            self.assertEqual(launch(device="pc", id="browser", args="anything"), 400)
            self.srv.mouse.admin = True
            self.assertEqual(launch(device="pc", id="browser"), 403)
            self.srv.mouse.admin = False
            self.srv.apps.listing.return_value = [{"group": "browser"}]
            self.assertEqual(launch(device="pc", id="browser"), 202)
            start.assert_not_called()
            self.srv.apps.listing.return_value = []
            for key in ("youtube", "browser", "explorer", "ableton", "discord", "stremio"):
                start.reset_mock()
                for _ in range(2):
                    self.assertEqual(launch(device="pc", id=key), 202)
                start.assert_called_once_with(key)

    def test_only_the_owner(self):
        for path in ("/", "/lab", "/check", "/frame/0", "/hands/vision.js"):
            self.assertEqual(self.ask(path)[0], 403)
            self.assertEqual(self.ask(path, Tailscale_User_Login="other@example.com")[0], 403)
            self.assertEqual(self.ask(path, Tailscale_User_Login="me@example.com", Tailscale_Funnel_Request="?1")[0], 403)
            # The hand files are downloaded separately, so a fresh copy does not have them.
            absent = path.startswith("/hands/") and not (phone.ROOM / path[1:]).exists()
            self.assertEqual(self.ask(path, Tailscale_User_Login="Me@example.com")[0], 404 if absent else 200)

    def test_view_only(self):
        for path in ("/input", "/share/0"):
            self.assertEqual(self.ask(path, "POST", Tailscale_User_Login="me@example.com")[0], 403)
        self.assertEqual(self.ask("/sender", Tailscale_User_Login="me@example.com")[0], 404)

    def test_room(self):
        me = {"Tailscale_User_Login": "me@example.com"}
        self.assertIn(b"window.spliceLive=true", self.ask("/", **me)[1])
        for path in ("/hands/../../phone.py", "/hands/%2e%2e/index.html", "/hands/", "/hands/x"):
            self.assertEqual(self.ask(path, **me)[0], 404)

    def test_lab_skips_the_key_form(self):
        page = self.ask("/lab", Tailscale_User_Login="me@example.com")[1]
        self.assertIn(b"const remote=true", page)
        self.assertIn(b"unlock.requestSubmit()", page)

    def test_mouse_needs_everything(self):
        class Fake:
            log = []

            def act(self, *a):
                self.log.append(a)
                return True
        good = {"Tailscale_User_Login": "me@example.com", "Origin": "https://pc.tail1.ts.net",
                "X_Splice_Control": self.srv.token}
        body = b'{"slot":0,"kind":"click","x":0.5,"y":0.25}'
        self.assertIn(b"window.spliceControl=null", self.ask("/", **good)[1])
        self.assertEqual(self.ask("/mouse", "POST", body, **good)[0], 403)   # off unless chosen on the PC
        self.srv.mouse, self.srv.origin = Fake(), "https://pc.tail1.ts.net"
        self.assertIn(self.srv.token.encode(), self.ask("/", **good)[1])
        for bad in ({"Tailscale_User_Login": "other@example.com"}, {"Origin": "https://evil.example"},
                    {"X_Splice_Control": "x"}, {"Tailscale_Funnel_Request": "?1"}):
            self.assertEqual(self.ask("/mouse", "POST", body, **{**good, **bad})[0], 403)
        for wrong in (b"[]", b"{}", b"no", b'{"slot":"0","kind":"click","x":0,"y":0}', b"x" * 600):
            self.assertEqual(self.ask("/mouse", "POST", wrong, **good)[0], 400)
        self.assertEqual(Fake.log, [])
        self.assertEqual(self.ask("/mouse", "POST", body, **good)[0], 200)
        self.assertEqual(Fake.log, [(0, "click", .5, .25, 0, 0)])

    def test_click_log(self):
        import tempfile
        from pathlib import Path

        class Fake:
            answer = True

            def act(self, *a):
                if isinstance(self.answer, Exception):
                    raise self.answer
                return self.answer

            def where(self):
                return ""
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "log.txt"
            self.srv.mouse, self.srv.origin, self.srv.log = Fake(), "https://pc.tail1.ts.net", phone.ClickLog(path)
            good = {"Tailscale_User_Login": "me@example.com", "Origin": "https://pc.tail1.ts.net",
                    "X_Splice_Control": self.srv.token}
            body = b'{"slot":0,"kind":"click","x":0.5,"y":0.25}'
            for answer, code, word in ((True, 200, "done"), (False, 409, "NOT accepted"), ("admin", 409, "BLOCKED"),
                                       (OSError("boom"), 500, "boom")):
                Fake.answer = answer
                self.assertEqual(self.ask("/mouse", "POST", body, **good)[0], code)
                self.assertIn(word, path.read_text())
            code, said = self.ask("/mouse", "POST", body, **{**good, "Origin": "https://x"})
            self.assertEqual(code, 403)
            self.assertIn(b"another address", said)
            self.assertIn("https://x", path.read_text())
            self.assertNotIn(self.srv.token, path.read_text())
            self.srv.log._file.close()

    def test_side_screen_and_live_view(self):
        me = {"Tailscale_User_Login": "me@example.com"}
        self.assertEqual(self.ask("/frame/5", **me)[0], 404)
        side, mirror = phone.SideFeed(), phone.Mirror()
        self.srv.side, self.srv.mirror, self.srv.origin = side, mirror, "https://pc.tail1.ts.net"
        self.assertEqual(self.ask("/frame/5", **me)[0], 503)
        side.publish(5, b"jpeg")
        self.assertEqual(self.ask("/frame/5", **me), (200, b"jpeg"))
        self.assertEqual(self.ask("/frame/5")[0], 403)
        good = {**me, "Origin": self.srv.origin, "X_Splice_Mirror": self.srv.mirror_token}
        for bad in ({"X_Splice_Mirror": "x"}, {"Origin": "https://x"}, {"Tailscale_User_Login": "other@example.com"}):
            self.assertEqual(self.ask("/mirror", "POST", b"{}", **{**good, **bad})[0], 403)
        self.assertEqual(self.ask("/mirror", "POST", b"[]", **good)[0], 400)
        self.assertEqual(self.ask("/mirror", "POST", b'{"yaw":1}', **good), (200, json.dumps({"watching": False, "build": phone.build_of(phone.page_files(phone.ROOM))}).encode()))
        self.assertEqual(mirror.get(), b'{"yaw":1}')
        self.assertIn(b'"watching": true', self.ask("/mirror", "POST", b"{}", **good)[1])
        self.assertEqual(self.ask("/mirror", **me)[0], 404)   # only the PC's own window reads it

    def test_several_requests_at_once_each_get_a_new_picture(self):
        me = {"Tailscale_User_Login": "me@example.com"}
        self.srv.side = side = phone.SideFeed()
        side.publish(5, b"one")
        self.assertEqual(self.ask("/speed")[0], 403)
        self.assertEqual(self.ask("/speed", **me), (200, b"{}"))
        self.assertEqual(self.ask("/frame/5", X_Splice_Viewer="abcdef12", X_Five_Quality="full")[0], 403)
        mine = {**me, "X_Splice_Viewer": "abcdef12", "X_Five_Quality": "swift"}
        self.assertEqual(self.ask("/frame/5", **{**mine, "X_Splice_Viewer": "../../x"})[0], 400)
        self.assertEqual(self.ask("/frame/6", **mine)[0], 404)
        side.publish(5, b"one" * 1)
        mine["X_Five_Quality"] = "full"
        got = []
        asking = [threading.Thread(target=lambda: got.append(self.ask("/frame/5", **mine))) for _ in range(3)]
        for t in asking:
            t.start()
        time.sleep(.1)
        side.publish(5, b"two")
        for t in asking:
            t.join()
        self.assertIn((200, b"two"), got)
        self.assertLessEqual(len([g for g in got if g[1] == b"two"]), 1)          # never the same one twice
        self.assertEqual(self.ask("/frame/5", **mine)[0], 304)                    # nothing new
        self.assertEqual(self.ask("/frame/5", **{**mine, "X_Splice_Viewer": "other123"}), (200, b"two"))
        before = side.latest()[0]
        side.publish(5, side.latest()[1])
        self.assertEqual(side.latest()[0], before)                                # still the same picture

    def test_control_alone_allows_no_clipboard_sound_or_player(self):
        from unittest.mock import Mock
        self.srv.origin, self.srv.mouse = "https://my.pc", Mock()
        auth = dict(Tailscale_User_Login="me@example.com", Origin=self.srv.origin, X_Splice_Control=self.srv.token)
        for path in ("/clip", "/sound", "/mixer", "/music"):
            self.assertEqual(self.ask(path, "POST", '{"get":true}', **auth)[0], 403, path)
        page = self.ask("/", **auth)[1]
        self.assertIn(b"window.spliceClip=false", page)
        self.assertIn(b"window.spliceSound=false", page)
        self.assertIn(b"/* wrist-player */", page)      # still the empty place, so the player is not on the page
        self.srv.music = Mock()
        self.srv.music.request.return_value = {}
        self.assertNotIn(b"/* wrist-player */", self.ask("/", **auth)[1])
        self.assertEqual(self.ask("/music", "POST", '{"action":"state"}', **auth), (200, b"{}"))

    def test_link_makes_only_what_was_allowed(self):
        from contextlib import redirect_stdout
        from unittest.mock import Mock, patch
        import io
        for allow in ([], ["clipboard"], ["sound"], ["clipboard", "sound"]):
            srv = Mock()
            with patch.multiple(phone, find_tailscale=lambda: "ts", account=lambda s: ("me@example.com", "pc"),
                                phone_server=lambda *a, **k: srv, subprocess=Mock(run=Mock(return_value=Mock(stdout="{}"))),
                                ClickLog=Mock(), WindowsClipboard=Mock(), Listener=Mock(), Mixer=Mock(), Music=Mock()), \
                    redirect_stdout(io.StringIO()):
                srv.clip = srv.sound = srv.mixer = srv.music = None
                phone.phone_link(None, mouse=Mock(admin=False), allow=allow)
                self.assertEqual(phone.WindowsClipboard.called, "clipboard" in allow)
                for part in (phone.Listener, phone.Mixer, phone.Music):
                    self.assertEqual(part.called, "sound" in allow)
            self.assertEqual([srv.clip is not None, srv.sound is not None, srv.music is not None],
                             ["clipboard" in allow, "sound" in allow, "sound" in allow])

    def test_account(self):
        s = {"BackendState": "Running", "Self": {"UserID": 7, "DNSName": "pc.tail1.ts.net."},
             "User": {"7": {"LoginName": "me@example.com"}}}
        self.assertEqual(phone.account(s), ("me@example.com", "pc.tail1.ts.net"))
        with self.assertRaises(ValueError):
            phone.account({**s, "BackendState": "NeedsLogin"})


class Permission(unittest.TestCase):
    """The questions at the start, as on Windows, with nothing real behind them."""

    def start(self, saved, answers=(), argv=()):
        """(arguments the sharing part gets, what is remembered afterwards)."""
        import ctypes
        import io
        import tempfile
        from contextlib import redirect_stdout
        from unittest.mock import Mock, patch
        with tempfile.TemporaryDirectory() as d:
            note = Path(d) / "remembered.txt"
            if saved is not None:
                note.write_text(saved, encoding="utf-8")
            ran = Mock(return_value=0)
            with patch.multiple(phone, REMEMBER=note, unsupported_reason=lambda: None, ScreenBackend=Mock(
                    return_value=Mock(monitors=lambda: [])), keep_running=ran), patch.object(phone.sys, "platform", "win32"), \
                    patch.object(ctypes, "WinDLL", Mock(), create=True), patch.object(phone.sys, "stdin", Mock(isatty=lambda: True)), \
                    patch("builtins.input", Mock(side_effect=list(answers))), redirect_stdout(io.StringIO()):
                phone.share(list(argv))
            return ran.call_args[0], note.read_text(encoding="utf-8").split() if note.exists() else None

    def test_an_answer_saved_by_an_older_version_gives_the_mouse_only(self):
        self.assertEqual(self.start("control\n"), (("control", []), ["control"]))

    def test_extras_are_asked_and_remembered(self):
        both = ["--allow", "clipboard", "--allow", "sound"]
        self.assertEqual(self.start(None, ["control", ""]), (("control", []), None))
        self.assertEqual(self.start(None, ["control", "both"]), (("control", both), None))
        self.assertEqual(self.start(None, ["always", "sound"]), (("control", both[2:]), ["control", "sound"]))
        self.assertEqual(self.start("control clipboard sound\n"), (("control", both), ["control", "clipboard", "sound"]))
        self.assertEqual(self.start(None, ["share"]), (("share", []), None))

    def test_a_new_answer_takes_back_the_old_one(self):
        self.assertEqual(self.start("control clipboard sound", ["control", ""], ["--ask"]), (("control", []), None))
        self.assertEqual(self.start("control clipboard sound", ["share"], ["--ask"]), (("share", []), None))

    def test_unclear_answers_allow_nothing(self):
        for text in ("", "yes", "no sound", "clipboard please", "both no"):
            self.assertEqual(phone.extras(text), [], text)
        self.assertEqual(phone.extras("Sound, clipboard"), ["clipboard", "sound"])
        self.assertEqual(phone.remembered("share sound"), (False, ["sound"]))
        self.assertEqual(phone.remembered("control everything"), (True, []))


if __name__ == "__main__":
    unittest.main()
