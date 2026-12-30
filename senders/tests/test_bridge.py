"""The Halo bridge script is served like the tracking module, and the page does not load it by itself."""
import http.client

from test_halo import Routes as Server
from phone import ROOM


class Bridge(Server):
    def get(self, path, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=5)
        self.addCleanup(c.close)
        c.request("GET", path, headers=headers)
        r = c.getresponse()
        return r.status, r.headers["Content-Type"], r.read()

    def test_served_to_the_owner_only(self):
        me = {"Tailscale-User-Login": "me@example.com"}
        self.assertEqual(self.get("/halo/bridge.js", **me), (200, "text/javascript", (ROOM / "halo-bridge.js").read_bytes()))
        self.assertEqual(self.get("/halo/bridge.js")[0], 403)
        self.assertEqual(self.get("/halo/bridge.js", **me, **{"Tailscale-Funnel-Request": "1"})[0], 403)


for name in [n for n in dir(Server) if n.startswith("test_")]:
    setattr(Bridge, name, None)      # those run in test_halo
del Server
