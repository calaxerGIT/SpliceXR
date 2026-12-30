"""Live state for the Halo page: named topics, each with one current value.

A subscriber gets the current value of its topics, then each change. Only the newest value of a topic waits
for a slow subscriber, so nothing ever builds up. Topics with a source are polled only while somebody listens.
"""
import json
import secrets
import threading
import time

MOST = 4         # subscribers at once
GATHER = .1      # seconds to wait after a poke, because changes come in groups
SETTLED = 30     # seconds. An older one may make room, as its phone may be long gone without a word


class Busy(Exception):
    pass


class Hub:
    def __init__(self):
        self.boot = secrets.token_hex(6)     # changes when the program restarts, so a page knows to start afresh
        self._cond = threading.Condition()
        self._now, self._seq, self._subs = {}, 0, []
        self._sources, self._running, self._poked = {}, set(), set()

    def source(self, topic, read, every):
        """read() gives the topic's value. It runs on a thread of its own, only while somebody listens.
        every: seconds between looks, or a function that gives them."""
        self._sources[topic] = read, every

    def poke(self, topic):
        """Look now instead of at the next turn. Quick, so it may be called from anywhere."""
        with self._cond:
            if topic in self._running:
                self._poked.add(topic)
                self._cond.notify_all()

    def topics(self):
        return sorted({*self._sources, *self._now})

    def publish(self, topic, value):
        """Tell everybody, unless nothing changed."""
        text = json.dumps(value, sort_keys=True)
        with self._cond:
            was = self._now.get(topic)
            if was and was[1] == text:
                return False
            self._seq += 1
            self._now[topic] = self._seq, text, value, time.time()
            self._cond.notify_all()
            return True

    def refresh(self, topic):
        """Read a source right now, for example after a command that changes it."""
        read = self._sources[topic][0]
        value = read()
        self.publish(topic, value)
        return value

    def item(self, topic):
        with self._cond:
            now = self._now.get(topic)
        return now and dict(topic=topic, seq=now[0], at=round(now[3] * 1000), data=now[2])

    def _wanted(self, topic):
        return any(topic in s._topics for s in self._subs)

    def _poll(self, topic):
        read, every = self._sources[topic]
        while True:
            with self._cond:
                if not self._wanted(topic):
                    self._running.discard(topic)
                    self._poked.discard(topic)
                    return
                self._poked.discard(topic)       # before the look, so that a change during it counts again
            try:
                self.publish(topic, read())
            except Exception as e:      # one broken source must not end the others, nor itself
                self.publish(topic, {"error": type(e).__name__})
            with self._cond:
                self._cond.wait_for(lambda: not self._wanted(topic) or topic in self._poked, every() if callable(every) else every)
                poked = topic in self._poked
            if poked:
                time.sleep(GATHER)

    def listen(self, topics, beat=5.0, viewer=None):
        """An iterator that gives items for ever, and None after `beat` seconds without one. close() it.
        viewer: a page that names itself has one, so its next one takes the place of the one before."""
        mine = frozenset(topics)
        with self._cond:
            for old in [s for s in self._subs if viewer and s.viewer == viewer]:
                old.close()
            if len(self._subs) >= MOST:
                if time.monotonic() - self._subs[0].began < SETTLED:
                    raise Busy
                self._subs[0].close()
            made = Listener(self, mine, beat, viewer)
            self._subs.append(made)
            for topic in mine & set(self._sources):
                if topic not in self._running:
                    self._running.add(topic)
                    self._now.pop(topic, None)      # it was not kept up to date while nobody listened
                    threading.Thread(target=self._poll, args=(topic,), name="halo " + topic, daemon=True).start()
        return made


class Listener:
    """One subscriber. A class and not a generator, because closing a generator that never began runs nothing."""

    def __init__(self, hub, topics, beat, viewer=None):
        self.viewer, self.began = viewer, time.monotonic()
        self._hub, self._topics, self._beat, self._seen, self._ready, self._open = hub, topics, beat, {}, [], True

    def __iter__(self):
        return self

    def _news(self):
        now = self._hub._now
        return [t for t in self._topics if t in now and now[t][0] > self._seen.get(t, 0)]

    def __next__(self):
        if not self._ready:
            with self._hub._cond:
                self._hub._cond.wait_for(lambda: not self._open or self._news(), self._beat)
                self._ready = sorted((self._hub._now[t][0], t) for t in self._news())
        if not self._open:          # another one took its place
            raise StopIteration
        if not self._ready:
            return None
        _, topic = self._ready.pop(0)
        item = self._hub.item(topic)         # the newest, also when it changed since the last line went out
        self._seen[topic] = item["seq"]
        return item

    def close(self):
        with self._hub._cond:
            if self._open:
                self._open = False
                self._hub._subs.remove(self)
                self._hub._cond.notify_all()
