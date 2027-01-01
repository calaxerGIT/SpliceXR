import unittest
from unittest.mock import Mock

from splicesend.installed import Installed, program

LIST = [("Zed", r"{6D809377-6AF0-444B-8957-A3773F02200E}\Zed\zed.exe"), ("calculator", "Microsoft.Calc_8we!App"),
        ("Uninstall Zed", r"C:\x\un.exe"), ("Zed on the web", "https://zed.example"), ("Manual", r"C:\x\help.chm"),
        ("Steam", r"C:\Steam\steam.exe"), ("Steam again", r"c:\steam\STEAM.exe"), ("", "x")]


class InstalledTest(unittest.TestCase):
    def setUp(self):
        self.now, self.start = [0], Mock()
        self.apps = Installed(read=lambda: LIST, start=self.start, pins=lambda: [], clock=lambda: self.now[0])

    def test_list_hides_paths_and_things_that_are_not_apps(self):
        self.assertEqual(self.apps.listing()["apps"], [])
        self.apps.refresh()
        got = self.apps.listing()
        self.assertEqual([a["name"] for a in got["apps"]], ["calculator", "Steam", "Zed"])
        self.assertNotIn("\\", repr(got))
        self.assertNotIn("Microsoft", repr(got))
        self.assertIn(r"C:\Steam\steam.exe", self.apps.paths.values())

    def test_opens_only_what_is_listed(self):
        self.apps.refresh()
        key = self.apps.listing()["apps"][0]["id"]
        for bad in ("calc", r"C:\Windows\x.exe", "app:0000000000000000"):
            with self.assertRaises(KeyError):
                self.apps.open(bad)
        self.apps.open(key)
        self.apps.open(key)
        self.start.assert_called_once_with("Microsoft.Calc_8we!App")
        self.now[0] = 9
        self.apps.open(key)
        self.assertEqual(self.start.call_count, 2)

    def test_taskbar_comes_first_without_doubles(self):
        lnk = r"C:\Users\me\TaskBar\My Tool.lnk"
        self.apps._pins = lambda: [("My Tool", lnk, r"D:\tools\mine.exe"), ("steam", r"C:\Users\me\TaskBar\steam.lnk", None)]
        self.apps.refresh()
        got = self.apps.listing()["apps"]
        self.assertEqual([(a["name"], a.get("pinned", False)) for a in got],
                         [("My Tool", True), ("Steam", True), ("calculator", False), ("Zed", False)])
        self.assertNotIn("\\", repr(got))
        self.assertIsNotNone(got[0]["icon"])
        self.apps.open(got[0]["id"])
        self.start.assert_called_once_with(lnk)
        self.apps._pins = Mock(side_effect=OSError)
        self.apps.refresh()
        self.assertEqual(len(self.apps.listing()["apps"]), 3)

    def test_program(self):
        env = {"ProgramW6432": r"C:\Program Files", "WINDIR": r"C:\Windows"}
        self.assertEqual(program(LIST[0][1], env), r"C:\Program Files\Zed\zed.exe")
        self.assertEqual(program(r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\cmd.exe", env), r"C:\Windows\System32\cmd.exe")
        self.assertIsNone(program("Microsoft.Calc_8we!App", env))
        self.assertIsNone(program(r"{7C5A40EF-A0FB-4BFC-874A-C0F2E0B9FA8E}\a.exe", env))

    def test_a_failed_read_keeps_the_old_list(self):
        self.apps.refresh()
        self.apps._read = Mock(side_effect=OSError)
        self.apps.refresh()
        self.assertTrue(self.apps.listing()["failed"])
        self.assertEqual(len(self.apps.listing()["apps"]), 3)

    def test_phone_route(self):
        import http.client
        import json
        import threading
        import phone
        from server import Desk
        srv = phone.phone_server(Desk(), "me@example.com", 0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        srv.origin, srv.mouse, srv.apps = "https://my.pc", Mock(admin=False), Mock()
        auth = {"Tailscale-User-Login": "me@example.com", "Origin": srv.origin, "X-Splice-Control": srv.token}

        def ask(path, e, **more):
            c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
            c.request("POST", path, json.dumps(e), {**auth, **more})
            r = c.getresponse()
            body = r.read()
            c.close()
            return r.status, body
        self.assertEqual(ask("/installed", {})[0], 403)
        srv.installed = self.apps
        self.apps.refresh()
        for k in auth:
            self.assertEqual(ask("/installed", {}, **{k: "wrong"})[0], 403)
        key = json.loads(ask("/installed", {})[1])["apps"][0]["id"]
        self.assertEqual(ask("/launch", {"device": "pc", "id": "app:0000000000000000"})[0], 409)
        self.assertEqual(ask("/launch", {"device": "pc", "id": key, "args": "x"})[0], 400)
        self.assertEqual(ask("/launch", {"device": "pc", "id": key})[0], 202)
        self.start.assert_called_once()
        srv.mouse.admin = True
        self.assertEqual(ask("/launch", {"device": "pc", "id": key})[0], 403)


if __name__ == "__main__":
    unittest.main()
