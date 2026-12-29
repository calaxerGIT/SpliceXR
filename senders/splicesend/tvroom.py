"""What the TV shows, and what the hands do there. The phone sends points, this decides, the TV only draws.

Places are fractions of the TV's picture, which is taken as 16:9. One hand works at a time. Both hands pinched scroll.
"""
import io
import json
import threading
import time

from PIL import Image

WIDE = 16 / 9
DRAG, MOVED, RIGHT, RING, GLIMPSE, FLASH = .25, .026, 1.0, .35, .04, .12   # HAND in room/index.html, see test_tv.py
SCROLL = .021                       # 18 px on the phone page
LOST, GONE = .5, 3.0                # seconds without news: the hands are let go, the phone counts as gone
BIG, SMALL = (1280, 72, 1 / 12), (640, 66, .5)     # longest edge, JPEG quality, seconds between pictures
SIDE = 5
BACK, SHUT = (.01, .012, .16, .07), (.83, .012, .16, .07)
STAGE = (0, .094, 1, .906)          # where an opened screen may be
RECEIVERS = ("5kplayer", "airserver", "lonelyscreen", "reflector", "letsview", "x-mirage", "uxplay", "apowermirror", "airdroid cast")


def inside(p, box):
    return box[0] <= p[0] <= box[0] + box[2] and box[1] <= p[1] <= box[1] + box[3]


def fitted(aspect, box):
    """The largest picture of this shape in the middle of the box."""
    x, y, w, h = box
    width = min(w, h * aspect / WIDE)
    height = width * WIDE / aspect
    return x + (w - width) / 2, y + (h - height) / 2, width, height


def upright(picture, before=None):
    """The phone's own picture in a receiver's window, without its title bar and the black beside it. The box, or None.
    before: the box found earlier. It stays while the phone shows something darker than that."""
    small = picture.convert("L")
    small.thumbnail((200, 200))
    small = small.point(lambda v: 255 if v > 24 else 0)
    wide, start = small.width, round(small.height * .15)      # below any title bar
    seen = small.crop((0, start, wide, small.height)).getbbox()
    if not seen:
        return before
    left, top, right, bottom = seen[0], seen[1] + start, seen[2], seen[3] + start
    for y in range(start - 1, -1, -1):          # a title bar is as wide as the window, the phone's picture is not
        if small.crop((0, y, max(0, left - 2), y + 1)).getbbox() or small.crop((min(wide, right + 2), y, wide, y + 1)).getbbox():
            break
        if small.crop((left, y, right, y + 1)).getbbox():
            top = y
    k = picture.width / wide
    box = tuple(min(max(round(v * k + trim * k / 2), 0), m) for v, trim, m in      # half a step in, so that no black edge stays
                zip((left, top, right, bottom), (left > 0, top > 0, -(right < wide), -(bottom < small.height)), picture.size * 2))
    if before and all(a >= b - 2 * k for a, b in zip(box[:2], before)) and all(a <= b + 2 * k for a, b in zip(box[2:], before[2:])):
        return before
    w, h = box[2] - box[0], box[3] - box[1]
    return box if h and .4 < w / h < .7 and h > picture.height * .6 else None


class Room:
    def __init__(self, desk, count=1, side=None, mouse=None, popouts=None, apps=None, mirror=None, clock=time.monotonic, watch=True):
        self._desk, self._count, self._side, self._mouse = desk, count, side, mouse
        self._popouts, self._apps, self._mirror, self._clock = popouts, apps, mirror, clock
        self._work = threading.RLock()              # one thing at a time: hands, the clock, the owner's page
        self._told, self._version, self._state = threading.Condition(), 0, b"{}"
        self._pictures, self._shapes, self._sent = {}, {}, {}
        self._hidden, self._places, self._screens = set(), {}, []
        self._open, self._hold, self._two, self._cursor = None, None, None, None
        self._news, self._camera, self._camera_at, self._order = -1e9, None, -1e9, -1
        self._setup, self._hint, self._offer, self._looked = {}, ("", 0), None, -1e9
        self._receivers, self._phone_dark, self.dark, self._flash = set(), False, False, 0
        self._judged, self._ready, self._woken = set(), False, 0       # app windows looked at for a receiver; the hand was seen open
        self._kept, self._written = None, ""
        self._viewed, self._scale = -1e9, 1
        self._stop = threading.Event()
        with self._work:
            self._refresh()
            self._publish()
        if watch:
            threading.Thread(target=self._watch, daemon=True).start()

    # ---- what is there

    def _sources(self):
        found = [(i, f"PC {i + 1}") for i in range(self._count)]
        if self._side and self._side.latest():
            found.append((SIDE, "Discord"))
        if self._popouts:
            found += [(p["slot"], p["label"]) for p in self._popouts.listing()]
        return found

    def _newest(self, slot):
        """(number, JPEG) or None."""
        if slot < SIDE:
            s = self._desk.snapshot(slot)
            return (s["number"], s["live"][1]) if s["live"] else None
        feed = self._side if slot == SIDE else self._popouts and self._popouts.feed(slot)
        now = feed and feed.latest()
        return now and (now[0], now[1])

    def _shape(self, slot):
        known = self._shapes.get(slot)      # picture number, shape, crop, when, size
        if slot > SIDE and (self.dark or self._phone_dark or self._clock() - self._viewed > 3):
            return known or (0, WIDE, None, 0, None)        # asking would keep the window captured for nobody
        if known and slot in self._receivers and self._clock() - known[3] < 1:
            return known
        now = self._newest(slot)
        if now and (not known or known[0] != now[0]):
            try:
                with Image.open(io.BytesIO(now[1])) as p:
                    shape = p.width / p.height
                    if slot in self._receivers:
                        box = upright(p, known and known[4] == p.size and known[2] or None)
                        shape = (box[2] - box[0]) / (box[3] - box[1]) if box else shape
                        known = (now[0], shape, box, self._clock(), p.size)
                    else:
                        known = (now[0], shape, None, 0, p.size)
                    self._shapes[slot] = known
            except (OSError, ValueError):
                pass
        return known or (0, WIDE, None, 0, None)

    def _refresh(self):
        self._screens = self._sources()
        here = {s for s, _ in self._screens}
        if any(s > SIDE and s not in self._judged for s in here):
            self._looked = min(self._looked, self._clock() - 2)     # a new window: look soon whether it is a receiver
        self._judged &= here
        self._shapes = {k: v for k, v in self._shapes.items() if k in here}
        self._hidden &= here
        self._receivers &= here
        self._places = {k: v for k, v in self._places.items() if k in here}
        if self._open is not None and self._open not in here:
            self._let_go()
            self._open = None
        if self._hold and type(self._hold["slot"]) is int and self._hold["slot"] not in here:
            self._let_go()

    def _find_receiver(self):
        """A program the owner installed that shows an iPhone's screen, if its window is open."""
        if not self._apps or not self._popouts or self._clock() - self._looked < 3 or self._clock() - self._viewed > 3:
            return
        self._looked = self._clock()
        try:
            cards = self._popouts.mark(self._apps.listing())
        except Exception:       # Windows is busy. Look again later
            return
        # By its program. By its title only when Windows will not say, since a web page can be called anything.
        mine = [c for c in cards if not c.get("browser") and
                (self._program(c) or str(c.get("title", "")).lower()).startswith(RECEIVERS)]
        with self._work:            # once a receiver, always one, until its screen is gone
            self._receivers |= {c["out"] for c in mine if c.get("out") is not None}
            self._judged = {c["out"] for c in cards if c.get("out") is not None} | self._judged
        self._offer = next((c["id"] for c in mine if c.get("out") is None and not c.get("minimized")), None)

    def _program(self, card):
        path = getattr(self._apps.desktop, "paths", {}).get(card.get("icon"), "")
        return str(path).replace("/", "\\").rsplit("\\", 1)[-1].lower()

    def _only_look(self, slot):
        """An iPhone's screen can never be clicked, nor can an app window before it is known not to be one."""
        return not self._mouse or slot in self._receivers or slot > SIDE and bool(self._apps) and slot not in self._judged

    def _label(self, slot):
        return "iPhone" if slot in self._receivers else dict(self._screens).get(slot, "")

    def _tiles(self):
        """{slot: box} in the room view."""
        shown = [s for s, _ in self._screens if s not in self._hidden]
        across = 1 if len(shown) < 2 else len(shown) if len(shown) <= 3 else -(-len(shown) // 2)
        down = -(-len(shown) // across) if shown else 1
        out = {}
        for i, slot in enumerate(shown):
            cell = (.02 + i % across * .96 / across, .03 + i // across * .82 / down, .96 / across, .82 / down)
            x, y, w, h = fitted(self._shape(slot)[1], (cell[0] + .01, cell[1] + .05, cell[2] - .02, cell[3] - .06))
            if slot in self._places:
                cx, cy = self._places[slot]
                x, y = min(max(cx - w / 2, 0), 1 - w), min(max(cy - h / 2, .05), .86 - h)
            out[slot] = (x, y, w, h)
        return out

    def _chips(self):
        """[(what, label, box)] along the bottom: closed screens, and an iPhone that could be shown."""
        found = [(s, self._label(s)) for s, _ in self._screens if s in self._hidden]
        if self._offer:
            found.append(("iphone", "Show iPhone"))
        found = found[:6]
        left = .5 - len(found) * .16 / 2
        return [(what, label, (left + i * .16 + .005, .885, .15, .09)) for i, (what, label) in enumerate(found)]

    def _target(self, p):
        """What a pinch here would take: (kind, slot)."""
        if self._open is not None:
            for kind, box in (("back", BACK), ("shut", SHUT)):
                if inside(p, box):
                    return kind, self._open
            return ("picture", self._open) if inside(p, fitted(self._shape(self._open)[1], STAGE)) else ("nothing", None)
        for what, _, box in self._chips():
            if inside(p, box):
                return "chip", what
        for slot, (x, y, w, h) in reversed(self._tiles().items()):
            if inside(p, (x + w - .06, y - .05, .06, .05 + min(.05, h))):
                return "shut", slot
            if inside(p, (x, y - .05, w, h + .05)):
                return "tile", slot
        return "nothing", None

    # ---- what the TV gets

    def _publish(self):
        now, c, h = self._clock(), self._cursor, self._hold
        dark = self.dark or self._phone_dark
        ring = 0
        if h and h["kind"] == "picture" and h["how"] == "tap" and not h["watch"]:
            ring = max(0, min(1, (now - h["t"] - RING) / (RIGHT - RING)))
        target = self._target(c) if c and not self._setup else ("nothing", None)
        view = dict(dark=dark, phone=now - self._camera_at < GONE, hint=self._hint[0] if now < self._hint[1] else "",
                    setup=self._setup, scale=self._scale, control=bool(self._mouse))
        if not dark:
            boxes = {self._open: fitted(self._shape(self._open)[1], STAGE)} if self._open is not None else self._tiles()
            view.update(open=self._open, back=BACK, shut=SHUT,
                        screens=[dict(slot=s, label=self._label(s), box=[round(v, 4) for v in b]) for s, b in boxes.items()],
                        chips=[dict(what=w, label=t, box=[round(v, 4) for v in b]) for w, t, b in self._chips()] if self._open is None else [],
                        at=c and [round(v, 4) for v in c], down=bool(h) or now < self._flash, ring=round(ring, 2), target=target)
        with self._told:
            if view != getattr(self, "_view", None):
                self._view = view
                self._version += 1
                self._state = json.dumps(dict(view, v=self._version)).encode()
                self._told.notify_all()
        if self._kept:
            self._remember("pc" if self.dark else "phone" if dark else "")

    def keep(self, path):
        """A file that is there while the screens are hidden, so that a restart does not show them."""
        with self._work:
            self._kept = path
            if path.exists():
                try:
                    self._written = path.read_text(encoding="utf-8")
                except (OSError, ValueError):
                    self._written = "pc"
                self._phone_dark = self._written == "phone"
                self.dark = not self._phone_dark
            self._publish()

    def _remember(self, who):
        if who == self._written:
            return
        try:
            self._kept.write_text(who, encoding="utf-8") if who else self._kept.unlink(missing_ok=True)
            self._written = who
        except OSError:
            pass        # tried again with the next change

    def wake(self):
        """Answer everybody who waits, so that a TV that was removed notices at once."""
        with self._told:
            self._woken += 1
            self._told.notify_all()

    def state(self, seen, wait=0):
        self._viewed = self._clock()
        with self._told:
            woken = self._woken
            self._told.wait_for(lambda: self._version != seen or self._woken != woken or self._stop.is_set(), wait)
            return self._state

    def _shown(self, slot):
        """(may be sent, is the opened one)"""
        with self._told:
            view = self._view
            mine = not view["dark"] and any(s["slot"] == slot for s in view["screens"])
            return mine, mine and view["open"] == slot

    def picture(self, who, slot, had):
        """(number, JPEG) no larger and no more often than a TV needs, or None. Waits a moment for a new one."""
        until = self._clock() + .35
        while not self._stop.is_set():
            mine, big = self._shown(slot)
            if not mine:
                return None
            self._desk.asked.record(slot, big, "tv" + "".join(c for c in who if c.isalnum())[:16], .9 if big else .2)
            edge, quality, pause = BIG if big else SMALL
            now, last = self._newest(slot), self._sent.get((who, slot), -1e9)
            if now and now[0] != had and self._clock() - last >= pause:
                if len(self._sent) > 64:
                    self._sent.clear()
                self._sent[who, slot] = self._clock()
                key = now[0], edge, slot in self._receivers
                known = self._pictures.get(slot)
                if not known or known[0] != key:
                    try:
                        known = key, self._smaller(slot, now[1], edge, quality)
                    except (OSError, ValueError):
                        return None
                    self._pictures[slot] = known
                return (now[0], known[1]) if self._shown(slot)[0] else None     # hidden in the meantime
            if self._clock() >= until:
                return None
            self._stop.wait(.02)

    def _smaller(self, slot, jpeg, edge, quality):
        with Image.open(io.BytesIO(jpeg)) as p:
            known = self._shape(slot) if slot in self._receivers else None
            box = known and known[4] == p.size and known[2] or None
            if max(p.size) <= edge and not box:
                return jpeg
            if box:
                p = p.crop(box)
            else:
                p.draft("RGB", (edge, edge))
            p.thumbnail((edge, edge))
            out = io.BytesIO()
            p.convert("RGB").save(out, "JPEG", quality=quality)
            return out.getvalue()

    # ---- what the owner does

    def darken(self, on):
        with self._work:
            self.dark = on
            if not on:
                self._phone_dark = False
            self._let_go()
            self._publish()

    def camera(self):
        """A camera page has opened. The latest one counts, and an earlier one is told to stop."""
        import secrets
        with self._work:
            self._let_go()
            self._cursor, self._camera, self._order = None, secrets.token_hex(8), -1
            self._camera_at = self._clock()
            self._publish()
            return {"id": self._camera, "setup": self._setup}

    def setup(self, e):
        """What the TV shows while it is being measured. {} ends it."""
        if not set(e) <= {"id", "show", "corner", "inch", "scale"} or e.get("show") not in (None, "markers", "corner", "check") or \
                type(e.get("corner", 0)) is not int or not 0 <= e.get("corner", 0) <= 3 or \
                type(e.get("inch", 0)) not in (int, float) or not 0 <= e.get("inch", 0) <= 150 or \
                type(e.get("scale", 1)) not in (int, float) or not .8 <= e.get("scale", 1) <= 1.6:
            raise ValueError
        with self._work:
            if e.get("id") != self._camera or not self._camera:
                return None
            self._let_go()
            self._cursor = None
            self._setup = {k: e[k] for k in ("show", "corner", "inch") if k in e} if e.get("show") else {}
            if "scale" in e:
                self._scale = e["scale"]
            self._publish()
            return {}

    def hands(self, e):
        """{id, n, h: [[x, y, pinched], ...], back}. A pinched point is the place that was aimed at, then where it moves."""
        points = e.get("h")
        if type(e.get("n")) is not int or type(points) is not list or len(points) > 2 or \
                not all(type(p) is list and len(p) == 3 and type(p[2]) is bool and
                        all(type(v) in (int, float) and -1 <= v <= 2 for v in p[:2]) for p in points):
            raise ValueError
        with self._work:
            if e.get("id") != self._camera or not self._camera:
                return None
            now = self._clock()
            if e["n"] <= self._order:       # late: a newer one was already used
                return {}
            self._order, self._news, self._camera_at = e["n"], now, now
            if self.dark or self._phone_dark or self._setup or not points:
                self._let_go()
                self._cursor = None
            elif e.get("back") is True:
                self._let_go()
                self._open = None
            else:
                self._use([((min(max(p[0], 0), 1), min(max(p[1], 0), 1)), p[2]) for p in points], now)
            self._publish()
            return {}

    def _use(self, points, now):
        pinched = [p for p, pin in points if pin]
        if len(pinched) == 2:
            return self._both(pinched)
        if self._two:                       # one hand opened first: the other must open too
            if pinched:
                return
            self._two = None
        # The camera page lists the hand it follows first, and keeps following it.
        p, pin = points[0]
        self._cursor = p
        if not self._ready:                 # it arrived closed, or was let go: it has to open before it counts
            self._ready = not pinched
            return
        if self._hold and self._hold["kind"] == "spent":
            if not pin:
                self._hold = None
            return
        if pin and not self._hold:
            kind, slot = self._target(p)
            self._hold = dict(kind=kind, slot=slot, at=p, last=p, t=now, how="tap",
                              watch=kind == "picture" and self._only_look(slot))
        elif pin:
            self._carry(p, now)
        elif self._hold:
            self._release(now)

    def _both(self, pinched):
        mid = tuple(sum(v) / 2 for v in zip(*pinched))
        if self._two is None:
            if not self._ready:
                self._cursor = mid
                return
            self._let_go()
            self._ready, self._two = True, dict(at=mid, last=mid, on=False)
        two = self._two
        self._cursor = mid
        if self._open is None or self._only_look(self._open):
            return
        if not two["on"] and abs(mid[0] - two["at"][0]) + abs(mid[1] - two["at"][1]) > SCROLL:
            two["on"] = True
        if two["on"]:
            dx, dy = (round((mid[i] - two["last"][i]) * k) for i, k in ((0, -4200), (1, 2400)))
            if dx or dy:
                two["last"] = mid
                self._tell("scroll", two["at"], *(max(-2400, min(2400, v)) for v in (dx, dy)))

    def _carry(self, p, now):
        h = self._hold
        far = max(abs(p[0] - h["at"][0]), abs(p[1] - h["at"][1]) / WIDE)
        h["last"] = p
        if h["kind"] == "tile":
            if h["how"] == "move" or far > MOVED and now - h["t"] > DRAG:
                if h["how"] != "move":
                    x, y, w, ht = self._tiles()[h["slot"]]
                    h.update(how="move", off=(x + w / 2 - h["at"][0], y + ht / 2 - h["at"][1]))
                self._places[h["slot"]] = p[0] + h["off"][0], p[1] + h["off"][1]
        elif h["kind"] == "picture" and not h["watch"]:
            if h["how"] == "drag":
                if not self._tell("move", p):       # sent also when it is still, so that the PC knows it is held
                    self._let_go()
            elif far > MOVED and now - h["t"] > DRAG:
                if self._tell("down", h["at"]):
                    h["how"] = "drag"
                    self._tell("move", p)
                else:
                    h["kind"] = "spent"
            elif now - h["t"] >= RIGHT:
                self._tell("right", h["at"])
                h["kind"] = "spent"
        elif far > .08:
            h["kind"] = "spent"             # moved off a button

    def _release(self, now):
        h, self._hold = self._hold, None
        if h["how"] == "drag":
            return self._tell("up", h["last"])
        if h["how"] == "move" or now - h["t"] < GLIMPSE:
            return
        kind, slot = h["kind"], h["slot"]
        if kind != "nothing":
            self._flash = now + FLASH
        if kind == "tile":
            self._open = slot
        elif kind == "back":
            self._open = None
        elif kind == "shut":
            self._open = None
            if not (slot > SIDE and self._popouts and self._popouts.close(slot)):
                self._hidden.add(slot)
            self._looked = -1e9
            self._refresh()
        elif kind == "chip" and slot == "iphone":
            self._show_receiver()
        elif kind == "chip":
            self._hidden.discard(slot)
        elif kind == "picture":
            if not h["watch"]:
                if h["how"] == "tap" and now - h["t"] < RIGHT:
                    self._tell("click", h["at"])
            else:
                self._say("The iPhone can only be watched" if slot in self._receivers else
                          "One moment, this window is new" if self._mouse else "View only: control was not chosen on the PC")

    def _show_receiver(self):
        try:
            out = self._popouts.open(self._offer)
        except Exception:
            return self._say("The iPhone window could not be shown")
        self._receivers.add(out["slot"])
        self._offer = None
        self._refresh()
        self._open = out["slot"]

    def _tell(self, kind, p, dx=0, dy=0):
        """The PC's mouse, at the place on the opened screen that is under this place on the TV."""
        x, y, w, h = fitted(self._shape(self._open)[1], STAGE)
        at = [min(1., max(0., v)) for v in ((p[0] - x) / w, (p[1] - y) / h)]
        try:
            done = self._mouse.act(self._open, kind, *at, dx, dy)
        except Exception:
            done = False
            self._mouse.release()
        if done is not True:
            self._say("That window belongs to an administrator program" if done == "admin" else "Windows did not accept that")
        else:
            self._desk.asked.touch(self._open)
        return done is True

    def _say(self, text):
        self._hint = text, self._clock() + 3

    def _let_go(self):
        """The hand is gone, or may not act any more. Nothing is clicked, and nothing stays held."""
        h, self._hold, self._two, self._ready = self._hold, None, None, False
        if h and h["how"] == "drag":
            self._mouse.release()

    # ---- the clock

    def tick(self):
        self._find_receiver()       # may take a moment, so the hands do not wait for it
        with self._work:
            now = self._clock()
            if now - self._news > LOST and (self._cursor or self._hold or self._two):
                self._let_go()
                self._cursor = None
            if now - self._camera_at > GONE and self._setup:
                self._setup = {}
            hides = self._mirror and self._mirror.hides()
            if hides is not None and hides != self._phone_dark:      # None: the phone page is closed, so nothing changes
                self._phone_dark = hides
                self._let_go()
            self._refresh()
            self._publish()

    def _watch(self):
        while not self._stop.wait(.1):
            try:
                self.tick()
            except Exception:       # never leave a button down because of a surprise
                with self._work:
                    self._let_go()

    def close(self):
        self._stop.set()
        with self._work:
            self._let_go()
        with self._told:
            self._told.notify_all()


class Hides:
    """Whether the owner chose Hide everything on the phone page. None when that page has not said for a while."""

    def __init__(self, mirror):
        self._mirror, self._seen, self._said = mirror, None, None

    def hides(self):
        now = self._mirror._now     # not get(): that would tell the phone that the live view is open
        if not now or time.monotonic() - now[0] > 8:
            return None
        if now is not self._seen:
            self._seen = now
            try:
                self._said = json.loads(now[1]).get("hide") == 1
            except ValueError:
                self._said = None
        return self._said
