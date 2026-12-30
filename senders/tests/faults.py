"""A bad way between a viewer and the sender, and a viewer that behaves like the page. Loopback only."""
import http.client
import socket
import threading
import time
from collections import deque


class Proxy:
    """TCP on this computer. Everything can be changed while it runs. rate is shared by all answers together."""

    def __init__(self, port, delay=0.0, rate=None):
        self.port_to, self.delay, self.rate, self.hole, self.down = port, delay, rate, False, False
        self._lock, self._socks, self._free, self._over = threading.Lock(), set(), 0.0, False
        self._srv = socket.create_server(("127.0.0.1", 0), backlog=128)
        self.port = self._srv.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                a, _ = self._srv.accept()
            except OSError:
                return
            if self.down:
                a.close()
                continue
            threading.Thread(target=self._link, args=(a,), daemon=True).start()

    def _link(self, a):
        b = socket.socket()
        b.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 32_768)      # so that a slow way is felt by the sender
        with self._lock:
            self._socks |= {a, b}
        try:
            while self.hole and not self._over:
                time.sleep(.01)
            b.connect(("127.0.0.1", self.port_to))
        except OSError:
            return self._drop(a, b)
        for s in (a, b):
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        for x, y, limited in ((a, b, False), (b, a, True)):
            queue, wake = deque(), threading.Condition()
            threading.Thread(target=self._read, args=(x, queue, wake), daemon=True).start()
            threading.Thread(target=self._write, args=(x, y, queue, wake, limited), daemon=True).start()

    def _read(self, x, queue, wake):
        while True:
            try:
                data = x.recv(8192)
            except OSError:
                data = b""
            while self.hole and not self._over:     # nothing is known about the other side either
                time.sleep(.01)
            with wake:
                wake.wait_for(lambda: len(queue) < 16)
                queue.append((time.monotonic() + self.delay, data))
                wake.notify_all()
            if not data:
                return

    def _write(self, x, y, queue, wake, limited):
        while True:
            with wake:
                wake.wait_for(lambda: queue)
                at, data = queue.popleft()
                wake.notify_all()
            time.sleep(max(0, at - time.monotonic()))
            if limited and self.rate and data:
                with self._lock:
                    self._free = max(self._free, time.monotonic()) + len(data) / self.rate
                    until = self._free
                time.sleep(max(0, until - time.monotonic()))
            while self.hole and not self._over:
                time.sleep(.01)
            try:
                if not data:
                    y.shutdown(socket.SHUT_WR)
                    return
                y.sendall(data)
            except OSError:
                return self._drop(x, y)

    def _drop(self, *socks):
        with self._lock:
            self._socks -= set(socks)
        for s in socks:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            s.close()

    def cut(self):
        """Every connection ends now."""
        self._drop(*list(self._socks))

    def close(self):
        self._over = True
        self._srv.close()
        self.cut()


class Viewer:
    """Asks for one screen the way the page does. seen: (when, number, bytes, seconds it took)."""

    def __init__(self, port, slot, login, quality="full", lanes=3, again=1.5, patience=6.0, pause=0.0):
        self.port, self.slot, self.login, self.quality, self.again, self.patience, self.pause = port, slot, login, quality, again, patience, pause
        self.seen, self.errors, self.selected = [], 0, quality != "preview"
        self._lock, self._over, self._series = threading.Lock(), threading.Event(), 0
        self.threads = [threading.Thread(target=self._lane, daemon=True) for _ in range(lanes)]
        for t in self.threads:
            t.start()

    def _lane(self):
        while not self._over.is_set():
            series, began = self._series, time.monotonic()
            headers = {"Tailscale-User-Login": self.login, "X-Five-Quality": self.quality, "X-Splice-Page": "page00001"}
            if self.selected:
                headers["X-Splice-Viewer"] = f"viewer{series:04}"
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=self.patience)
            try:
                c.request("GET", f"/frame/{self.slot}", headers=headers)
                r = c.getresponse()
                first, data = time.monotonic(), r.read()
                if r.status == 200:
                    now = time.monotonic()
                    with self._lock:
                        self.seen.append((now, int(r.headers["Frame"]), len(data), now - first, first - began - int(r.headers.get("Held") or 0) / 1000))
                elif r.status != 304:
                    self._over.wait(.7)
            except (OSError, http.client.HTTPException):
                with self._lock:
                    if series == self._series:      # as the page: what is still on its way belongs to the old series
                        self._series += 1
                    self.errors += 1
                self._over.wait(self.again)
            finally:
                c.close()
            self._over.wait(self.pause)

    def since(self, at):
        with self._lock:
            return [s for s in self.seen if s[0] >= at]

    def new_after(self, at, timeout=20):
        """Seconds from `at` until a picture newer than all before arrived, or None."""
        with self._lock:
            last = max((n for t, n, *_ in self.seen if t < at), default=0)
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            for t, n, *_ in self.since(at):
                if n > last:
                    return t - at
            time.sleep(.005)

    def stop(self):
        self._over.set()
        for t in self.threads:
            t.join(self.patience + 2)
