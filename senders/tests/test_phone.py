import http.client
import threading
import unittest

import phone
from server import Desk


class PhoneLink(unittest.TestCase):
    def setUp(self):
        self.srv = phone.phone_server(Desk(), "me@example.com", 0)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def ask(self, path, method="GET", **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=5)
        c.request(method, path, headers={k.replace("_", "-"): v for k, v in headers.items()})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, body

    def test_only_the_owner(self):
        for path in ("/", "/lab", "/check", "/frame/0", "/hands/vision.js"):
            self.assertEqual(self.ask(path)[0], 403)
            self.assertEqual(self.ask(path, Tailscale_User_Login="other@example.com")[0], 403)
            self.assertEqual(self.ask(path, Tailscale_User_Login="me@example.com", Tailscale_Funnel_Request="?1")[0], 403)
            self.assertEqual(self.ask(path, Tailscale_User_Login="Me@example.com")[0], 200)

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

    def test_account(self):
        s = {"BackendState": "Running", "Self": {"UserID": 7, "DNSName": "pc.tail1.ts.net."},
             "User": {"7": {"LoginName": "me@example.com"}}}
        self.assertEqual(phone.account(s), ("me@example.com", "pc.tail1.ts.net"))
        with self.assertRaises(ValueError):
            phone.account({**s, "BackendState": "NeedsLogin"})


if __name__ == "__main__":
    unittest.main()
