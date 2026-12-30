"""Who may help in one window, and how far. No AI is included or contacted: this is only the gate one would have to pass.

Off until somebody at the PC says yes, and off again after a restart or update. Each grant is for one window and one
level, runs out by itself, and can be taken back at any time:

    observe    see that one window
    suggest    also put suggestions in front of the owner, who accepts or dismisses them
    control    also click and scroll in that one window. Needs its own yes at the PC

The log holds times, levels and results, never what a window shows or what a suggestion says.
"""
import secrets
import threading
import time
from collections import deque

LEVELS = ("observe", "suggest", "control")
MOST, LONGEST = 3, 60            # grants at once, minutes
MOVES = ("move", "click", "right", "scroll")
PER_SECOND = 5
YIELD = 2.0                      # seconds the owner's own hand keeps an assistant's away


class Refused(Exception):
    def __init__(self, code, why):
        super().__init__(why)
        self.code = code


class Assist:
    def __init__(self, consent, tell=lambda state: None, look=None, act=None, alive=lambda window: True):
        """look(window) gives a JPEG. act(window, kind, x, y, dx, dy) uses the mouse in that window and nowhere else."""
        self._consent, self._tell, self._look, self._act, self._alive = consent, tell, look, act, alive
        self._lock = threading.RLock()
        self.enabled, self._grants, self._suggestions, self._log = False, {}, {}, deque(maxlen=200)
        self._questions = {}          # question at the PC: (grant, key) after a yes, until it is collected
        self._owner = -1e9
        self._round = 0      # raised by switching off and by taking everything back, so that a yes to an older question counts for nothing

    def note(self, grant, what, result):
        self._log.append(dict(at=round(time.time() * 1000), grant=grant, what=what, result=result))

    def _sweep(self):
        now = time.monotonic()
        for key in [k for k, g in self._grants.items() if now >= g["until"] or not self._alive(g["window"])]:
            self._end(key, "ran out")

    def _end(self, key, why):
        del self._grants[key]
        self._questions = {q: m for q, m in self._questions.items() if m[0] != key}
        self._suggestions = {k: s for k, s in self._suggestions.items() if s["grant"] != key}
        self.note(key, "end", why)

    def state(self):
        with self._lock:
            self._sweep()
            now = time.monotonic()
            return dict(enabled=self.enabled, levels=list(LEVELS), grants=[
                dict(id=k, name=g["name"], level=g["level"], window=g["window"], actions=g["actions"],
                     expires=g["expires"]) for k, g in self._grants.items() if now < g["until"]],
                suggestions=[dict(id=k, grant=s["grant"], text=s["text"], state=s["state"]) for k, s in self._suggestions.items()])

    def log(self):
        with self._lock:
            return list(self._log)

    def _changed(self):
        with self._lock:         # told in the order it happened
            self._tell(self.state())

    def enable(self):
        """Ask at the PC. The answer comes with the state."""
        with self._lock:
            mine = self._round

        def answer(yes):
            with self._lock:
                self.enabled = self.enabled or yes and mine == self._round
                self.note(None, "enable", "allowed" if yes else "denied")
            self._changed()
        key = self._consent.request("ai.enable", "Allow AI helpers to be connected from your phone until Splice XR restarts?\n\n"
                                    "They see nothing until you choose a window for them.", answer)
        if key is None:
            raise Refused("busy", "Another question is open on the PC.")
        return key

    def disable(self):
        with self._lock:
            self.enabled, self._round = False, self._round + 1
            for key in list(self._grants):
                self._end(key, "switched off")
            self.note(None, "disable", "done")
        self._changed()

    def grant(self, name, level, window, title, minutes):
        """Returns (grant, key) for observe and suggest. For control: (None, id of the question at the PC)."""
        if level not in LEVELS or type(minutes) not in (int, float) or not 0 < minutes <= LONGEST:
            raise ValueError("level or minutes")

        def make():
            key, secret = "ai_" + secrets.token_hex(6), secrets.token_urlsafe(24)
            self._grants[key] = dict(name=name, level=level, window=window, secret=secret, actions=0, recent=deque(maxlen=PER_SECOND),
                                     until=time.monotonic() + minutes * 60, expires=round((time.time() + minutes * 60) * 1000))
            self.note(key, "grant " + level, "allowed")
            return key, secret
        with self._lock:
            self._sweep()
            if not self.enabled:
                raise Refused("ai_disabled", "AI helpers are switched off.")
            if len(self._grants) >= MOST:
                raise Refused("limit", "Three helpers are connected already.")
            if level != "control":
                made, mine = make(), None
            else:
                made, mine = None, self._round
        if made:
            self._changed()
            return made

        def answer(yes):
            with self._lock:
                good = yes and self.enabled and mine == self._round and len(self._grants) < MOST and self._alive(window)
                if good:
                    self._questions[key] = make()
                else:
                    self.note(None, "grant control", "denied")
            self._changed()
        with self._lock:         # the answer waits for this, so it knows its question
            key = self._consent.request("ai.control", f"Allow the AI helper “{name}” to click and scroll in this window for {minutes:g} minutes?"
                                        f"\n\n{title[:80]}\n\nYou can stop it from your phone at any time.", answer)
            if key is None:
                raise Refused("busy", "Another question is open on the PC.")
            return None, key

    def collect(self, question):
        """The grant and key after a yes to control. They are handed out once."""
        with self._lock:
            self._sweep()
            made = self._questions.pop(question, None) if type(question) is str else None
            if not made:
                raise Refused("not_found", "There is no such grant.")
            return made

    def revoke(self, key=None):
        with self._lock:
            if key is not None and key not in self._grants:
                raise Refused("not_found", "There is no such grant.")
            if key is None:
                self._round += 1         # also whatever is being asked at the PC now
            for k in [key] if key else list(self._grants):
                self._end(k, "taken back")
        self._changed()

    def owner_moved(self):
        """The owner used the mouse from the phone, so an assistant has to wait."""
        self._owner = time.monotonic()

    def _use(self, key, secret, level):
        self._sweep()
        g = self._grants.get(key)
        if not self.enabled or not g or type(secret) is not str or not secrets.compare_digest(secret.encode(), g["secret"].encode()):
            raise Refused("not_granted", "This helper has no permission.")
        if LEVELS.index(g["level"]) < LEVELS.index(level):
            self.note(key, level, "refused: level")
            raise Refused("level", f"This helper may only {g['level']}.")
        now = time.monotonic()
        if len(g["recent"]) == PER_SECOND and now - g["recent"][0] < 1:
            raise Refused("slow_down", "Too many requests.")
        g["recent"].append(now)
        return g

    def observe(self, key, secret):
        with self._lock:
            window = self._use(key, secret, "observe")["window"]
        jpeg = self._look(window)
        with self._lock:
            if key not in self._grants:          # taken back while the picture was made
                raise Refused("not_granted", "This helper has no permission.")
            self.note(key, "observe", "done")
        return jpeg

    def suggest(self, key, secret, text):
        with self._lock:
            self._use(key, secret, "suggest")
            made = "sg_" + secrets.token_hex(6)
            self._suggestions[made] = dict(grant=key, text=text, state="open")
            while len(self._suggestions) > 20:
                self._suggestions.pop(next(iter(self._suggestions)))
            self.note(key, "suggest", "shown")
        self._changed()
        return made

    def answer(self, suggestion, accept):
        """The owner's answer. Accepting only says so: it does nothing by itself."""
        with self._lock:
            s = self._suggestions.get(suggestion)
            if not s or s["state"] != "open":
                raise Refused("not_found", "That suggestion is gone.")
            s["state"] = "accepted" if accept else "dismissed"
            self.note(s["grant"], "suggestion", s["state"])
        self._changed()

    def act(self, key, secret, kind, x, y, dx=0, dy=0):
        if kind not in MOVES:
            raise ValueError("kind")
        with self._lock:                 # held while it acts, so that nothing happens after revoke() has returned
            g = self._use(key, secret, "control")
            if time.monotonic() - self._owner < YIELD:
                self.note(key, kind, "refused: owner")
                raise Refused("owner_active", "The owner is using the mouse.")
            done = self._act(g["window"], kind, x, y, dx, dy)
            g["actions"] += 1
            self.note(key, kind, "done" if done is True else "refused: Windows")
        self._changed()
        if done is not True:
            raise Refused("blocked", "Windows did not accept that.")
