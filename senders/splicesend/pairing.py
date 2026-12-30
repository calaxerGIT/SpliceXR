"""Devices the owner approved at this PC, one by one. It comes on top of the login and never replaces it.

A device keeps a random key in a cookie that scripts cannot read. This PC keeps only its hash. Until the owner
asks for it ("require"), devices that are not paired go on working. Loosening it again is asked at the PC.
"""
import hashlib
import re
import secrets
import time

from .assist import Refused
from .store import flag, ident, only, text

COOKIE = "__Host-splice-device"
FORM = re.compile(rf"(?:^|;)\s*{COOKIE}=([0-9a-f]{{12}})\.([A-Za-z0-9_-]{{43}})\s*(?=;|$)")
MOST = 16
REST = 30            # seconds after a no before the next question, so that nobody is worn down
ROUTES = ("pairing", "pairing/ask", "pairing/revoke", "pairing/require")
OPEN = ("pairing", "pairing/ask")       # what a device that is not paired may still do


def digest(key):
    return hashlib.sha256(key.encode()).hexdigest()


class Pairing:
    def __init__(self, store, consent=None, tell=lambda state: None, dropped=lambda: None):
        """tell(state) hears each change. dropped() must end what a device without a right may still hold."""
        self._store, self._consent, self._tell, self._dropped = store, consent, tell, dropped
        self._seen, self._refused = {}, -1e9

    def required(self):
        return self._store.get("paired_only")

    def _devices(self):
        return [d for d in self._store.get("devices") if type(d) is dict and all(type(d.get(k)) is str for k in ("id", "name", "hash"))]

    def who(self, headers):
        """The id of the paired device that asks, or None."""
        found = [m for h in headers.get_all("Cookie", []) for m in FORM.findall(h)]
        if len(found) != 1:
            return None
        key, given = found[0][0], digest(found[0][1])
        if not any(d["id"] == key and secrets.compare_digest(d["hash"], given) for d in self._devices()):
            return None
        self._seen[key] = round(time.time() * 1000)
        return key

    def lets(self, headers):
        return not self.required() or self.who(headers) is not None

    def state(self):
        """For the pairing topic. seen: since the program started."""
        return dict(required=self.required(), devices=[
            dict(id=d["id"], name=d["name"], added=d.get("added"), seen=self._seen.get(d["id"])) for d in self._devices()])

    def _changed(self, dropped=False):
        if dropped:
            self._dropped()
        self._tell(self.state())

    def _question(self, what, words, done):
        if time.monotonic() - self._refused < REST:
            raise Refused("slow_down", "The PC has just said no. Wait half a minute.")

        def answered(yes):
            if yes:
                done()
            else:
                self._refused = time.monotonic()
        asked = self._consent.request(what, words, answered)
        if asked is None:
            raise Refused("busy", "Another question is open on the PC.")
        return asked

    def answer(self, route, body, headers):
        """(data, Set-Cookie or None)"""
        me = self.who(headers)
        if route == "pairing":
            only(body, ())
            state = self.state()
            return dict(state, this=me, devices=state["devices"] if self.lets(headers) else []), None
        if route == "pairing/ask":
            only(body, ("name",))
            name = text(body["name"], 40)
            if me:
                return dict(consent=None, id=me, code=None), None
            if len(self._devices()) >= MOST:
                raise Refused("limit", "Sixteen devices are paired. Remove one first.")
            new, key, code = secrets.token_hex(6), secrets.token_urlsafe(32), f"{secrets.randbelow(10_000):04}"
            entry = dict(id=new, name=name, hash=digest(key), added=round(time.time() * 1000))

            def add():
                self._store.pair(entry)
                self._changed()
            asked = self._question("pairing.ask", "Pair this device with your PC? Choose OK only if you asked for it just now "
                                                  f"and it shows the same number.\n\n{name}\nNumber: {code}", add)
            cookie = f"{COOKIE}={new}.{key}; Path=/; Max-Age=34560000; Secure; HttpOnly; SameSite=Strict"
            return dict(consent=asked, id=new, code=code), cookie
        if route == "pairing/revoke":
            only(body, ("id",))
            self._store.unpair(ident(body["id"]))
            self._seen.pop(body["id"], None)
            self._changed(True)
            return {}, None
        only(body, ("on",))
        on = flag(body["on"])
        if on == self.required():
            return dict(consent=None, required=on), None
        if on:
            if not me:
                raise Refused("not_paired", "Pair this device first, or it would lock itself out.")
            self._store.paired_only(True)
            self._changed(True)
            return dict(consent=None, required=True), None

        def loosen():
            self._store.paired_only(False)
            self._changed()
        return dict(consent=self._question("pairing.require", "Let devices in that are not paired? They still need your Tailscale account.",
                                           loosen), required=True), None
