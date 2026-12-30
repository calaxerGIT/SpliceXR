"""The Halo interface: POST /halo/v1/<route>, described in docs/halo-contract.md.

phone.py checks who asks, the same way as for the mouse, before anything here runs. Every answer has one shape:
{"ok": true, "data": ...} or {"ok": false, "error": {"code", "message", "retry"}}.
"""
import base64
import json
import re
import threading
import time

from .assist import Assist, Refused
from .catalog import Catalog, NotApproved
from .consent import Consent
from .events import Busy, Hub
from .health import LEVELS, VIEWER, Health
from .launched import NOTHING, Launches
from .media import Media, MediaError
from .monitors import CaptureError
from .pairing import ROUTES, Pairing
from .sound import SoundError
from .store import Conflict, Full, Store, Unusable, number, only, text
from .sunshine import Sunshine
from .thumbs import Thumbs

VERSION = 1
PREFIX = "/halo/v1/"
LONGEST = 262_144
STATUS = dict(bad_request=400, forbidden=403, not_approved=403, not_granted=403, not_paired=403, level=403, ai_disabled=403, not_found=404,
              conflict=409, busy=409, blocked=409, limit=409, unavailable=409, not_supported=409, owner_active=409, slow_down=429, failed=500, timed_out=504)
RETRY = ("busy", "slow_down", "owner_active", "failed")
SLOTS = {0: "monitor", 1: "monitor", 2: "monitor", 3: "linux", 4: "phone", 5: "program", **dict.fromkeys(range(6, 11), "window")}


class Problem(Exception):
    def __init__(self, code, why, **more):
        super().__init__(why)
        self.code, self.more = code, more


def data(value=None):
    return 200, dict(ok=True, data={} if value is None else value)


def problem(code, why, **more):
    return STATUS[code], dict(ok=False, error=dict(code=code, message=why, retry=code in RETRY, **more))


class Lease:
    """The one panel, and the one hand, that input goes to. The newest choice wins."""

    LASTS = 10       # seconds without input or a renewal

    def __init__(self, let_go=lambda: None):
        self._lock, self._now, self._let_go = threading.RLock(), None, let_go

    def choose(self, viewer, slot, hand=None):
        with self._lock:
            was = self._live()
            self._now = None if slot is None else dict(viewer=viewer, slot=slot, hand=hand, until=time.monotonic() + self.LASTS)
            changed = (was and (was["viewer"], was["slot"], was["hand"])) != (self._now and (viewer, slot, hand))
            if changed:
                self._let_go()       # a button held on the panel before must not stay down

    def drop(self, slot):
        """The panel is gone. Another window may get its number, and nobody has chosen that one."""
        with self._lock:
            if self._now and self._now["slot"] == slot:
                self._now = None

    def use(self, viewer, slot, hand, do):
        """(why not, None) or (None, do()). Nobody can choose another panel between the check and the input."""
        with self._lock:
            why = self.refuses(viewer, slot, hand)
            return (why, None) if why else (None, do())

    def _live(self):
        return self._now if self._now and time.monotonic() < self._now["until"] else None

    def slot(self):
        """Without the lock, because the network's thread asks and must not wait for a click to finish."""
        now = self._now
        return now["slot"] if now and time.monotonic() < now["until"] else None

    def state(self):
        with self._lock:
            now = self._live()
            return dict(viewer=now and now["viewer"], slot=now and now["slot"], hand=now and now["hand"])

    def refuses(self, viewer, slot, hand=None):
        """Why this input may not go through, or None. Only for viewers that name themselves; older pages do not."""
        with self._lock:
            now = self._live()
            if now is None or now["viewer"] != viewer:
                return "not_selected"
            if now["slot"] != slot:
                return "other_panel"
            if now["hand"] and hand != now["hand"]:
                return "other_hand"
            now["until"] = time.monotonic() + self.LASTS
            return None


class Halo:
    def __init__(self, srv, store=None, catalog=None, media=None, consent=None, machine=None, sunshine=None):
        self.srv, self.hub = srv, Hub()
        self.sunshine = sunshine or Sunshine()
        self.store = store or Store()
        self.consent = consent or Consent(freeze=lambda on: srv.mouse and srv.mouse.freeze(on))
        self.consent._tell = lambda state: self.hub.publish("consent", state)
        self.catalog = catalog if catalog is not None else Catalog(self.store) if srv.apps else None
        # What is playing is part of the "sound" permission, like the wrist player.
        self.media = media if media is not None else Media(mixer=srv.mixer) if srv.music else None
        self.health = Health(srv.speed.now, lambda: [s for source in srv.speed.sources for s in source()], machine,
                             lambda: srv.video)
        self.assist = Assist(self.consent, lambda state: self.hub.publish("ai", state), self._look, self._act, self._alive)
        self.lease = Lease(lambda: srv.mouse and srv.mouse.release())
        self._telling = threading.RLock()
        self.pairing = srv.pairing = Pairing(self.store, self.consent, lambda state: self.hub.publish("pairing", state), self._dropped)
        if srv.popouts:
            srv.popouts.closed = self.lease.drop
        if srv.video:
            srv.video.chosen = self.lease.slot
        for topic, read, every in (("ai", self.assist.state, 1), ("input", self.lease.state, 1), ("streams", self._streams, 1),
                                   ("health", self.health.read, 1), ("devices", self._devices, 2)):
            self.hub.source(topic, read, every)
        if srv.apps:
            self.hub.source("windows", self._windows, 1)
            self.hub.source("apps", self._running, 2)
            self.hub.publish("launch", NOTHING)
            self.launches, self.thumbs = Launches(self.catalog, srv.apps, self._launched), Thumbs(srv.apps)
        if self.media:
            self.media.on_change(lambda: self.hub.poke("media"))
            self.hub.source("media", self._media, self.media.every)
        self.hub.publish("consent", self.consent.state)
        self.hub.publish("ai", self.assist.state())
        self.hub.publish("input", self.lease.state())
        for topic in ("workspaces", "shortcuts", "prefs"):
            self._say(topic)
        self.hub.publish("pairing", self.pairing.state())
        self.routes = {name[3:].replace("__", "/"): getattr(self, name) for name in dir(self) if name.startswith("do_")}

    def _say(self, topic):
        with self._telling:      # read and told in one go, so that an older value never comes last
            self.hub.publish(topic, self.store.workspaces() if topic == "workspaces" else self.store.get(topic))

    # Called by phone.py
    def answer(self, route, body, do=None):
        """(HTTP status, JSON object)"""
        do = do or self.routes.get(route)
        if do is None:
            return problem("not_found", "There is no such route.")
        try:
            if type(body) is not dict:
                raise ValueError("an object")
            return data(do(body))
        except (Problem, Refused, MediaError) as e:
            return problem(e.code, str(e), **getattr(e, "more", {}))
        except Conflict as e:
            return problem("conflict", "It was changed somewhere else.", current=e.current)
        except Full as e:
            return problem("limit", str(e))
        except Unusable as e:
            return problem("unavailable", str(e))
        except NotApproved:
            return problem("not_approved", "Approve this app on the PC first.")
        except KeyError:
            return problem("not_found", "That is not there any more.")
        except (ValueError, TypeError) as e:
            return problem("bad_request", f"Not understood: {e}")
        except (CaptureError, SoundError) as e:
            return problem("blocked", str(e))
        except OSError as e:
            return problem("failed", "Windows refused." if not e.args or type(e.args[0]) is int else str(e))
        except Exception as e:       # the page always gets an answer. Only the kind is told: the text may hold a path
            return problem("failed", f"Something went wrong on the PC ({type(e).__name__}).")

    def listen(self, body):
        """The events for one page: a generator, or an answer like answer()'s."""
        try:
            only(body, ("topics",), ("viewer",))
            topics, viewer = body["topics"], body.get("viewer")
            if viewer is not None and (type(viewer) is not str or not VIEWER.fullmatch(viewer)):
                raise ValueError("viewer")
            if type(topics) is not list or not topics or not all(type(t) is str for t in topics):
                raise ValueError("topics")
            if unknown := sorted(set(topics) - set(self.hub.topics())):
                return problem("unavailable", "Not offered on this PC: " + ", ".join(t[:20] for t in unknown[:5]))
            return self.hub.listen(topics, viewer=viewer)
        except Busy:
            return problem("busy", "Too many pages are listening.")
        except (ValueError, TypeError) as e:
            return problem("bad_request", f"Not understood: {e}")

    # Parts
    def _dropped(self):
        """A device lost its right: end what it may hold. Events and sound look for themselves."""
        self.lease.choose(None, None)
        if self.srv.mouse:
            self.srv.mouse.release()
        if self.srv.video:
            for s in self.srv.video.sessions():
                self.srv.video.stop(s.viewer)

    def _need(self, part, why):
        if not part:
            raise Problem("unavailable", why)
        return part

    def _control(self):
        self._need(self.srv.apps, "Control was not chosen on this PC.")
        if self.srv.mouse.admin:
            raise Problem("forbidden", "Run the PC sender without administrator rights to open programs.")

    def _cards(self):
        cards = self.srv.apps.listing()
        return self.srv.popouts.mark(cards) if self.srv.popouts else cards

    def _windows(self):
        return dict(windows=self._cards(), streamed=self.srv.popouts.listing() if self.srv.popouts else [])

    def _aumid(self, card):
        key, ask = self.srv.apps.key(card["id"]), getattr(self.srv.apps.desktop, "aumid", None)
        return key and ask and ask(*key)

    def _running(self):
        everything = self.srv.apps.everything()
        return dict(running=sorted(self.catalog.running(everything)), approved=self.store.get("approved"))

    def _launched(self, now):
        self.hub.publish("launch", now)
        self.hub.poke("windows")
        self.hub.poke("apps")

    def _live(self, slot):
        if slot in self.srv.desk.asked.resting:     # nobody asked for a while, so it waits for somebody
            return True
        if slot < 5:
            return self.srv.desk.snapshot(slot)["live"] is not None
        if slot == 5:
            return bool(self.srv.side and self.srv.side.fresh())
        return False

    def _streams(self):
        out = {o["slot"]: o for o in (self.srv.popouts.listing() if self.srv.popouts else [])}
        asked, made = self.srv.desk.asked, []
        for slot, kind in SLOTS.items():
            if slot < 5 or slot == 5 and self.srv.side:
                made.append(dict(slot=slot, kind=kind, label=None, live=self._live(slot), selected=asked.selected(slot)))
            elif slot in out:
                feed = self.srv.popouts.feed(slot)
                made.append(dict(slot=slot, kind=kind, label=out[slot]["label"], live=bool(feed and feed.fresh()) or slot in asked.resting, selected=asked.selected(slot)))
        return dict(streams=made)

    def _devices(self):
        """What programs and screens belong to. Only this PC has a program list; the others send pictures."""
        return dict(devices=[
            dict(id="pc", kind="windows", online=True, slots=[0, 1, 2] + ([5] if self.srv.side else []) + [6, 7, 8, 9, 10], apps=bool(self.srv.apps),
                 sunshine=self.sunshine.read()),
            dict(id="linux", kind="linux", online=self._live(3), slots=[3], apps=False),
            dict(id="phone", kind="phone", online=self._live(4), slots=[4], apps=False)])

    def _media(self):
        try:
            return self.media.read()
        except MediaError as e:
            return dict(sessions=[], error=dict(code=e.code, message=str(e)))
        except OSError:          # also a player that does not answer in time
            return dict(sessions=[], error=dict(code="failed", message="Windows did not say what is playing."))

    # For the assistant's gate
    def _alive(self, window):
        try:
            self.srv.apps.resolve(window)
            return True
        except CaptureError:
            return False

    def _look(self, window):
        return self.srv.apps.preview(window)

    def _slot(self, window):
        return next((c.get("out") for c in self._cards() if c["id"] == window), None)

    def _act(self, window, kind, x, y, dx, dy):
        slot = self._slot(window)
        if slot is None:         # only a streamed window is checked for being the one that gets the click
            raise Refused("unavailable", "Stream this window first.")
        return self.srv.mouse.act(slot, kind, x, y, dx, dy)

    # Routes. "__" in a name is "/" in the address.
    def do_hello(self, e):
        only(e, ())
        srv, no = self.srv, "Control was not chosen on this PC."
        def can(part, why):     # noqa: E306
            return dict(available=bool(part), why=None if part else why)
        return dict(
            version=VERSION, boot=self.hub.boot, topics=self.hub.topics(), routes=sorted([*self.routes, *ROUTES, "events"]),
            can=dict(input=can(srv.mouse, no), apps=can(srv.apps, no), window_streams=can(srv.popouts, no),
                     media=can(self.media, "Sound was not allowed on this PC."), mixer=can(srv.mixer, "Sound was not allowed on this PC."),
                     sound=can(srv.sound, "Sound was not allowed on this PC."), clipboard=can(srv.clip, "The clipboard was not allowed on this PC."),
                     webrtc=can(srv.video, "Video was not started on this PC (--video)."), ai=can(srv.apps, no)),
            limits=dict(body=LONGEST, window_streams=5, listeners=4, panels=32, workspaces=24), levels=list(LEVELS))

    def do_state(self, e):
        """The same values as events, once."""
        only(e, ("topics",))
        if type(e["topics"]) is not list or not set(e["topics"]) <= set(self.hub.topics()):
            raise ValueError("topics")
        made = {}
        for t in e["topics"]:
            if t in self.hub._sources:
                self.hub.refresh(t)
            made[t] = self.hub.item(t)
        return made

    def do_apps(self, e):
        only(e, (), ("refresh",))
        self._need(self.srv.apps, "Control was not chosen on this PC.")
        cards = self._cards()
        everything = self.srv.apps.everything()
        return dict(self.catalog.listing(cards, self._aumid, e.get("refresh") is True, everything), device="pc", windows=cards)

    def do_apps__icon(self, e):
        only(e, ("id",))
        png = self._need(self.catalog, "Control was not chosen on this PC.").icon(e["id"])
        return dict(png=png and base64.b64encode(png).decode())

    def do_apps__approve(self, e):
        """Asks at the PC. The answer comes on the consent topic."""
        only(e, ("id",))
        self._control()
        key = e["id"]
        name = self.catalog.one(key)[0]
        if key in self.store.get("approved"):
            return dict(consent=None, approved=True)
        asked = self.consent.request("apps.approve", f"Allow your phone to start this program from a shortcut, now and later?\n\n{name}",
                                     lambda yes: yes and self.catalog.approve(key, True))
        if asked is None:
            raise Problem("busy", "Another question is open on the PC.")
        return dict(consent=asked, approved=False)

    def do_apps__revoke(self, e):
        only(e, ("id",))
        if type(e["id"]) is not str:
            raise ValueError("id")
        self._need(self.catalog, "Control was not chosen on this PC.").approve(e["id"], False)

    def do_apps__launch(self, e):
        """wait: seconds to wait for its window, 0 if not given. The launch topic tells the same without waiting."""
        only(e, ("id",), ("wait",))
        self._control()
        self.catalog.one(e["id"])
        return self.launches.start(e["id"], number(e.get("wait", 0), 0, 15))

    def do_windows(self, e):
        only(e, ())
        self._need(self.srv.apps, "Control was not chosen on this PC.")
        return self._windows()

    def _window(self, e):
        only(e, ("id",))
        self._need(self.srv.apps, "Control was not chosen on this PC.")
        if type(e["id"]) is not str:
            raise ValueError("id")
        return e["id"]

    def do_windows__focus(self, e):
        """Bring it to the front, restored if it was minimized."""
        window = self._window(e)
        self.srv.mouse.release()
        return dict(slot=self.srv.apps.focus(window))

    def do_windows__restore(self, e):
        """Only un-minimize it. Unlike focus it does not fail when Windows keeps another window in front."""
        window = self._window(e)
        self.srv.mouse.release()
        card = self.srv.apps.restore(window)
        self.hub.poke("windows")
        return dict(window=card)

    def do_windows__thumbnail(self, e):
        """jpeg is null when tag is still the newest."""
        only(e, ("id",), ("tag",))
        window = self._window(dict(id=e["id"]))
        jpeg, tag, age = self.thumbs.get(window)
        return dict(jpeg=None if e.get("tag") == tag else base64.b64encode(jpeg).decode(), tag=tag, age=round(age, 1))

    def do_windows__stream(self, e):
        window = self._window(e)
        try:
            return self._need(self.srv.popouts, "Not offered here.").open(window)
        except CaptureError as x:
            if str(x) == "full":
                raise Problem("limit", "Five windows are streamed already.") from None
            raise

    def do_windows__unstream(self, e):
        only(e, ("slot",))
        if type(e["slot"]) is not int:
            raise ValueError("slot")
        return dict(closed=self._need(self.srv.popouts, "Not offered here.").close(e["slot"]))

    def do_streams__report(self, e):
        only(e, ("viewer", "slot", "measures"))
        if type(e["slot"]) is not int or e["slot"] not in SLOTS:
            raise ValueError("slot")
        now = self.lease.state()
        chosen = self.srv.desk.asked.selected if now["viewer"] != e["viewer"] else lambda slot: slot == now["slot"]
        return self.health.report(e["viewer"], e["slot"], e["measures"], chosen)

    def do_input__select(self, e):
        only(e, ("viewer", "slot"), ("hand",))
        self._need(self.srv.mouse, "Control was not chosen on this PC.")
        if type(e["viewer"]) is not str or not VIEWER.fullmatch(e["viewer"]) or e.get("hand") not in (None, "left", "right"):
            raise ValueError("viewer or hand")
        if e["slot"] is not None and (type(e["slot"]) is not int or e["slot"] not in SLOTS):
            raise ValueError("slot")
        self.lease.choose(e["viewer"], e["slot"], e.get("hand"))
        state = self.lease.state()
        self.hub.publish("input", state)
        return state

    def _players(self):
        return self._need(self.media, "Sound was not allowed on this PC.")

    def do_media(self, e):
        only(e, ())
        self._players()
        return self.media.read()

    def do_media__art(self, e):
        only(e, ("id",))
        art = self._players().art(e["id"] if type(e["id"]) is str else "")
        if not art:
            raise KeyError
        return dict(url=art)

    def do_media__command(self, e):
        only(e, ("session", "action"), ("value",))
        try:
            self._players().command(e["session"], e["action"], e.get("value"))
        except TimeoutError:         # it may still happen, so asking again could skip two tracks
            raise Problem("timed_out", "The player did not answer in time.") from None
        try:
            self.hub.refresh("media")
        except Exception:            # the command itself worked, and the topic follows by itself
            pass

    def do_shortcuts(self, e):
        only(e, (), ("set",))
        if "set" in e:
            self.store.shortcuts(e["set"])
            self._say("shortcuts")
        return dict(shortcuts=self.store.get("shortcuts"))

    def do_prefs(self, e):
        only(e, (), ("set",))
        if "set" in e:
            self.store.prefs(e["set"])
            self._say("prefs")
        return dict(prefs=self.store.get("prefs"))

    def _told(self, result):
        self._say("workspaces")
        return result

    def do_workspaces(self, e):
        only(e, ())
        return self.store.workspaces()

    def do_workspaces__get(self, e):
        only(e, ("id",))
        return self.store.workspace(e["id"])

    def do_workspaces__save(self, e):
        return self._told(self.store.save(e))

    def do_workspaces__delete(self, e):
        only(e, ("id",))
        self.store.remove(e["id"])
        self._told(None)

    def do_workspaces__activate(self, e):
        only(e, ("id",))
        return self._told(self.store.activate(e["id"]))

    # The assistant's gate
    def do_ai(self, e):
        only(e, ())
        return self.assist.state()

    def do_ai__log(self, e):
        only(e, ())
        return dict(log=self.assist.log())

    def do_ai__enable(self, e):
        only(e, ())
        self._need(self.srv.apps, "Control was not chosen on this PC.")
        return dict(consent=self.assist.enable())

    def do_ai__disable(self, e):
        only(e, ())
        self.assist.disable()

    def do_ai__grant(self, e):
        only(e, ("name", "level", "window"), ("minutes",))
        self._need(self.srv.apps, "Control was not chosen on this PC.")
        if type(e["window"]) is not str:
            raise ValueError("window")
        _, card = self.srv.apps.resolve(e["window"])
        grant, key = self.assist.grant(text(e["name"], 40), e["level"], e["window"], card["title"], e.get("minutes", 15))
        return dict(consent=key) if grant is None else dict(grant=grant, key=key)

    def do_ai__collect(self, e):
        only(e, ("consent",))
        grant, key = self.assist.collect(e["consent"])
        return dict(grant=grant, key=key)

    def do_ai__revoke(self, e):
        only(e, (), ("grant",))
        self.assist.revoke(e.get("grant"))

    def do_ai__observe(self, e):
        only(e, ("grant", "key"))
        return dict(jpeg=base64.b64encode(self.assist.observe(e["grant"], e["key"])).decode())

    def do_ai__suggest(self, e):
        only(e, ("grant", "key", "text"))
        return dict(id=self.assist.suggest(e["grant"], e["key"], text(e["text"], 500)))

    def do_ai__answer(self, e):
        only(e, ("id", "accept"))
        if type(e["accept"]) is not bool:
            raise ValueError("accept")
        self.assist.answer(e["id"], e["accept"])

    def do_ai__act(self, e):
        only(e, ("grant", "key", "kind", "x", "y"), ("dx", "dy"))
        self.assist.act(e["grant"], e["key"], e["kind"], e["x"], e["y"], e.get("dx", 0), e.get("dy", 0))


def handle(request, path):
    """One POST that phone.py has already let in."""
    halo = request.server.halo
    try:
        size = int(request.headers["Content-Length"])
        if not 0 < size <= LONGEST:
            raise ValueError
        body = json.loads(request.body(size), parse_constant=lambda _: 1 / 0)
    except (ValueError, TypeError, ZeroDivisionError, RecursionError):
        status, body = problem("bad_request", "Not JSON, or too long.")
        return request.reply(json.dumps(body).encode(), status)
    route = path[len(PREFIX):]
    if route in ROUTES:
        cookies = []

        def pair(e):
            made, cookie = halo.pairing.answer(route, e, request.headers)
            cookies.extend([cookie] if cookie else [])
            return made
        status, body = halo.answer(route, body, pair)
        return request.reply(json.dumps(body).encode(), status, **({"Set-Cookie": cookies[0]} if cookies else {}))
    if route != "events":
        status, body = halo.answer(route, body)
        return request.reply(json.dumps(body).encode(), status)
    made = halo.listen(body)
    if type(made) is tuple:
        return request.reply(json.dumps(made[1]).encode(), made[0])
    try:
        request.connection.settimeout(8)
        request.send_response(200)
        for k, v in (("Content-Type", "application/x-ndjson"), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff")):
            request.send_header(k, v)
        request.end_headers()
        request.wfile.write(json.dumps(dict(topic="hello", version=VERSION, boot=halo.hub.boot)).encode() + b"\n")
        request.wfile.flush()
        for item in made:
            if not request.known():      # it was unpaired meanwhile
                break
            request.wfile.write(json.dumps(item or dict(topic="beat")).encode() + b"\n")
            request.wfile.flush()
    except OSError:
        pass
    finally:
        request.close_connection = True
        made.close()
