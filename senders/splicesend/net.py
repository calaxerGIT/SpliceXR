"""The connection layer under phone.py: a server that dead, slow or too many connections cannot use up."""
import io
import os
import select
import socket
import threading
import time
from http.server import ThreadingHTTPServer

LOCAL = ("localhost", "127.0.0.1")
PIECE = 65_536


class Server(ThreadingHTTPServer):
    request_queue_size = 128     # the page opens several connections at once. Windows refuses those over the limit
    MOST = 96                    # connections at once, each has a thread
    READ = 10                    # seconds for a whole request to arrive

    def __init__(self, address, handler, exclusive=None):
        self._room, self._reading, self._lock = threading.BoundedSemaphore(self.MOST), {}, threading.Lock()
        # On Windows, SO_REUSEADDR would let any other program open the same port and get the phone's requests.
        self._exclusive = exclusive if exclusive is not None else getattr(socket, "SO_EXCLUSIVEADDRUSE", None) if os.name == "nt" else None
        super().__init__(address, handler)

    def server_bind(self):
        if self._exclusive is None:
            return super().server_bind()
        self.allow_reuse_address = False
        self.socket.setsockopt(socket.SOL_SOCKET, self._exclusive, 1)
        end = time.monotonic() + 10
        while True:              # after an update, the last connections of the old one may need a moment
            try:
                return super().server_bind()
            except OSError:
                if time.monotonic() > end:
                    raise
                time.sleep(.25)

    def process_request(self, request, address):
        if not self._room.acquire(blocking=False):
            try:
                request.setblocking(False)
                request.send(b"HTTP/1.0 503 Busy\r\nContent-Length: 0\r\nRetry-After: 1\r\n\r\n")
            except OSError:
                pass
            return self.shutdown_request(request)
        with self._lock:
            self._reading[request] = time.monotonic() + self.READ
        try:
            super().process_request(request, address)
        except BaseException:    # no thread to be had
            self.arrived(request)
            self._room.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.arrived(request)
            self._room.release()

    def arrived(self, request):
        """The whole request is here, so the answer may take its time."""
        with self._lock:
            self._reading.pop(request, None)

    def service_actions(self):
        """Every half second. A timeout per read alone would let one byte at a time hold a thread for ever."""
        now = time.monotonic()
        with self._lock:
            for request in [r for r, until in self._reading.items() if now > until]:
                del self._reading[request]
                try:
                    request.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def handle_error(self, request, address):
        import sys
        if not isinstance(sys.exc_info()[1], OSError):       # a viewer that went away is not worth a page of text
            super().handle_error(request, address)


class Steady(io.BufferedIOBase):
    """Writes in pieces, so that the timeout means "nothing got through" and not "this file is large"."""

    def __init__(self, sock):
        self._sock = sock

    def writable(self):
        return True

    def write(self, data):
        with memoryview(data) as view:
            for i in range(0, view.nbytes, PIECE):
                self._sock.sendall(view[i:i + PIECE])
            return view.nbytes


class Careful:
    """For a request handler on Server."""

    timeout = 15                          # seconds without any progress
    disable_nagle_algorithm = True        # events are small and must not wait for the answer to the one before

    def setup(self):
        super().setup()
        self.wfile = Steady(self.connection)

    def parse_request(self):
        good = super().parse_request() and self.request_version != "HTTP/0.9"      # which has no headers at all
        if good and self.command != "POST":
            self.server.arrived(self.connection)
        return good

    def body(self, size):
        data = self.rfile.read(size)
        self.server.arrived(self.connection)
        if len(data) != size:
            raise ConnectionError("cut off")
        return data

    def left(self):
        """Whether the other side has already hung up, so that it no longer wants what it asked for."""
        try:
            return bool(select.select([self.connection], [], [], 0)[0]) and not self.connection.recv(1, socket.MSG_PEEK)
        except (OSError, ValueError):
            return True

    def named(self, origin):
        """Whether the address asked for is ours. A foreign site whose name was pointed at this PC keeps its own name."""
        if not origin:
            return True          # not told what ours is
        hosts = self.headers.get_all("Host", [])
        if len(hosts) != 1:
            return False
        name, sep, port = hosts[0].lower().partition(":")
        ours = origin.lower().rpartition("://")[2].partition(":")[0]
        return (name in LOCAL or name.rstrip(".") == ours) and (not sep or port.isdecimal())


class Link:
    """Tailscale's serve command, started again when it ends by itself, as it does when Tailscale is updated."""

    def __init__(self, start, first=2, most=60, note=lambda text: print(text, flush=True)):
        self._start, self._first, self._most, self._note = start, first, most, note
        self._over, self._lock, self._child = threading.Event(), threading.Lock(), start()
        self._thread = threading.Thread(target=self._keep, name="phone link", daemon=True)
        self._thread.start()

    def _keep(self):
        pause, began = self._first, time.monotonic()
        while True:
            self._child.wait()
            if time.monotonic() - began > 60:
                pause = self._first
            if self._over.wait(pause):
                return
            pause, began = min(self._most, pause * 2), time.monotonic()
            with self._lock:
                if self._over.is_set():
                    return
                self._note("The phone link ended. Starting it again.")
                try:
                    self._child = self._start()
                except OSError as e:
                    self._note(f"Not yet: {type(e).__name__}")

    def terminate(self):
        with self._lock:
            self._over.set()
            self._child.terminate()

    def wait(self, timeout=None):
        return self._child.wait(timeout)

    def kill(self):
        self._child.kill()
