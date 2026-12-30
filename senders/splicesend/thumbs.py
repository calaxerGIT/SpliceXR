"""Small pictures of the shared windows, for choosing one. Not a stream: a few seconds old is fine.

Each comes from that window's own pixels (PrintWindow, so nothing in front of it shows and Windows draws no border around it),
never from the desktop. Every request checks again that the window is on a shared monitor, also when the picture is a kept one.
"""
import hashlib
import io
import threading
import time

from PIL import Image

from .monitors import CaptureError

SIZE = 320, 200
FRESH = 3           # seconds before a window is looked at again
SHARE = 4           # rest this many times as long as the last picture took, so all of them cost a fifth of a processor at most
MOST = 40
PATIENCE = 2        # seconds to wait for a turn


class Thumbs:
    def __init__(self, apps):
        self._apps, self._turn, self._lock = apps, threading.Lock(), threading.Lock()
        self._kept, self._next = {}, 0.0         # {window: (when, tag, JPEG)}

    def _have(self, window):
        with self._lock:
            return self._kept.get(window)

    def get(self, window):
        """(JPEG, tag, age in seconds). CaptureError if it may not or cannot be shown."""
        try:
            hwnd, card = self._apps.resolve(window)
        except CaptureError:
            with self._lock:
                self._kept.pop(window, None)
            raise
        have = self._have(window)
        if not (have and time.monotonic() - have[0] < FRESH or card["minimized"]):
            if self._turn.acquire(timeout=0 if have else PATIENCE):
                try:
                    have = self._have(window)        # somebody else may have asked for it meanwhile
                    if not have or time.monotonic() - have[0] >= FRESH:
                        have = self._take(window, hwnd) or have
                finally:
                    self._turn.release()
        if not have:
            raise CaptureError("Minimized" if card["minimized"] else "Busy")
        return have[2], have[1], time.monotonic() - have[0]

    def _take(self, window, hwnd):
        time.sleep(max(0, min(1, self._next - time.monotonic())))
        began = time.monotonic()
        try:
            w, h, pixels = self._apps.desktop.picture(hwnd)
            if self._apps.resolve(window)[0] != hwnd:        # it may have left the shared monitor meanwhile
                raise CaptureError("Window changed")
            image = Image.frombuffer("RGB", (w, h), pixels, "raw", "BGRX", 0, 1)
            image.thumbnail(SIZE, Image.Resampling.BILINEAR)
            out = io.BytesIO()
            image.save(out, "JPEG", quality=60)
        except CaptureError:
            with self._lock:
                self._kept.pop(window, None)
            raise
        finally:
            self._next = time.monotonic() + SHARE * (time.monotonic() - began)
        jpeg = out.getvalue()
        made = time.monotonic(), hashlib.sha256(jpeg).hexdigest()[:16], jpeg
        with self._lock:
            self._kept[window] = made
            while len(self._kept) > MOST:
                self._kept.pop(min(self._kept, key=lambda k: self._kept[k][0]))
        return made
