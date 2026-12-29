import http.client
import io
import json
import os
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import phone
from fake_google import ACCESS, CLIENT, DEVICE, REFRESH, SECRET, Google, Lock
from helpers import wait
from server import Desk
from splicesend import youtube
from splicesend.youtube import VideoError, YouTube


class Base(unittest.TestCase):
    def setUp(self):
        self.google = Google()
        self.addCleanup(self.google.close)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.time = Path(folder.name), 1000.0
        self.lock = Lock()
        (self.folder / "client_secret_1.json").write_text(json.dumps({"installed": {"client_id": CLIENT, "client_secret": SECRET}}))
        self.yt = self.make()

    def make(self, **more):
        return YouTube(self.folder, **{"protect": self.lock, "clock": lambda: self.time, **more})

    def signed_in(self):
        self.yt._store(REFRESH, CLIENT)

    def until(self, state):
        self.assertTrue(wait(lambda: self.yt.state()["state"] == state), self.yt.state())

    def safe(self, *said):
        for secret in (SECRET, REFRESH, ACCESS, DEVICE):
            self.assertNotIn(secret, repr(said))


class SignIn(Base):
    def test_from_code_to_signed_in_and_out(self):
        self.google.poll = [(428, {"error": "authorization_pending"})] * 3
        self.assertEqual(self.yt.state(), {"state": "out", "why": None})
        first = self.yt.sign_in()
        self.assertEqual({k: first[k] for k in ("state", "code", "url")}, {"state": "pending", "code": "ABCD-EFGH", "url": "https://www.google.com/device"})
        self.assertEqual(self.yt.sign_in()["code"], "ABCD-EFGH")        # pressing twice gives the same code
        self.until("in")
        self.assertEqual(self.google.names(), ["code"] + ["token"] * 4)
        self.assertEqual(self.google.asked[0][1], {"client_id": CLIENT, "scope": "https://www.googleapis.com/auth/youtube.readonly"})
        kept = (self.folder / "youtube-signin.bin").read_bytes()
        self.assertTrue(kept.startswith(b"SEALED"))
        self.assertNotIn(REFRESH.encode(), kept)
        self.assertNotIn(ACCESS.encode(), self.lock.open(kept))         # that one is never written down
        self.assertEqual(self.make().state()["state"], "in")            # after a restart
        out = self.yt.sign_out()
        self.assertEqual(out, {"state": "out", "why": None})
        self.assertEqual(self.google.asked[-1], ("revoke", {"token": REFRESH}))
        self.assertEqual([p.name for p in self.folder.iterdir()], ["client_secret_1.json"])
        self.safe(first, out)

    def test_slow_down(self):
        waits = []
        self.google.poll = [(403, {"error": "slow_down"}), (428, {"error": "authorization_pending"})]
        with patch.object(youtube, "time", SimpleNamespace(sleep=waits.append, monotonic=time.monotonic)):
            self.yt.sign_in()
            self.assertTrue(wait(lambda: len(waits) == 3))
            self.until("in")
        self.assertEqual([round(w, 2) for w in waits], [.02, .04, .04])

    def test_denied(self):
        self.google.poll = [(403, {"error": "access_denied", "error_description": REFRESH})]
        self.yt.sign_in()
        self.until("out")
        self.assertIn("said no", self.yt.state()["why"])
        self.safe(self.yt.state())

    def test_the_code_runs_out(self):
        self.google.poll = [(428, {"error": "authorization_pending"})] * 1000
        self.yt.sign_in()
        self.time += 1801
        self.until("out")
        self.assertIn("ran out", self.yt.state()["why"])
        self.google.poll = [(400, {"error": "expired_token"})]
        self.yt.sign_in()
        self.until("out")

    def test_given_up_while_google_says_yes(self):
        self.yt.sign_in()
        with patch.object(youtube, "fetch", side_effect=lambda *a: self.yt.cancel() and (200, {"refresh_token": REFRESH, "access_token": ACCESS, "scope": youtube.SCOPE})
                          if a[0] == "token" else handed.append(a) or (200, {})):
            handed = []
            self.assertTrue(wait(lambda: handed))
        self.assertEqual(handed, [("revoke", {"token": REFRESH})])
        self.assertEqual(self.yt.state()["state"], "out")
        self.assertFalse((self.folder / "youtube-signin.bin").exists())

    def test_without_the_scope_it_is_handed_back(self):
        self.google.poll = [(200, {"access_token": ACCESS, "refresh_token": REFRESH, "scope": "openid"})]
        self.yt.sign_in()
        self.assertTrue(wait(lambda: "revoke" in self.google.names()))
        self.assertEqual(self.yt.state()["state"], "out")

    def test_only_googles_page_is_ever_shown(self):
        self.google.code[1]["verification_url"] = "https://evil.example/device"
        self.google.poll = [(428, {"error": "authorization_pending"})] * 1000
        self.assertEqual(self.yt.sign_in()["url"], "https://www.google.com/device")
        self.yt.cancel()

    def test_not_set_up(self):
        for text in (None, "{", "[]", '{"installed": {}}', json.dumps({"installed": {"client_id": "x@evil.example", "client_secret": SECRET}})):
            with self.subTest(text):
                file = self.folder / "client_secret_1.json"
                file.unlink(missing_ok=True) if text is None else file.write_text(text)
                self.assertEqual(self.yt.state()["state"], "unset")
                self.assertRaises(VideoError, self.yt.sign_in)
        self.assertEqual(self.make(protect=None).state()["state"], "unset")     # no way to keep it safely, so never kept
        self.assertEqual(self.google.asked, [])

    def test_a_wrong_client(self):
        self.google.code = 401, {"error": "invalid_client"}
        with self.assertRaisesRegex(VideoError, "TVs and Limited Input"):
            self.yt.sign_in()

    def test_storing_fails(self):
        self.lock.seal = Mock(side_effect=OSError(REFRESH))
        self.yt.sign_in()
        self.assertTrue(wait(lambda: "revoke" in self.google.names()))
        self.assertIn("safely", self.yt.state()["why"])
        self.assertEqual([p.name for p in self.folder.iterdir()], ["client_secret_1.json"])

    def test_another_account_or_client_cannot_use_it(self):
        self.signed_in()
        file = self.folder / "youtube-signin.bin"
        good = file.read_bytes()
        file.write_bytes(b"something else")
        self.assertEqual(self.yt.state()["state"], "out")
        file.write_bytes(good)
        self.assertEqual(self.yt.state()["state"], "in")
        (self.folder / "client_secret_1.json").write_text(json.dumps({"installed": {"client_id": "9-other.apps.googleusercontent.com", "client_secret": SECRET}}))
        self.assertEqual(self.yt.state()["state"], "out")

    def test_sign_out_without_an_answer_still_forgets(self):
        self.signed_in()
        self.google.revoke = 500
        out = self.yt.sign_out()
        self.assertEqual(out["state"], "out")
        self.assertIn("did not confirm", out["why"])


class Claim(Base):
    """Taking Google's file from Downloads, with a temporary folder in its place."""

    def setUp(self):
        super().setUp()
        self.good = (self.folder / "client_secret_1.json").read_bytes()
        (self.folder / "client_secret_1.json").unlink()
        self.down = self.folder / "Downloads"
        self.down.mkdir()
        self.yt = self.make(downloads=lambda: self.down)
        self.target = self.folder / "client_secret.json"

    def put(self, name, data=None, age=0):
        file = self.down / name
        file.write_bytes(self.good if data is None else data)
        os.utime(file, (10**9 - age, 10**9 - age))
        return file

    def test_moves_the_newest_good_one(self):
        other = self.good.replace(SECRET.encode(), b"GOCSPX-an-older-secret")
        old = self.put("client_secret_old.json", other, 50)
        good = self.put("client_secret_9-x.apps.googleusercontent.com.json", age=20)
        bad = [self.put("client_secret_bad.json", b"{}"), self.put("client_secret_big.json", self.good + b" " * 10_000),
               self.put("something else.json"), self.put("client_secret.txt")]
        said = io.StringIO()
        with redirect_stdout(said), redirect_stderr(said):
            self.assertEqual(self.yt.state(), {"state": "unset", "why": None, "claim": True})
            self.assertTrue(good.exists())          # looking happens only when asked
            self.assertEqual(self.yt.answer({"do": "claim"}), {"found": True})
        self.assertEqual(said.getvalue(), "")
        self.assertEqual(self.target.read_bytes(), self.good)
        self.assertFalse(good.exists())
        self.assertTrue(old.exists() and all(b.exists() for b in bad))
        self.assertEqual(self.yt.state(), {"state": "out", "why": None})

    def test_not_there(self):
        self.assertEqual(self.yt.claim(), {"found": False})
        deep = self.down / "more"
        deep.mkdir()
        (deep / "client_secret_1.json").write_bytes(self.good)      # top level only
        (self.down / "client_secret_folder.json").mkdir()
        self.assertEqual(self.yt.claim(), {"found": False})
        for place in (None, self.folder / "nowhere"):
            self.assertEqual(self.make(downloads=lambda place=place: place).claim(), {"found": False})
        self.assertEqual(self.make(downloads=Mock(side_effect=OSError("x"))).claim(), {"found": False})
        self.assertFalse(self.target.exists())

    def test_no_links(self):
        real = self.folder / "real.json"
        real.write_bytes(self.good)
        (self.down / "client_secret_1.json").symlink_to(real)
        self.assertEqual(self.yt.claim(), {"found": False})
        (self.down / "client_secret_1.json").unlink()
        self.put("client_secret_2.json")
        link = self.folder / "Linked"
        link.symlink_to(self.down, target_is_directory=True)
        self.assertEqual(self.make(downloads=lambda: link).claim(), {"found": False})
        for tag, fine in ((0xA0000003, False), (0xA000000C, False), (0x9000001A, True), (0, True)):    # junction, link, OneDrive, none
            self.assertEqual(youtube._own(SimpleNamespace(st_mode=0o100644, st_reparse_tag=tag)), fine)

    def test_never_over_another(self):
        self.put("client_secret_1.json")
        for name in ("client_secret.json", "client_secret_mine.json"):
            mine = self.folder / name
            mine.write_bytes(b"mine")
            self.assertNotIn("claim", self.yt.state())
            self.assertRaises(VideoError, self.yt.claim)
            self.assertEqual(mine.read_bytes(), b"mine")
            mine.unlink()
        with patch.object(Path, "glob", return_value=iter(())):     # one that appears at the last moment
            self.target.write_bytes(b"mine")
            self.assertRaises(VideoError, self.yt.claim)
        self.assertEqual(self.target.read_bytes(), b"mine")
        self.assertTrue((self.down / "client_secret_1.json").exists())

    def test_the_old_one_cannot_be_removed(self):
        file = self.put("client_secret_private-name.json")
        said = io.StringIO()
        with redirect_stdout(said), patch.object(youtube.os, "unlink", side_effect=PermissionError(str(file))):
            self.assertEqual(self.yt.claim(), {"found": True})
        self.assertNotIn("private-name", said.getvalue())
        self.assertIn("could not be removed", said.getvalue())


class Lists(Base):
    def setUp(self):
        super().setUp()
        self.signed_in()

    def test_the_sign_in_ran_out(self):
        self.google.refresh = [(400, {"error": "invalid_grant", "error_description": REFRESH})]
        with self.assertRaisesRegex(VideoError, "7 days"):
            self.yt.new()
        self.assertEqual(self.yt.state()["state"], "out")
        self.assertIn("7 days", self.yt.state()["why"])
        self.assertFalse((self.folder / "youtube-signin.bin").exists())
        self.safe(self.yt.state())

    def test_no_connection_keeps_the_sign_in(self):
        self.google.refresh = [(503, {})]
        with self.assertRaises(VideoError):
            self.yt.new()
        self.assertEqual(self.yt.state()["state"], "in")
        with patch.object(youtube._web, "open", side_effect=OSError(f"no way to {REFRESH}")), self.assertRaises(VideoError) as x:
            self.yt.new()
        self.safe(str(x.exception), x.exception.__cause__)

    def test_new_videos_without_searching(self):
        found = self.yt.new()["items"]
        self.assertEqual(len(found), 12)
        self.assertEqual(found[0], {"id": "vid30aaaaaa", "title": "Video 0 of channel 3", "from": "Channel 3", "pic": "https://i.ytimg.com/vi/x/mqdefault.jpg"})
        names = self.google.names()
        self.assertNotIn("search", names)
        self.assertEqual((names.count("token"), names.count("subscriptions"), names.count("channels"), names.count("playlistItems")), (1, 1, 1, 4))
        self.yt.new()
        self.assertEqual(len(self.google.names()), len(names))          # kept for half an hour
        self.time += 1801
        self.yt.new()
        self.assertGreater(len(self.google.names()), len(names))

    def test_an_old_access_token_is_replaced_once(self):
        self.yt.saved()
        self.google.old.add(self.yt._access[0])
        self.assertEqual(len(self.yt.playlist("PLinvented1")["items"]), 3)
        self.assertEqual(self.google.names().count("token"), 2)

    def test_search_only_when_asked_and_kept(self):
        found = self.yt.search("  Night   drive ")["items"]
        self.assertEqual((found[0]["title"], found[0]["from"]), ("Tom & <b>Night drive</b> 0", "A 'channel'"))
        self.yt.search("night DRIVE")
        self.assertEqual(self.google.names().count("search"), 1)
        for bad in ("", " ", "x" * 81, "a\nb", 5, None):
            self.assertRaises(ValueError, self.yt.search, bad)

    def test_saved(self):
        self.assertEqual([(p["list"], p["from"]) for p in self.yt.saved()["items"]], [("PLinvented1", "7 videos"), ("PLinvented2", "1 video")])
        for bad in ("../x", "a&b=c", "", None, "x" * 65):
            self.assertRaises(ValueError, self.yt.playlist, bad)

    def test_what_google_refuses(self):
        for name, reason, said in (("search", "quotaExceeded", "searches"), ("search", "accessNotConfigured", "Turn on"), ("search", REFRESH, "did not answer")):
            self.google.api = {name: (403, {"error": {"message": REFRESH, "errors": [{"reason": reason}]}})}
            with self.assertRaisesRegex(VideoError, said) as x:
                self.yt.search("anything")
            self.safe(str(x.exception))

    def test_strange_answers(self):
        for body in (b"", b"not json", [], {"items": 5}, {"items": [None, 5, {}, {"id": {"videoId": "<script>"}}]},
                     {"items": [{"id": {"videoId": "aaaaaaaaaaa"}, "snippet": {"title": 5, "thumbnails": {"medium": {"url": "http://evil.example/x.jpg"}}}}]}):
            self.google.api = {"search": (200, body)}
            self.time += 4000
            for item in self.yt.search("x")["items"]:
                self.assertEqual(item, {"id": "aaaaaaaaaaa", "title": "5" if item["title"] == "5" else "Untitled", "from": "", "pic": None})

    def test_too_much_or_another_address(self):
        self.google.api = {"search": (200, b" " * (youtube.BIGGEST + 1))}
        self.assertRaises(VideoError, self.yt.search, "big")
        with patch.dict(youtube.ADDRESS), patch.object(youtube, "BIGGEST", 10):
            self.assertRaises(VideoError, self.yt.saved)

        def moved(h, *a):
            h.send_response(302)
            h.send_header("Location", youtube.ADDRESS["revoke"])
            h.send_header("Content-Length", "0")
            h.end_headers()
        self.google.srv.RequestHandlerClass.do_GET = moved
        self.assertRaises(VideoError, self.yt.search, "moved")
        self.assertNotIn("revoke", self.google.names())


class Routes(Base):
    def setUp(self):
        super().setUp()
        self.srv = phone.phone_server(Desk(), "me@example.com", 0)
        self.srv.origin, self.srv.mouse, self.srv.youtube, self.srv.log = "https://my.pc", Mock(), self.yt, Mock()
        self.other = phone.player_server("me@example.com", self.srv.origin, 0)
        for s in (self.srv, self.other):
            threading.Thread(target=s.serve_forever, args=(.05,), daemon=True).start()
            self.addCleanup(s.server_close)
            self.addCleanup(s.shutdown)
        self.auth = dict(Tailscale_User_Login="me@example.com", Origin="https://my.pc", X_Splice_Control=self.srv.token)

    def ask(self, path, method="POST", body=None, srv=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", (srv or self.srv).server_address[1], timeout=5)
        c.request(method, path, body, headers={k.replace("_", "-"): v for k, v in headers.items()})
        r = c.getresponse()
        body = r.read()
        c.close()
        self.headers = dict(r.getheaders())
        return r.status, body

    def test_the_same_checks_as_launch(self):
        state = '{"do": "state"}'
        self.yt.claim = Mock()
        for key in self.auth:
            self.assertEqual(self.ask("/youtube", body=state, **{**self.auth, key: "wrong"})[0], 403)
            self.assertEqual(self.ask("/youtube", body='{"do": "claim"}', **{**self.auth, key: "wrong"})[0], 403)
            self.assertEqual(self.ask("/youtube", body=state, **{k: v for k, v in self.auth.items() if k != key})[0], 403)
        self.assertEqual(self.ask("/youtube", body=state, **self.auth, Tailscale_Funnel_Request="1")[0], 403)
        self.assertEqual(self.ask("/youtube", "GET", **self.auth)[0], 404)
        self.srv.mouse = None
        self.assertEqual(self.ask("/youtube", body=state, **self.auth)[0], 403)      # view only
        self.srv.mouse, self.srv.youtube = Mock(), None
        self.assertEqual(self.ask("/youtube", body=state, **self.auth)[0], 403)
        self.srv.youtube = self.yt
        self.assertEqual(self.google.asked, [])
        self.yt.claim.assert_not_called()
        self.assertEqual(self.ask("/youtube", body=state, **self.auth), (200, b'{"state": "out", "why": null}'))

    def test_only_these_questions(self):
        self.signed_in()
        for body in ("[]", "{}", "5", "x", '{"do": "url"}', '{"do": 1}', '{"do": "state", "url": "https://evil.example"}', '{"do": "list"}',
                     '{"do": "list", "id": "../../x"}', '{"do": "search", "text": ""}', '{"do": "new", "id": "x"}', '{"do": "_token"}', '{"do": "claim", "id": "x"}', '{"do": "claim", "path": "C:/x"}',
                     json.dumps({"do": "search", "text": "x" * 600})):
            self.assertEqual(self.ask("/youtube", body=body, **self.auth)[0], 400, body)
        self.assertEqual(self.google.asked, [])

    def test_nothing_secret_leaves(self):
        said = io.StringIO()
        with redirect_stdout(said), redirect_stderr(said):
            answers = [self.ask("/youtube", body='{"do": "signin"}', **self.auth)]
            self.until("in")
            answers += [self.ask("/youtube", body=json.dumps(b), **self.auth) for b in (
                {"do": "state"}, {"do": "new"}, {"do": "saved"}, {"do": "list", "id": "PLinvented1"}, {"do": "search", "text": "private words"})]
            self.assertEqual({a[0] for a in answers}, {200})
            self.google.api = {"search": (500, {"error": REFRESH})}
            answers.append(self.ask("/youtube", body='{"do": "search", "text": "private thing"}', **self.auth))
            self.assertEqual(answers[-1][0], 409)
            self.yt.saved = Mock(side_effect=RuntimeError(REFRESH))
            answers.append(self.ask("/youtube", body='{"do": "saved"}', **self.auth))
            self.assertEqual(answers[-1][0], 500)
        self.safe(answers, said.getvalue(), self.srv.log.mock_calls)
        self.assertNotIn("private", repr(self.srv.log.mock_calls) + said.getvalue())

    def test_page_files(self):
        me = dict(Tailscale_User_Login="me@example.com")
        for path in ("/youtube.js", "/youtube.css"):
            self.assertEqual(self.ask(path, "GET")[0], 403)
            self.assertEqual(self.ask(path, "GET", **me)[0], 200)
        self.assertIn(b"window.splicePlayer=null;", self.ask("/", "GET", **me)[1])
        self.srv.player_address = lambda: "https://my.pc:8447"
        self.assertIn(b'window.splicePlayer="https://my.pc:8447";', self.ask("/", "GET", **me)[1])
        for path in ("/player.html", "/player.js", "/client_secret_1.json", "/youtube-signin.bin"):
            self.assertEqual(self.ask(path, "GET", **me)[0], 404)

    def test_the_player_page_is_all_its_address_has(self):
        me = dict(Tailscale_User_Login="me@example.com")
        self.assertEqual(self.ask("/", "GET", srv=self.other)[0], 403)
        self.assertEqual(self.ask("/", "GET", srv=self.other, Tailscale_User_Login="you@example.com")[0], 403)
        self.assertEqual(self.ask("/", "GET", srv=self.other, **me, Tailscale_Funnel_Request="1")[0], 403)
        status, page = self.ask("/", "GET", srv=self.other, **me)
        self.assertEqual(status, 200)
        self.assertIn(b'data-page="https://my.pc"', page)
        self.assertNotIn(self.srv.token.encode(), page)
        self.assertEqual(self.headers["Referrer-Policy"], "strict-origin-when-cross-origin")      # YouTube asks for one
        self.assertIn("frame-ancestors https://my.pc", self.headers["Content-Security-Policy"])
        self.assertEqual(self.ask("/player.js", "GET", srv=self.other, **me)[0], 200)
        for path in ("/youtube.js", "/speed", "/frame/0", "/index.html", "/check", "/lab"):
            self.assertEqual(self.ask(path, "GET", srv=self.other, **me)[0], 404)
        for path in ("/youtube", "/mouse", "/launch", "/clip"):
            self.assertEqual(self.ask(path, body="{}", srv=self.other, **self.auth)[0], 403)

    def test_the_second_address_starts_and_stops_with_the_first(self):
        first, second = Mock(), Mock()
        second.poll.return_value = None
        with patch.object(phone, "player_server"), patch.object(phone.subprocess, "Popen", return_value=second) as run:
            first.player = phone.player_link("tailscale", self.srv, "me@example.com", "my.pc")
        self.assertEqual(run.call_args.args[0], ["tailscale", "serve", "--https=8447", "8769"])
        self.assertEqual(self.srv.player_address(), "https://my.pc:8447")
        second.poll.return_value = 1        # it ended, so the page is told there is no player
        self.assertIsNone(self.srv.player_address())
        phone.end_link(first)
        first.terminate.assert_called_once()
        second.terminate.assert_called_once()


if __name__ == "__main__":
    unittest.main()
