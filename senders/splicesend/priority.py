"""Which slot the viewer is concentrating on, from GET /priority (relay v0.5 and later).

This is only a hint about where to spend frames. It must never decide where input goes.
Any error, an older relay, or null means no preference.

Budget divides the capture time. Taking pictures of several windows at once makes each of them slower, so
the selected screen goes first and the others share what it can spare.
"""
import http.client
import json
import threading
import time
from collections import deque


class Priority:
    def __init__(self, port=8765, interval=.4):
        self.port, self.interval, self.slot = port, interval, None
        self._halt = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="priority", daemon=True)

    def ask(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=.5)
        try:
            c.request("GET", "/priority")
            r = c.getresponse()
            slot = json.loads(r.read(256))["slot"] if r.status == 200 else None
            return slot if type(slot) is int and 0 <= slot < 11 else None   # from 5 on: the starter's window screens
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
            return None
        finally:
            c.close()

    def _loop(self):
        while not self._halt.is_set():
            self.slot = self.ask()
            self._halt.wait(self.interval)

    def start(self):
        self._thread.start()
        return self

    def stop(self):
        self._halt.set()
        self._thread.join(2)


class Use:
    """What taking pictures of one screen has cost lately."""

    def __init__(self):
        self.grabs, self.changes = deque(maxlen=60), deque(maxlen=8)
        self.usual = None      # its time from one picture to the next when nothing disturbs it

    def moving(self, now):
        """3 of the last 8, because a film has fewer pictures than are taken. Typing changes fewer."""
        return sum(self.changes) >= 3 and now-self.grabs[-1][0] < 1

    def cost(self):
        return sum(s for _, s in self.grabs)/len(self.grabs) if self.grabs else .035

    def gaps(self, last):
        """The times between the last few, shortest first."""
        at = [t for t, _ in self.grabs][-last-1:]
        return sorted(b-a for a, b in zip(at, at[1:]))

    def behind(self, full, limit):
        """Whether pictures come more slowly than they do undisturbed."""
        gaps, now = self.gaps(30), self.gaps(12)[6]
        # At first the quicker ones, which nothing got in the way of even while others were busy.
        self.usual = min(self.usual or gaps[len(gaps)//5], now)
        return now > limit*max(full, self.usual)


class Budget:
    """How often each screen's picture is taken.

    1. Selected by any viewer, or just clicked or scrolled on from the phone: as often as the target.
    2. Visible elsewhere: while nothing selected moves, up to the background rate. While something does, they
       share `share`, a part of each second, by size on the screen and by whether they move themselves.
    3. Out of sight: just enough to keep the relay from dropping them.

    share follows what the selected screen really gets. When it falls behind what it manages undisturbed,
    the others get less at once. It grows back in small steps, and each step that turns out to be too much
    doubles the wait before the next, so that it does not swing. If it is still behind once the others have
    next to nothing, they are not the reason: its window has become larger, say. That is its new usual, and
    the others start again.
    """
    FIRST, MOST, LEAST = .25, 1.5, .03      # above 1 when several pictures can be taken at once
    STEP, CUT = 1.25, .6
    BEHIND = 1.15           # this much slower than undisturbed is too slow
    CALM, PATIENT = 2, 16   # seconds between steps up, at first and at most
    HIDDEN = .6             # seconds. Below stream.MAX_AGE, so that one lost picture does not cost the feed

    def __init__(self, asked):
        self.asked, self.share, self.wait = asked, self.FIRST, self.CALM
        self._lock, self._use = threading.Lock(), {}
        self._checked = self._since = self._raised = self._cut = -1e9

    def took(self, slot, began, seconds, new):
        """A picture was taken. new: it differs from the one before."""
        with self._lock:
            use = self._use.get(slot)
            if not use or began-use.grabs[-1][0] > 2:    # after a rest it may be another window
                use = self._use[slot] = Use()
            use.grabs.append((began, seconds))
            use.changes.append(new)

    def pace(self, slot, full, background):
        """Seconds from one picture to the next. full, background: for the first two groups above."""
        if self.asked.selected(slot) or self.asked.touched(slot):
            return full
        now = time.monotonic()
        when, gap = self.asked.get(slot, (-1e9, 1e9))
        if now-when > 3 or not self.asked.size(slot):
            return self.HIDDEN
        with self._lock:
            pause = max(background, gap)
            first = [s for s in self._use if self.asked.selected(s) or self.asked.touched(s)]
            busy = [self._use[s] for s in first if self._use[s].moving(now)]
            touched = self.asked.touched()
            if busy:
                self._adjust(now, busy, full)
            if busy or touched:
                weight = {s: self.asked.size(s)*(1 if u.moving(now) else .25) for s, u in self._use.items()
                          if s not in first and now-self.asked.get(s, (-1e9, 0))[0] < 3}
                mine = weight.get(slot, 0)/(sum(weight.values()) or 1)
                # An answer to the owner's hand is one picture. It should not wait behind another one.
                share = min(self.share, self.FIRST/2) if touched else self.share
                pause = max(pause, self._use[slot].cost()/(share*mine) if mine else self.HIDDEN)
        return min(self.HIDDEN, pause)

    def _adjust(self, now, busy, full):
        if now-self._checked < .5:
            return
        if now-self._checked > 2:       # it has only just begun to move
            self._since = now
        self._checked = now
        late = [u for u in busy if len(u.grabs) >= 13 and now-u.grabs[-13][0] < 2 and u.behind(full, self.BEHIND)]
        if late:
            if now-self._cut < 1:       # the last cut has to show first
                return
            if self.share <= self.LEAST:
                for u in late:
                    u.usual = u.gaps(12)[6]
                self.share, self.wait, self._cut, self._since = self.FIRST, self.CALM, now, now
                return
            if now-self._raised < 3:
                self.wait = min(self.PATIENT, self.wait*2)
            self.share, self._cut, self._since = max(self.LEAST, self.share*self.CUT), now, now
        elif now-self._since > self.wait and self.share < self.MOST:
            self.share = min(self.MOST, self.share*self.STEP)
            self._raised = self._since = now
            if now-self._cut > 60:
                self.wait = self.CALM
