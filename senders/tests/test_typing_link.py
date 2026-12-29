import http.client
import json
import threading
import unittest
from unittest.mock import Mock, patch

import phone
from server import Desk
from splicesend.typing_link import Typing, ask, Target


class Link(unittest.TestCase):
    def setUp(self):
        self.srv = srv = phone.phone_server(Desk(), "owner", 0, Mock(admin=False), "https://test.invalid")
        srv.apps = Mock()
        srv.apps.resolve.return_value = (42, {"title": "Editor"})
        self.headers = {"Origin": srv.origin, "Tailscale-User-Login": srv.login,
                        "X-Splice-Control": srv.token, "Content-Type": "application/json"}
        self.target = Mock()
        self.target.send.return_value = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)

    def post(self, body, path="/type", headers=None, duplicate=None):
        c = http.client.HTTPConnection(*self.srv.server_address, timeout=3)
        self.addCleanup(c.close)
        raw = body if isinstance(body, str) else json.dumps(body)
        c.putrequest("POST", path)
        for key, value in (headers or self.headers).items():
            c.putheader(key, value)
            if key == duplicate:
                c.putheader(key, value)
        c.putheader("Content-Length", str(len(raw)))
        c.endheaders(raw.encode())
        response = c.getresponse()
        self.assertEqual(response.getheader("Cache-Control"), "no-store")
        return response.status, response.read()

    def test_access(self):
        self.assertEqual(self.post({})[0], 403)
        self.srv.typing = Typing(self.target)
        for key in self.headers:
            if key != "Content-Type":
                self.assertEqual(self.post({}, headers={**self.headers, key: "wrong"})[0], 403)
                self.assertEqual(self.post({}, duplicate=key)[0], 403)
        self.assertEqual(self.post({}, headers={**self.headers, "Tailscale-Funnel-Request": "1"})[0], 403)
        self.srv.mouse.admin = True
        self.assertEqual(self.post({})[0], 403)
        self.target.send.assert_not_called()

    def test_target(self):
        self.srv.typing = Typing(self.target)
        token = json.loads(self.post({}, "/typing-target")[1])["target"]
        self.assertIsInstance(token, str)
        self.assertEqual(self.post(dict(target=42, key="Enter"))[0], 409)
        self.assertEqual(self.post(dict(target=token, text="x" * 1000))[0], 200)
        self.assertEqual(self.post(dict(target=token, key="Tab"))[0], 200)
        self.target.send.assert_called_with(42, [0], 9)
        self.target.send.reset_mock()
        self.target.valid.return_value = False
        self.assertEqual(self.post(dict(target=token, key="Tab"))[0], 409)
        self.target.valid.return_value = True
        self.assertEqual(self.post(dict(target=token, key="Tab"))[0], 409)
        self.target.send.assert_not_called()

    def test_limits(self):
        self.srv.typing = Typing(self.target)
        token = json.loads(self.post({}, "/typing-target")[1])["target"]
        self.assertEqual(self.post(" " * 32769)[0], 400)
        self.assertEqual(self.post(" " * 513, "/mouse")[0], 400)
        self.assertEqual(self.post('{"text":"x","text":"y"}')[0], 400)
        self.assertEqual(self.post(dict(target=token, text="x", key="Tab"))[0], 400)
        with patch("splicesend.typing_link.time.monotonic", return_value=1):
            self.srv.typing.recent.clear()
            for _ in range(10):
                self.assertEqual(self.post({}, "/typing-target")[0], 200)
            self.assertEqual(self.post({}, "/typing-target")[0], 429)
        self.target.send.assert_not_called()

    def test_stale_process_and_private_errors(self):
        self.srv.typing = Typing(self.target)
        self.srv.log = Mock()
        token = json.loads(self.post({}, "/typing-target")[1])["target"]
        secret = "synthetic-draft"
        self.srv.apps.resolve.side_effect = ValueError(secret)
        status, body = self.post(dict(target=token, text=secret))
        self.assertEqual(status, 409)
        self.assertNotIn(secret.encode(), body)
        self.srv.log.note.assert_not_called()
        self.target.send.assert_not_called()

    def test_recycled(self):
        target = Target.__new__(Target)
        target._user = Mock()
        target.window, target.mark, target.name = 42, 5, "test"
        target._user.GetForegroundWindow.return_value = 42
        target._user.GetPropW.return_value = None
        self.assertFalse(target.valid(42))

    def test_prompt(self):
        with patch("sys.stdin.isatty", return_value=True), patch("builtins.input", side_effect=["", "control", "typing"]):
            self.assertFalse(ask())
            self.assertFalse(ask())
            self.assertTrue(ask())

    def test_unanswered_prompt_does_not_block_link_or_grant_access(self):
        waiting, release, stop = threading.Event(), threading.Event(), threading.Event()

        def answer():
            waiting.set()
            return release.wait(3)

        with patch("phone.is_admin", return_value=False), patch("phone.typing_link.ask", answer), \
                patch("phone.typing_link.Typing", return_value=Typing(self.target)):
            phone.offer_typing(self.srv, stop)
            self.assertTrue(waiting.wait(1))
            self.assertIsNone(self.srv.typing)
            self.assertEqual(self.post({})[0], 403)
            client = http.client.HTTPConnection(*self.srv.server_address, timeout=2)
            client.request("GET", "/", headers={"Tailscale-User-Login": "owner"})
            self.assertNotIn(b"window.spliceTyping =", client.getresponse().read())
            client.close()
            release.set()
            for _ in range(100):
                if self.srv.typing:
                    break
                threading.Event().wait(.01)
            self.assertIsNotNone(self.srv.typing)
            with phone.phone_server(Desk(), "owner", 0, Mock(admin=False)) as fresh:
                self.assertIsNone(fresh.typing)
