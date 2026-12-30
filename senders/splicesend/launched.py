"""From starting an approved app to its window, so that the page can go on to stream it.

The page learns a window's id only when that window is on a shared monitor. Otherwise it hears "elsewhere".
"""
import threading
import time

LONGEST = 15        # seconds a window may take
LOOK = .2
SETTLED = .4        # seconds a window must stay: the first one is often a splash screen
SMALL = 2.5         # a small one is more often a splash screen
NOTHING = dict(id=None, state="none", window=None, slot=None)


class Launches:
    def __init__(self, catalog, apps, tell=lambda now: None, longest=LONGEST, look=LOOK, settled=SETTLED, small=SMALL):
        """tell(now) hears each change: {id, state: "starting", "open", "elsewhere" or "none", window, slot}."""
        self._catalog, self._apps, self._tell = catalog, apps, tell
        self._longest, self._look, self._settled, self._small = longest, look, settled, small
        self._cond, self._now = threading.Condition(), {}

    def _mine(self, app):
        return {w["key"]: w for w in self._apps.everything() if self._catalog.owner(w["aumid"], w["icon"]) == app}

    def _set(self, app, **now):
        now = dict(NOTHING, id=app, **now)
        with self._cond:
            self._now[app] = now
            self._cond.notify_all()
        self._tell(now)

    def start(self, app, wait=0):
        """{started, state, window, slot}. A second tap does not start it twice, but gets the same window."""
        before = self._mine(app)
        started = self._catalog.launch(app)
        if started:
            self._set(app, state="starting")
            threading.Thread(target=self._watch, args=(app, before), name="launch", daemon=True).start()
        with self._cond:
            self._cond.wait_for(lambda: self._now.get(app, NOTHING)["state"] != "starting", wait)
            now = self._now.get(app, NOTHING)
        return dict(started=started, state=now["state"], window=now["window"], slot=now["slot"])

    def _found(self, app, before):
        """The window that opened, or the one from before that the app brought back. None if there is neither."""
        end, since, mine = time.monotonic() + self._longest, {}, {}
        while time.monotonic() < end:
            mine, now = self._mine(app), time.monotonic()
            since = {key: since.get(key, now) for key in mine}
            for key, w in mine.items():
                was = before.get(key)
                changed = was is None or was["minimized"] and not w["minimized"] or w["front"] and not was["front"]
                if changed and now - since[key] >= (self._small if w["small"] and was is None else self._settled):
                    return key
            time.sleep(self._look)
        front = [key for key, w in mine.items() if w["front"]]
        return front[0] if front else next(iter(mine)) if len(mine) == 1 else None     # it was open, and stayed as it was

    def _watch(self, app, before):
        made = dict(state="none")
        try:
            key = self._found(app, before)
            if key:
                card = next((c for c in self._apps.listing() if self._apps.key(c["id"]) == key), None)
                made = dict(state="open", window=card["id"], slot=card["slot"]) if card else dict(state="elsewhere")
        except Exception:        # the monitors changed, for example: the app still started
            pass
        self._set(app, **made)
