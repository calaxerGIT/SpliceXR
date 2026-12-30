"""One independent capture and publish pipeline per relay slot."""
import random
import threading
import time
from collections import deque
from dataclasses import dataclass

from .encode import QUALITIES, encode
from .monitors import CaptureError
from .relay import RelayError

HEARTBEAT = 0.4      # the relay expires a live feed after 1.5 s
MAX_AGE = 0.75       # the relay stamps arrival time, so never deliver an old frame as new
IDLE_AFTER = 2.0     # seconds without a change before slowing down
STILL_AFTER = 10.0   # and before looking only as often as it takes to stay live, unless it is the selected one
SETTLED = .25        # seconds without a change before a moving picture is sent again, sharp
MOVES = 5            # this many changes within MOVING_FOR seconds count as video, not typing
MOVING_FOR = .6
RESTING = 5.0        # seconds without a request from anybody before nothing is captured at all
UNSEEN = .45         # seconds between pictures of a screen nobody asks for: just enough to keep it alive


@dataclass
class Stats:
    captured: int = 0
    wgc: int = 0             # delivered WGC frames, excluding PrintWindow retries
    encoded: int = 0
    sent: int = 0
    bytes: int = 0
    replaced: int = 0
    errors: int = 0
    state: str = "starting"
    quality: int = QUALITIES[0]
    grab_time: float = 0.0       # seconds spent, in total
    encode_time: float = 0.0
    overlap_time: float = 0.0    # JPEG wall time inside a grab on this slot
    aged: int = 0                # dropped because they were too old to show


class Picture(bytes):
    """JPEG bytes that remember when the picture was taken, on this PC's monotonic clock."""

    def __new__(cls, jpeg, taken):
        self = super().__new__(cls, jpeg)
        self.taken = taken
        return self


class Mailbox:
    """Holds only the newest frame, so a slow relay can never build a backlog."""

    def __init__(self):
        self._cond = threading.Condition()
        self._item, self._closed = None, False

    def put(self, item):
        """Store item and return True if it replaced an unsent one."""
        with self._cond:
            replaced, self._item = self._item is not None, item
            self._cond.notify()
            return replaced

    def clear(self):
        with self._cond:
            self._item = None

    def close(self):
        """Nobody waits here any more."""
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    def take(self, timeout=None):
        with self._cond:
            if self._item is None and not self._closed:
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
        self.shots, self.box = Mailbox(), Mailbox()   # captured, then encoded
        self._valid = 0      # raised when capture fails, so that nothing taken before is sent after
        self.control = QualityControl(self.interval)
        self._halt = threading.Event()
        self._threads = []
        self._meter = threading.Lock()
        self._grabbed, self._active_since = 0., None
        asked = getattr(priority, "asked", None)
        self._wake = asked.wakeup(slot) if hasattr(asked, "wakeup") else threading.Event()
        self._confirmed = None
        self._rests, self._asleep = hasattr(asked, "rest"), False

    def start(self):
        for work in (self._capture, self._encode, self._publish):
            t = threading.Thread(target=work, name=f"slot{self.slot}{work.__name__}", daemon=True)
            self._threads.append(t)
            t.start()

    def stop(self, timeout=3):
        """Stop sending. True when all threads have ended."""
        self._halt.set()
        self._wake.set()
        self._drop()
        self.shots.close()
        self.box.close()
        for t in self._threads:
            t.join(timeout)
        self._asleep = False
        self._risen()
        return not any(t.is_alive() for t in self._threads)

    def _drop(self):
        self._confirmed = None
        self._valid += 1
        self.shots.clear()
        self.box.clear()

    def _risen(self):
        # In this order: a picture still on its way while it falls asleep does not count.
        if self._rests and self.slot in self.priority.asked.resting and not self._asleep:
            self.priority.asked.risen(self.slot)

    def _tired(self, woke):
        if not self._rests or time.monotonic()-woke < RESTING:
            return False
        self._asleep = True
        self._asleep = self.priority.asked.rest(self.slot, RESTING)
        return self._asleep

    def _rest(self, backend):
        """Nobody has asked for a while. Let go of everything and sleep until somebody does."""
        self._drop()
        self.stats.state = "nobody is looking"
        if backend is not None:
            backend.close()         # it opens again by itself
        if not self._halt.is_set():
            self._wake.wait()
        self._asleep = False
        if hasattr(self.relay, "look"):
            self.relay.look()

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

    def _clock(self):
        """Wall time and cumulative capture time including the current in-flight grab."""
        with self._meter:
            now = time.monotonic()
            active = now-self._active_since if self._active_since is not None else 0
            return now, self._grabbed + active

    def _timed_frame(self, backend):
        with self._meter:
            self._active_since = time.monotonic()
        try:
            return self._frame(backend)
        finally:
            with self._meter:
                self._grabbed += time.monotonic()-self._active_since
                self._active_since = None

    def _pace(self):
        """Seconds per frame while the picture is changing."""
        chosen = self.priority.slot if self.priority else None
        asked = getattr(self.priority, "asked", None)
        budget = getattr(asked, "budget", None)
        if budget:
            pace = budget.pace(self.slot, self.interval, self.background_interval)
            slow = getattr(self.relay, "HIDDEN", None)      # only a feed can keep a picture for longer
            if slow:
                hidden = pace >= budget.HIDDEN and not asked.size(self.slot)
                self.relay.life = 2.4*slow if hidden else 1.5
                pace = slow if hidden else pace
            return pace
        if hasattr(asked, "selected") and asked.selected(self.slot):
            return self.interval
        if asked is None or chosen == self.slot:     # without news about viewers, assume that somebody looks
            return self.interval if chosen in (None, self.slot) else self.background_interval
        when, gap = asked.get(self.slot, (-1e9, 1e9))
        # Taking a picture holds up Windows for 20 to 40 ms, so others do not get more than they are asked for.
        return UNSEEN if time.monotonic()-when > 3 else min(UNSEEN, max(self.background_interval, gap))

    def _capture(self):
        backend = last = None
        changed = offered = due = 0.0
        woke = time.monotonic()
        moves = deque(maxlen=MOVES)
        soft = False         # the last picture was sent as video
        while not self._halt.is_set():
            self._wake.clear()
            began = time.monotonic()
            if self._tired(woke):
                last = None
                self._rest(backend)
                moves.clear()
                woke, due, soft = time.monotonic(), 0.0, False
                continue
            budget = getattr(getattr(self.priority, "asked", None), "budget", None)
            pinned = getattr(self.priority, "boost", {}).get(self.slot, 0) > began or \
                bool(budget) and budget.asked.touched(self.slot)
            pause = self.interval if pinned else self._pace()
            unseen = self._rests and not (pinned or self.priority.asked.size(self.slot) or self.priority.asked.selected(self.slot))
            try:
                if backend is None:
                    backend = self.backend_factory()
                shot = self._timed_frame(backend)
                self.stats.captured += 1
                if getattr(backend, "method", None) == "WGC":
                    self.stats.wgc += 1
                took = time.monotonic()-began
                self.stats.grab_time += took
                new = last is None or shot != last
                if budget:
                    budget.took(self.slot, began, took, new)
                if new:
                    changed, last = began, shot
                    moves.append(began)
                    soft = unseen or len(moves) == MOVES and began-moves[0] < MOVING_FOR    # sharp is dear
                settled = soft and not unseen and not new and began-changed > SETTLED
                if settled:
                    soft = False
                if new or settled or began-offered >= HEARTBEAT:
                    # Reuse the tuple the capture thread already compared. This
                    # lets the JPEG worker skip a second full raw-frame comparison.
                    self.stats.replaced += self.shots.put((began, last, soft, self._valid))
                    offered = began
                # Only a successful check of the same pixels can extend freshness.
                self._confirmed = (changed, began)
                # A quiet WGC read already waits for a change. A second idle
                # sleep would delay the first moving picture by another 250 ms.
                if not pinned and not getattr(backend, "event_driven", False) and began - changed > IDLE_AFTER:
                    still = self._rests and began-changed > STILL_AFTER and not self.priority.asked.selected(self.slot)
                    pause = max(pause, UNSEEN if still else self.idle_interval)
            except CaptureError as e:
                # Publish nothing. The relay drops the feed 1.5 s after the last frame.
                self._drop()
                last = None
                self.stats.state = str(e)
                self._risen()
                pause = .5
            except Exception as e:   # one failing monitor must not take down the others
                self._drop()
                last = None
                self.stats.errors += 1
                self.stats.state = f"capture error: {type(e).__name__}: {e}"
                self._risen()
                pause = 1
            # Counting from when this one was planned keeps the spacing even. After a late one, count afresh.
            due = (due if 0 <= began-due < pause else began)+pause
            remaining = due-time.monotonic()
            if remaining > 0 and not self._halt.is_set():
                self._wake.wait(remaining)
        if backend is not None:
            backend.close()

    def _encode(self):
        """Its own thread, so that the next picture is being taken while this one is encoded."""
        made = jpeg = None
        wanted = getattr(self.relay, "wanted", None)
        while not self._halt.is_set():
            item = self.shots.take()
            if item is None:
                continue
            if wanted and not (made and made[0] is item[1] and made[1] == (item[2], self.control.quality)):
                while not self._halt.is_set() and item[3] == self._valid and not wanted(1):
                    pass
                item = self.shots.take(0) or item       # a newer one may have come meanwhile
            taken, shot, soft, valid = item
            if valid != self._valid:
                continue
            if time.monotonic() - taken > MAX_AGE:    # do not spend time on it, a fresher one is coming
                self.stats.aged += 1
                continue
            want = soft, self.control.quality
            try:
                if jpeg is None or made[1] != want or made[0] is not shot:
                    began, busy = self._clock()
                    # A capture method that knows when Windows made the picture can say so in shot.taken.
                    jpeg = Picture(encode(*shot, quality=want[1], max_edge=self.max_edge, moving=soft),
                                   getattr(shot, "taken", taken))
                    made = shot, want
                    self.stats.encoded += 1
                    ended, captured = self._clock()
                    self.stats.encode_time += ended-began
                    self.stats.overlap_time += captured-busy
                    self.stats.quality = want[1]
            except Exception as e:
                made = jpeg = None
                self.stats.errors += 1
                self.stats.state = f"encoding error: {type(e).__name__}: {e}"
                continue
            if valid == self._valid:
                self.stats.replaced += self.box.put((taken, jpeg, valid))

    def _publish(self):
        delay = 0
        cached, due = None, 0
        while not self._halt.is_set():
            wait = max(0, due-time.monotonic()) if cached else None
            item = self.box.take(wait)
            if self._halt.is_set():
                return
            began = time.monotonic()
            if item is None:
                if not cached or began < due:
                    continue
                confirmed = self._confirmed
                if not confirmed or confirmed[0] > cached[0] or began-confirmed[1] > MAX_AGE:
                    cached = None
                    continue
                item = (confirmed[1], cached[1], cached[2])
            elif cached and item[1] is cached[1] and item[2:] == cached[2:] and began < due:
                continue
            cached = None
            if item[2:] and item[2] != self._valid:
                continue
            if began - item[0] > MAX_AGE:
                self.stats.aged += 1
                continue
            try:
                self.relay.publish(self.slot, item[1])
            except RelayError as e:
                self.stats.errors += 1
                self.stats.state = str(e)
                if time.monotonic()-began > self.interval:   # too slow, not absent. Smaller pictures may get through
                    self.control.record(time.monotonic()-began)
                delay = min(5, max(.25, delay*2))
                self._halt.wait(delay*random.uniform(.8, 1.2))
                continue
            delay = 0
            self._risen()
            if item[2:]:
                cached, due = item, began+HEARTBEAT
            self.control.record(time.monotonic()-began)
            self.stats.sent += 1
            self.stats.bytes += len(item[1])
            self.stats.state = "sharing"
