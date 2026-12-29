"""A stand-in for Google on this computer, with invented data. The tests never contact the real one."""
import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from splicesend import youtube

CLIENT, SECRET = "123-fake.apps.googleusercontent.com", "GOCSPX-invented-secret"
REFRESH, ACCESS, DEVICE = "1//invented-refresh", "ya29.invented-access", "invented-device-code"


class Lock:
    """Stands in for Windows' encryption: turned round, so that a test can tell sealed from plain."""

    def seal(self, data):
        return b"SEALED" + data[::-1]

    def open(self, data):
        if not data.startswith(b"SEALED"):
            raise OSError
        return data[6:][::-1]


class Google:
    def __init__(self):
        self.asked, self.poll, self.refresh, self.revoke = [], [], [], 200
        self.code = 200, {"device_code": DEVICE, "user_code": "ABCD-EFGH", "verification_url": "https://www.google.com/device",
                          "expires_in": 1800, "interval": 5}
        self.api, self.old = {}, set()     # answers that differ from the usual, and access tokens that no longer work
        self.given, outer = 0, self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def answer(self, status, body, **headers):
                data = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(status)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                form = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode()))
                name = self.path[1:]
                outer.asked.append((name, form))
                if name == "code":
                    return self.answer(*outer.code)
                if name == "revoke":
                    return self.answer(outer.revoke, {})
                steps = outer.refresh if form["grant_type"] == "refresh_token" else outer.poll
                if steps:
                    return self.answer(*steps.pop(0))
                outer.given += 1
                self.answer(200, {"access_token": f"{ACCESS}-{outer.given}", "expires_in": 3600, "scope": youtube.SCOPE, "token_type": "Bearer",
                                  **({} if form["grant_type"] == "refresh_token" else {"refresh_token": REFRESH})})

            def do_GET(self):
                at = urllib.parse.urlsplit(self.path)
                name, q = at.path[1:], dict(urllib.parse.parse_qsl(at.query))
                outer.asked.append((name, q))
                token = self.headers["Authorization"].removeprefix("Bearer ")
                if token in outer.old or not token.startswith(ACCESS):
                    return self.answer(401, {"error": {"errors": [{"reason": "authError"}]}})
                if name in outer.api:
                    return self.answer(*outer.api[name])
                self.answer(200, outer.usual(name, q))

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, args=(.05,), daemon=True).start()
        at = f"http://127.0.0.1:{self.srv.server_port}/"
        self.patches = [patch.object(youtube, "ADDRESS", {n: at + n for n in youtube.ADDRESS}), patch.object(youtube, "LEAST_WAIT", .02)]
        self.code[1]["interval"] = .02
        for p in self.patches:
            p.start()

    def close(self):
        for p in self.patches:
            p.stop()
        self.srv.shutdown()
        self.srv.server_close()

    def names(self):
        return [n for n, _ in self.asked]

    @staticmethod
    def usual(name, q):
        def snippet(title, who=None):
            return {"title": title, "videoOwnerChannelTitle": who, "channelTitle": who, "thumbnails": {
                "medium": {"url": "https://i.ytimg.com/vi/x/mqdefault.jpg"}}}
        if name == "subscriptions":
            return {"items": [{"snippet": {"resourceId": {"channelId": f"UCinvented{i}"}}} for i in range(4)]}
        if name == "channels":
            return {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU" + c[2:]}}} for c in q["id"].split(",")]}
        if name == "playlists":
            return {"items": [{"id": "PLinvented1", "snippet": snippet("Evening list"), "contentDetails": {"itemCount": 7}},
                              {"id": "PLinvented2", "snippet": snippet("One thing"), "contentDetails": {"itemCount": 1}}]}
        if name == "playlistItems":
            n = int(q["playlistId"][-1])
            return {"items": [{"snippet": snippet(f"Video {i} of channel {n}", f"Channel {n}"), "contentDetails": {
                "videoId": f"vid{n}{i}aaaaaa", "videoPublishedAt": f"2026-12-{20 - i:02}T0{n}:00:00Z"}} for i in range(3)]
                + [{"snippet": snippet("Private video"), "contentDetails": {"videoId": "gone" + "0" * 7}}]}
        return {"items": [{"id": {"videoId": f"found{i:02}aaaa"}, "snippet": snippet(f"Tom &amp; <b>{q['q']}</b> {i}", "A &#39;channel&#39;")} for i in range(8)]}
