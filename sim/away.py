"""Loopback target for a Cloudflare Access protected named tunnel."""
from pathlib import Path
import secrets
import threading
import argparse
from http.server import ThreadingHTTPServer
from server import Handler, server

KEY_FILE = Path.home() / ".five-viewer-key"


def key():
    if not KEY_FILE.exists():
        KEY_FILE.touch(mode=0o600, exist_ok=False)
        KEY_FILE.write_text(secrets.token_urlsafe(24))
    value = KEY_FILE.read_text().strip()
    if len(value) != 32:
        raise ValueError("Invalid local viewer key file")
    return value


class Remote(Handler):
    def allowed(self):
        return bool(self.headers.get("Cf-Access-Jwt-Assertion")) and secrets.compare_digest(
            self.headers.get("X-Five-Key", "").encode(), self.server.viewer_key.encode())

    def do_GET(self):
        # cloudflared must validate the Access JWT before reaching this socket.
        if self.path == "/" and self.headers.get("Cf-Access-Jwt-Assertion"):
            return self.reply(Path(__file__).with_name("index.html").read_bytes().replace(
                b'const remote=false', b'const remote=true'),200,"text/html; charset=utf-8")
        if not self.allowed():
            return self.reply(status=403)
        if self.path == "/check":
            return self.reply(b"{}")
        if self.path not in [f"/frame/{i}" for i in range(5)]:
            return self.reply(status=404)
        self.frame(int(self.path[-1]))

    def do_POST(self):
        if not self.allowed() or self.path != "/input":
            return self.reply(status=403)
        self.accept_post()


def gateway(desk, secret, port=8766):
    srv = ThreadingHTTPServer(("127.0.0.1",port),Remote)
    srv.desk, srv.viewer_key, srv.share = desk, secret, False
    return srv


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--share", action="store_true")
    parser.add_argument("--show-key",action="store_true")
    args=parser.parse_args()
    if args.show_key:
        print(key())
    else:
        local = server(share=args.share)
        remote = gateway(local.desk,key())
        print("Local viewer on 127.0.0.1:8765, protected tunnel target on 127.0.0.1:8766",flush=True)
        threading.Thread(target=local.serve_forever,daemon=True).start()
        remote.serve_forever()
