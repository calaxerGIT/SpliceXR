"""Single-window capture for selected app windows and the isolated benchmark. The caller owns eligibility, scheduling and shutdown.

Pass an authorized popout.OneWindow, never a title or monitor. One consumer calls
read() and close(). The WGC thread only copies pixels into a one-frame mailbox.
"""
from threading import Condition
from time import monotonic

from .monitors import CaptureError
from .windows import _blank


def _factory(**options):
    from windows_capture import WindowsCapture
    return WindowsCapture(**options)


class WindowCapture:
    PATIENCE = 2        # seconds for a new session to show its first picture while PrintWindow goes on
    AGAIN = 2, 60       # seconds before another session is tried, at first and at most
    MISSED, ODD = 3, 10 # changes that a quiet session did not report, and unusable pictures in a row, that end it

    def __init__(self, window, *, method="auto", factory=_factory):
        if method not in ("auto", "WGC", "PrintWindow"):
            raise ValueError("Unknown capture method")
        self.window = window
        self.key = tuple(window.key)
        hwnd, pid = self.key
        if type(hwnd) is not int or hwnd <= 0 or type(pid) is not int or pid <= 0:
            raise CaptureError("Expected a specific window and process")
        self._condition = Condition()
        self._make = factory
        self._control = self._pending = self._session = None
        self._closed = self._failed = self._received = False
        self._fallback = method == "auto"
        self._seen, self._missed, self._odd = None, 0, 0
        self._wait, self._next, self._began = self.AGAIN[0], None, 0
        self.method = "PrintWindow"
        self.last_method = self.method
        self._check()
        if method == "PrintWindow":
            return
        try:
            self._start()
            self.method = "WGC"
        except Exception as exc:
            if not self._fallback:
                raise CaptureError("WGC startup failed") from exc

    def _start(self):
        """Begin a session of this exact window. What an earlier one still says is ignored."""
        self._session = session = object()
        self._failed = self._received = False
        self._pending, self._missed, self._odd, self._began, self._next = None, 0, 0, monotonic(), None
        try:
            capture = self._make(window_hwnd=self.key[0], cursor_capture=False)

            @capture.event
            def on_frame_arrived(frame, _control):
                arrived = monotonic()
                if self._session is not session:
                    return
                try:
                    w, h = frame.width, frame.height
                    if w <= 0 or h <= 0 or w*h > 34_000_000:
                        raise ValueError("Invalid capture size")
                    pixels = frame.frame_buffer.tobytes()
                    if len(pixels) != w*h*4:
                        raise ValueError("Expected BGRA")
                except Exception:
                    self._fail(session)
                    return
                with self._condition:
                    if self._session is session and not self._closed and not self._failed:
                        self._pending = (arrived, (w, h, pixels))
                        self._condition.notify()

            @capture.event
            def on_closed():
                self._fail(session)

            self._control = capture.start_free_threaded()
        except Exception as exc:
            self._stop()
            if isinstance(exc, ImportError):
                self._next = None       # it is not installed
            raise

    def _fail(self, session=None):
        with self._condition:
            if session is not None and self._session is not session:
                return
            self._failed = True
            self._pending = None
            self._condition.notify_all()

    def _stop(self):
        """End the session, and note when another one may be tried."""
        self._fail()
        with self._condition:
            self._session = None
        now = monotonic()
        if self._received and now-self._began > 30:
            self._wait = self.AGAIN[0]
        self._next, self._wait = now+self._wait, min(self.AGAIN[1], self._wait*2)
        control, self._control = self._control, None
        if control is not None:
            try:
                control.stop()  # never join while holding the callback lock
            except Exception:   # it reports here why it had ended by itself
                pass

    def close(self):
        self._closed = True
        self._stop()
        self._seen = None

    def _check(self):
        if self._closed:
            raise CaptureError("Capture closed")
        at = self.window.find() if tuple(self.window.key) == self.key else None
        if not at or at[0] != self.key[0]:
            self.close()
            raise CaptureError("Window no longer eligible")
        return at

    def _retry(self):
        """While PrintWindow stands in: try a new session now and then, and return to it once it shows something."""
        if self._session is None:
            if self._next is None or monotonic() < self._next:
                return
            try:
                self._start()
            except Exception:
                return
        with self._condition:
            shows, failed = self._pending is not None, self._failed
        if shows:
            self.method = "WGC"
        elif failed or monotonic()-self._began > self.PATIENCE:
            self._stop()

    def read(self, timeout=1.0, *, expected_size=None):
        """Return owned (width, height, BGRA) bytes or None for a quiet WGC stream."""
        at = self._check()
        if self.method != "WGC" and self._fallback:
            self._retry()
        quiet = False
        if self.method == "WGC":
            with self._condition:
                self._condition.wait_for(lambda: self._failed or self._pending is not None, timeout)
                result, self._pending = self._pending, None
                failed = self._failed
            at = self._check()
            if not failed and result is not None:
                arrived, shot = result
                self._received, self._missed = True, 0
                # Benchmark mode reports what the API delivered, including delays.
                if expected_size is None:
                    self.last_method = "WGC"
                    return shot
                if shot[:2] != expected_size or _blank(shot[2]):
                    self._odd += 1
                elif monotonic()-arrived <= .2:
                    self._odd = 0
                    self.last_method, self._seen = "WGC", shot
                    return shot
            quiet = result is None
            if failed or not self._received or self._odd >= self.ODD:
                self._stop()
                if not self._fallback:
                    raise CaptureError("WGC failed or timed out before its first picture")
                self.method = "PrintWindow"
                at = self._check()
            elif expected_size is None:
                return None
            # A quiet, stale or differently sized live frame is checked against
            # the original window. Keep WGC listening for the next update.
        self.last_method = "PrintWindow"
        shot = self.window.capture(*at)
        self._check()
        if self.method == "WGC" and quiet:
            # A session that has died without a word looks quiet, but the window goes on changing.
            self._missed = self._missed+1 if shot != self._seen else 0
            if self._missed >= self.MISSED:
                self._stop()
                self.method = "PrintWindow"
        self._seen = shot
        return shot
