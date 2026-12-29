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
    def __init__(self, window, *, method="auto", factory=_factory):
        if method not in ("auto", "WGC", "PrintWindow"):
            raise ValueError("Unknown capture method")
        self.window = window
        self.key = tuple(window.key)
        hwnd, pid = self.key
        if type(hwnd) is not int or hwnd <= 0 or type(pid) is not int or pid <= 0:
            raise CaptureError("Expected a specific window and process")
        self._condition = Condition()
        self._control = self._pending = None
        self._closed = self._failed = self._received = False
        self._fallback = method == "auto"
        self.method = "PrintWindow"
        self.last_method = self.method
        self._check()
        if method == "PrintWindow":
            return
        try:
            capture = factory(window_hwnd=hwnd, cursor_capture=False)

            @capture.event
            def on_frame_arrived(frame, _control):
                arrived = monotonic()
                try:
                    w, h = frame.width, frame.height
                    if w <= 0 or h <= 0 or w*h > 34_000_000:
                        raise ValueError("Invalid capture size")
                    pixels = frame.frame_buffer.tobytes()
                    if len(pixels) != w*h*4:
                        raise ValueError("Expected BGRA")
                except Exception:
                    self._fail()
                    return
                with self._condition:
                    if not self._closed and not self._failed:
                        self._pending = (arrived, (w, h, pixels))
                        self._condition.notify()

            @capture.event
            def on_closed():
                self._fail()

            self._control = capture.start_free_threaded()
            self.method = "WGC"
        except Exception as exc:
            self._fail()
            if not self._fallback:
                raise CaptureError("WGC startup failed") from exc

    def _fail(self):
        with self._condition:
            self._failed = True
            self._pending = None
            self._condition.notify_all()

    def _stop(self):
        self._fail()
        control, self._control = self._control, None
        if control is not None:
            control.stop()  # never join while holding the callback lock

    def close(self):
        self._closed = True
        self._stop()

    def _check(self):
        if self._closed:
            raise CaptureError("Capture closed")
        at = self.window.find() if tuple(self.window.key) == self.key else None
        if not at or at[0] != self.key[0]:
            self.close()
            raise CaptureError("Window no longer eligible")
        return at

    def read(self, timeout=1.0, *, expected_size=None):
        """Return owned (width, height, BGRA) bytes or None for a quiet WGC stream."""
        at = self._check()
        if self.method == "WGC":
            with self._condition:
                self._condition.wait_for(lambda: self._failed or self._pending is not None, timeout)
                result, self._pending = self._pending, None
                failed = self._failed
            at = self._check()
            if not failed and result is not None:
                arrived, shot = result
                self._received = True
                # Benchmark mode reports what the API delivered, including delays.
                if expected_size is None or (shot[:2] == expected_size and
                                             monotonic()-arrived <= .2 and not _blank(shot[2])):
                    self.last_method = "WGC"
                    return shot
            if failed or not self._received:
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
        return shot
