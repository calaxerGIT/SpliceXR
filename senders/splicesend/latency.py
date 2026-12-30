"""Where the time goes between the screen and the viewer when it is sent as video, and what to do about it.

Numbers only, and nothing here needs aiortc, so all of it can be tested alone. Times are in seconds on this PC's
monotonic clock, but read() and the viewer's report use milliseconds, like the rest of health.py."""
from collections import deque

SPAN = 2.0           # seconds that an average covers
STALE = 6.0          # what the viewer's side said counts for this long


def ms(seconds):
    return None if seconds is None else round(1000 * seconds, 1)


class Stages:
    """How long each picture spent on the PC. One short tuple a picture, added up only when somebody asks."""

    def __init__(self, now):
        self._began, self._made, self._left = now, deque(maxlen=256), deque(maxlen=256)

    def made(self, now, age, encode, size):
        """age: from taking the picture to starting to encode it, or None if it is an old one sent again."""
        self._made.append((now, age, encode, size))

    def left(self, now, waited):
        """The network's side took it, this long after it was encoded."""
        self._left.append((now, waited))

    def read(self, now):
        made = [x for x in list(self._made) if now - x[0] <= SPAN]
        left = [x[1] for x in list(self._left) if now - x[0] <= SPAN]
        span = max(.001, min(SPAN, now - self._began))
        mean = lambda n: ms(sum(n) / len(n)) if n else None        # noqa: E731
        return dict(capture_age_ms=mean([x[1] for x in made if x[1] is not None]), encode_ms=mean([x[2] for x in made]), queue_ms=mean(left),
                    encoded_fps=round(len(made) / span, 1), sent_fps=round(len(left) / span, 1),
                    mbps=round(sum(x[3] for x in made) * 8 / span / 1e6, 2))


class Path:
    """The network, from the receiver reports (RTCP) of one viewer. They come about once a second."""

    SLOW, STUCK = .1, .4         # this much above the usual round trip, packets wait somewhere on the way
    LOSS, HEAVY = .1, .3

    def __init__(self):
        self.at, self.rtt, self.jitter, self.loss, self.queue = -1e9, None, None, 0.0, 0.0
        self._past, self._slow = deque(maxlen=60), 0

    def heard(self, now, loss, jitter, rtt=None):
        self.at, self.loss, self.jitter = now, loss, jitter
        if rtt is None:          # this report was about an earlier one of ours, so it says nothing about time
            return
        self.rtt = rtt
        self._past.append(rtt)
        self.queue = rtt - min(self._past)
        self._slow = self._slow + 1 if self.queue > self.SLOW else 0
        if self._slow >= 6:      # sending less did not help, so this is how far away the viewer is now
            for _ in range(len(self._past) - 6):
                self._past.popleft()
            self._slow, self.queue = 0, rtt - min(self._past)

    @property
    def bad(self):
        return self.loss > self.HEAVY or self.queue > self.STUCK

    @property
    def rough(self):
        """One slow report can be chance, two are not."""
        return self.bad or self.loss > self.LOSS or self._slow >= 2

    def read(self, now):
        known = now - self.at < STALE
        rtt = self.rtt if known else None
        return dict(rtt_ms=ms(rtt), jitter_ms=ms(self.jitter) if known else None, loss=round(self.loss, 3) if known else None,
                    network_ms=None if rtt is None else ms(rtt / 2))


class Frames:
    """How many pictures a second to encode. With few bits, fewer pictures that are sharp say more than many that are not.

    Down at once, up one step at a time, and each step up that soon fails makes the next try wait twice as long."""

    STEPS = (45, 30, 20, 15, 10)
    NEED = (2_500_000, 1_500_000, 1_000_000, 700_000, 0)     # the least bit/s for each
    CALM, PATIENT = 5, 60

    def __init__(self, now):
        self.step, self.wait, self._changed, self._raised, self._viewed = 0, self.CALM, now, -1e9, None
        self._busy = -1e9
        self._decode = 0

    @property
    def limit(self):
        return self.STEPS[self.step]

    def _down(self, now, step):
        if now - self._raised < 10:
            self.wait = min(self.PATIENT, self.wait * 2)
        self.step, self._changed = step, now

    def fit(self, now, target):
        """After every change of the bitrate, and now and then."""
        if target < self.NEED[self.step]:
            self._down(now, next(i for i, n in enumerate(self.NEED) if target >= n))
        elif self.step and now - max(self._changed, self._busy) > self.wait and target > 1.3 * self.NEED[self.step - 1] \
                and self._decode <= 2000 / self.STEPS[self.step - 1]:
            self.step, self._changed, self._raised = self.step - 1, now, now
        elif not self.step and now - self._changed > 60:
            self.wait = self.CALM

    def viewed(self, now, measures):
        """What the viewer said about its own work. A decoder may work on two pictures at once, but not on more."""
        since, self._viewed = min(10, now - self._viewed) if self._viewed is not None else 2, now
        self._decode = measures.get("decode_ms", 0)
        dropped = measures.get("dropped", 0)
        if self._decode > 2000 / self.limit or dropped >= 3 and dropped > .1 * (dropped + measures["fps"] * since):
            self._busy = now
            if self.step < len(self.STEPS) - 1 and now - self._changed > 1:
                self._down(now, self.step + 1)

    def busy(self, now):
        return now - self._busy < 3
