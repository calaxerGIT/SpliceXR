"""Temporary master-volume changes. Roll back locally if the phone disappears."""
import secrets
import threading


class VolumeSlide:
    def __init__(self, seconds=3):
        self.lock = threading.Lock()
        self.seconds = seconds
        self.timer = self.token = None

    def _arm(self):
        if self.timer:
            self.timer.cancel()
        timer = threading.Timer(self.seconds, lambda: self._expire(timer))
        timer.daemon = True
        self.timer = timer
        timer.start()

    def _expire(self, timer):
        with self.lock:
            if self.timer is timer:
                self._restore()

    def _clear(self):
        self.timer.cancel()
        self.timer = self.token = None

    def _restore(self):
        self.token = None
        try:
            if self.mixer.change("pc", self.start):
                self._clear()
                return
        except Exception:
            pass
        self._arm()  # a temporarily unavailable mixer must not lose the rollback

    def request(self, mixer, event):
        with self.lock:
            if event == {"slide": "begin"}:
                if self.timer:
                    self._restore()
                    if self.timer:
                        raise ValueError
                pc = mixer.listing()["pc"]
                self.mixer, self.start = mixer, pc["volume"]
                self.finished = False
                self.token = secrets.token_urlsafe(18)
                self._arm()
                return dict(token=self.token, **pc)
            op = event["slide"]
            if not self.token or event.get("token") != self.token:
                raise ValueError
            if op == "cancel":
                self._restore()
                return {}
            if op == "confirm" and self.finished:
                self._clear()
                return {}
            if self.finished:
                raise ValueError
            v = event.get("volume")
            if op not in ("move", "finish") or type(v) not in (float, int) or not 0 <= v <= 1:
                self._restore()
                raise ValueError
            try:
                if not mixer.change("pc", v):
                    raise ValueError
            except Exception:
                self._restore()
                raise
            # A lost reply to the final mixer write must still time out.
            self.finished = op == "finish"
            self._arm()
            return {}
