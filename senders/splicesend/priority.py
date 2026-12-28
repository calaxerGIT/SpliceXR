"""Which slot the viewer is concentrating on, from GET /priority (relay v0.5 and later).

This is only a hint about where to spend frames. It must never decide where input goes.
Any error, an older relay, or null means no preference.
"""
import http.client
import json
import threading


class Priority:
    def __init__(self, port=8765, interval=1.0):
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
