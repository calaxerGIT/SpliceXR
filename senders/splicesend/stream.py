"""One independent capture and publish pipeline per relay slot."""
import random
import threading
import time
from dataclasses import dataclass

from .encode import QUALITIES, encode
from .monitors import CaptureError
from .relay import RelayError

HEARTBEAT = 0.5      # the relay expires a live feed after 1.5 s
MAX_AGE = 0.75       # the relay stamps arrival time, so never deliver an old frame as new
IDLE_AFTER = 2.0     # seconds without a change before slowing down


@dataclass
class Stats:
    captured: int = 0
    encoded: int = 0
    sent: int = 0
    bytes: int = 0
    replaced: int = 0
    errors: int = 0
    state: str = "starting"
    quality: int = QUALITIES[0]


class Mailbox:
    """Holds only the newest frame, so a slow relay can never build a backlog."""

    def __init__(self):
        self._cond = threading.Condition()
        self._item = None

    def put(self, item):
        """Store item and return True if it replaced an unsent one."""
        with self._cond:
            replaced, self._item = self._item is not None, item
            self._cond.notify()
            return replaced

    def clear(self):
        with self._cond:
            self._item = None

    def take(self, timeout):
        with self._cond:
            if self._item is None:
                self._cond.wait(timeout)
            item, self._item = self._item, None
            return item


class QualityControl:
    """Lower JPEG quality when delivery is slow, and raise it slowly when it is fast."""

    def __init__(self, interval):
        self.interval, self.level, self.average = interval, 0, 0.0
        self.good = self.samples = 0

    def record(self, seconds):
        self.average = seconds if not self.average else .8*self.average + .2*seconds
        self.samples += 1
        if self.average > .8*self.interval:
            self.good = 0
            # Several samples, so that one slow first connection does not cost sharpness.
            if self.samples >= 5 and self.level < len(QUALITIES)-1:
                self.level += 1
                self.average, self.samples = 0.0, 0
        elif self.average < .3*self.interval:
            self.good += 1
            if self.good >= 60 and self.level:
                self.level -= 1
                self.good = 0
        else:
            self.good = 0

    @property
    def quality(self):
        return QUALITIES[self.level]


class Stream:
    """Capture one monitor and publish it to one slot until stopped."""

    def __init__(self, slot, monitor_id, backend_factory, relay, fps=15, idle_fps=4, max_edge=1280,
                 background_fps=5, priority=None):
        self.slot, self.monitor_id = slot, monitor_id
        self.backend_factory, self.relay = backend_factory, relay
        self.interval, self.idle_interval = 1/fps, 1/min(fps, idle_fps)
        self.background_interval = 1/min(fps, background_fps)
        self.priority = priority
        self.max_edge = max_edge
        self.stats = Stats()
        self.box = Mailbox()
        self.control = QualityControl(self.interval)
        self._halt = threading.Event()
        self._threads = []

    def start(self):
        for work in (self._capture, self._publish):
            t = threading.Thread(target=work, name=f"slot{self.slot}{work.__name__}", daemon=True)
            self._threads.append(t)
            t.start()

    def stop(self, timeout=3):
        """Stop sending. True when both threads have ended."""
        self._halt.set()
        self.box.clear()
        for t in self._threads:
            t.join(timeout)
        return not any(t.is_alive() for t in self._threads)

    def _frame(self, backend):
        """Capture only if no monitor moved between the start and the end of the grab.

        Without the second check, a rearrangement in between could leak another monitor.
        """
        layout = backend.monitors()
        target = next((m for m in layout if m.id == self.monitor_id), None)
        if target is None:
            raise CaptureError("monitor not connected")
        shot = backend.grab(target)
        if backend.monitors() != layout:
            raise CaptureError("display layout changed")
        return shot

    def _pace(self):
        """Seconds per frame while the picture is changing."""
        chosen = self.priority.slot if self.priority else None
        return self.interval if chosen in (None, self.slot) else self.background_interval

    def _capture(self):
        backend = None
        last = jpeg = None
        quality = None
        changed = offered = 0.0
        while not self._halt.is_set():
            began = time.monotonic()
            pinned = getattr(self.priority, "boost", {}).get(self.slot, 0) > began
            pause = self.interval if pinned else self._pace()
            try:
                if backend is None:
                    backend = self.backend_factory()
                shot = self._frame(backend)
                self.stats.captured += 1
                if last is None or shot != last or quality != self.control.quality:
                    if shot != last:
                        changed = began
                    quality = self.control.quality
                    jpeg = encode(*shot, quality=quality, max_edge=self.max_edge)
                    last = shot
                    self.stats.encoded += 1
                    self.stats.quality = quality
                    fresh = True
                else:
                    fresh = began - offered >= HEARTBEAT
                if fresh:
                    self.stats.replaced += self.box.put((began, jpeg))
                    offered = began
                if not pinned and began - changed > IDLE_AFTER:
                    pause = max(pause, self.idle_interval)
            except CaptureError as e:
                # Publish nothing. The relay drops the feed 1.5 s after the last frame.
                self.box.clear()
                last = jpeg = None
                self.stats.state = str(e)
                pause = .5
            except Exception as e:   # one failing monitor must not take down the others
                self.box.clear()
                last = jpeg = None
                self.stats.errors += 1
                self.stats.state = f"capture error: {type(e).__name__}: {e}"
                pause = 1
            self._halt.wait(max(.001, pause-(time.monotonic()-began)))
        if backend is not None:
            backend.close()

    def _publish(self):
        delay = 0
        while not self._halt.is_set():
            item = self.box.take(.25)
            if item is None or self._halt.is_set():
                continue
            began = time.monotonic()
            if began - item[0] > MAX_AGE:
                continue
            try:
                self.relay.publish(self.slot, item[1])
            except RelayError as e:
                self.stats.errors += 1
                self.stats.state = str(e)
                delay = min(5, max(.25, delay*2))
                self._halt.wait(delay*random.uniform(.8, 1.2))
                continue
            delay = 0
            self.control.record(time.monotonic()-began)
            self.stats.sent += 1
            self.stats.bytes += len(item[1])
            self.stats.state = "sharing"
