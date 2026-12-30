"""What the owner wants kept for the Halo page: shortcuts, settings, workspaces and approved apps.

One small JSON file on this PC. It is replaced in one step, so a power cut leaves the old one or the new one.
"""
import copy
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

VERSION = 1
MOST_WORKSPACES, MOST_PANELS, MOST_GROUPS, MOST_SHORTCUTS = 24, 32, 16, 64
FREE, DEEP = 16_384, 20   # bytes and levels for settings the PC does not look into
EMPTY = dict(version=VERSION, paired_only=False, shortcuts=[], prefs={}, workspaces={}, active=None, approved=[], known={}, devices=[])
IDENT = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
KINDS = ("monitor", "app", "window", "shortcut", "media", "widget", "stream")


class Unusable(OSError):
    """The file is there but must not be written. Trying again does not help."""


class Full(Exception):
    """No room for another one."""


class Conflict(Exception):
    """Somebody saved a newer version."""

    def __init__(self, current):
        super().__init__("changed elsewhere")
        self.current = current


def folder():
    base = os.environ.get("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / ".local" / "share") / "SpliceXR-Halo"      # its own folder, because an installer may replace or remove "SpliceXR"


def text(value, longest=80):
    if type(value) is not str or not 0 < len(value.strip()) <= longest or not value.isprintable():
        raise ValueError("text")
    return value.strip()


def ident(value):
    if type(value) is not str or not IDENT.fullmatch(value):
        raise ValueError("id")
    return value


def numbers(value, count, low, high):
    if type(value) is not list or len(value) != count or \
            not all(type(n) in (int, float) and low <= n <= high for n in value):      # false for NaN too
        raise ValueError("numbers")
    return [round(n, 4) for n in value]


def number(value, low, high):
    return numbers([value], 1, low, high)[0]


def shallow(value, left=DEEP):
    inner = value.values() if type(value) is dict else value if type(value) is list else ()
    return left > 0 and all(shallow(v, left - 1) for v in inner)


def free(value):
    """Anything the page wants to keep for itself: a JSON object of limited size and depth."""
    if type(value) is not dict or not shallow(value) or len(json.dumps(value, allow_nan=False).encode()) > FREE:
        raise ValueError("ext")
    return value


def only(value, needed, more=()):
    """An object with exactly these keys, so that a misspelt one is noticed."""
    if type(value) is not dict or not set(needed) <= set(value) <= {*needed, *more}:
        raise ValueError("keys")
    return value


def flag(value):
    if type(value) is not bool:
        raise ValueError("true or false")
    return value


def panel(p):
    only(p, ("id", "source", "position"), ("rotation", "size", "curve", "opacity", "visible", "locked", "group", "ext"))
    source = only(p["source"], ("kind",), ("ref", "device"))
    if source["kind"] not in KINDS:
        raise ValueError("kind")
    return dict(
        id=ident(p["id"]),
        source=dict(kind=source["kind"], ref=None if source.get("ref") is None else ident(source["ref"]),
                    device=ident(source.get("device", "pc"))),
        position=numbers(p["position"], 3, -100, 100), rotation=numbers(p.get("rotation", [0, 0, 0]), 3, -360, 360),
        size=numbers(p.get("size", [1.6, .9]), 2, .01, 100), curve=number(p.get("curve", 0), 0, 1),
        opacity=number(p.get("opacity", 1), 0, 1), visible=flag(p.get("visible", True)), locked=flag(p.get("locked", False)),
        group=None if p.get("group") is None else ident(p["group"]), ext=free(p.get("ext", {})))


def group(g):
    only(g, ("id", "name"), ("device", "apps", "ext"))
    apps = g.get("apps", [])
    if type(apps) is not list or len(apps) > 64:
        raise ValueError("apps")
    return dict(id=ident(g["id"]), name=text(g["name"]), device=ident(g.get("device", "pc")), apps=[ident(a) for a in apps],
                ext=free(g.get("ext", {})))


def several(value, most, clean):
    if type(value) is not list or len(value) > most:
        raise ValueError("list")
    made = [clean(v) for v in value]
    if len({m["id"] for m in made}) != len(made):
        raise ValueError("the same id twice")
    return made


def shortcut(s):
    only(s, ("id", "app"), ("label", "ext"))
    return dict(id=ident(s["id"]), app=ident(s["app"]), label=None if s.get("label") is None else text(s["label"]),
                ext=free(s.get("ext", {})))


def workspace(w, key):
    only(w, ("id", "name", "rev", "updated", "panels", "groups", "prefs"))
    if w["id"] != ident(key) or type(w["rev"]) is not int or type(w["updated"]) is not int:
        raise ValueError("workspace")
    return dict(id=key, name=text(w["name"]), rev=w["rev"], updated=w["updated"], panels=several(w["panels"], MOST_PANELS, panel),
                groups=several(w["groups"], MOST_GROUPS, group), prefs=free(w["prefs"]))


def device(d):
    only(d, ("id", "name", "hash", "added"))
    if type(d["hash"]) is not str or not re.fullmatch(r"[0-9a-f]{64}", d["hash"]) or type(d["added"]) is not int:
        raise ValueError("device")
    return dict(id=ident(d["id"]), name=text(d["name"]), hash=d["hash"], added=d["added"])


def saved(data):
    """What a file holds, checked as strictly as what a page sends. ValueError, TypeError or KeyError if it is not ours."""
    data = {**EMPTY, **data}
    if type(data["devices"]) is not list or type(data["known"]) is not dict or not all(type(n) is str for n in data["known"].values()):
        raise ValueError("file")
    if type(data["workspaces"]) is not dict or type(data["approved"]) is not list or not all(type(a) is str for a in data["approved"]):
        raise ValueError("file")
    spaces = {k: workspace(w, k) for k, w in data["workspaces"].items()}
    active = data["active"] if type(data["active"]) is str and data["active"] in spaces else None
    return dict(version=VERSION, paired_only=flag(data["paired_only"]), shortcuts=several(data["shortcuts"], MOST_SHORTCUTS, shortcut), prefs=free(data["prefs"]),
                workspaces=spaces, active=active, approved=list(data["approved"]), known=dict(data["known"]),
                devices=[device(d) for d in data["devices"]])


def put(new, path):
    """Windows refuses this for a moment while a virus scanner or a sync program reads the old file."""
    for left in range(5, -1, -1):
        try:
            return os.replace(new, path)
        except PermissionError:
            if not left:
                raise OSError("Another program is using the saved Halo settings.") from None
            time.sleep(.05)


class Store:
    def __init__(self, path=None):
        self.path, self._lock = Path(path) if path else folder() / "halo.json", threading.RLock()
        self.trouble = None
        self._data = self._read()

    def _read(self):
        raw, none = "", copy.deepcopy(EMPTY)
        try:
            raw = self.path.read_bytes().decode("utf-8", "replace")
            data = json.loads(raw)
            if type(data) is not dict or type(data.get("version")) is not int:
                raise ValueError
            if data["version"] > VERSION:       # written by a newer Splice XR: look, but do not touch
                self.trouble = "were saved by a newer version."
            return saved(data)
        except FileNotFoundError:
            pass
        except OSError:
            self.trouble = "cannot be read."
        except (ValueError, TypeError, KeyError, RecursionError):
            if not self.trouble:
                try:        # keep what is there, for somebody to look at
                    os.replace(self.path, self.path.with_suffix(f".{time.time_ns()}.broken"))
                except OSError:
                    self.trouble = "are damaged."
            # Damage must not open a door that the owner closed. A device can still ask to be paired again.
            none["paired_only"] = bool(re.search(r'"paired_only"\s*:\s*true', raw))
        return none

    def _change(self, edit):
        """edit(data) changes a copy. Only once that is on the disk does it count."""
        with self._lock:
            if self.trouble:
                raise Unusable("The saved Halo settings " + self.trouble)
            data = copy.deepcopy(self._data)
            result = copy.deepcopy(edit(data))
            self.path.parent.mkdir(parents=True, exist_ok=True)
            new = self.path.with_suffix(".new")
            with open(new, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
                f.flush()
                os.fsync(f.fileno())
            put(new, self.path)
            self._data = data
            return result

    def get(self, key):
        with self._lock:
            return copy.deepcopy(self._data[key])

    def shortcuts(self, items):
        made = several(items, MOST_SHORTCUTS, shortcut)
        return self._change(lambda d: d.update(shortcuts=made) or made)

    def prefs(self, changes):
        """Merge the top level. null removes a key."""
        if type(changes) is not dict:
            raise ValueError("prefs")

        def edit(d):
            d["prefs"] = free({k: v for k, v in {**d["prefs"], **changes}.items() if v is not None})
            return d["prefs"]
        return self._change(edit)

    def approve(self, app, on, name=None):
        def edit(d):
            d["approved"] = sorted({*d["approved"], app} if on else {*d["approved"]} - {app})
            if on and name:
                d["known"][app] = name
            return d["approved"]
        return self._change(edit)

    def know(self, names):
        """Keep the names of the apps that are approved or in a shortcut, for when they are uninstalled. Written only if one changed."""
        with self._lock:
            d = self._data
            used = {*d["approved"], *(s["app"] for s in d["shortcuts"])}
            made = {key: names.get(key, d["known"].get(key)) for key in sorted(used) if key in names or key in d["known"]}
            if made != d["known"] and not self.trouble:
                try:
                    self._change(lambda d: d.update(known=made))
                except OSError:          # only a label is lost
                    pass
    def pair(self, device):
        self._change(lambda d: d["devices"].append(device))

    def unpair(self, key):
        def edit(d):
            kept = [x for x in d["devices"] if type(x) is dict and x.get("id") != key]
            if len(kept) == len(d["devices"]):
                raise KeyError(key)
            d["devices"] = kept
        self._change(edit)

    def paired_only(self, on):
        self._change(lambda d: d.update(paired_only=on))

    # Workspaces
    def workspaces(self):
        with self._lock:
            return dict(active=self._data["active"], items=[
                dict(id=w["id"], name=w["name"], rev=w["rev"], updated=w["updated"], panels=len(w["panels"]))
                for w in sorted(self._data["workspaces"].values(), key=lambda w: w["name"].casefold())])

    def workspace(self, key):
        with self._lock:
            return copy.deepcopy(self._data["workspaces"][ident(key)])

    def save(self, w):
        """Without an id it is a new one. With one, rev must be the version that was read."""
        only(w, ("name",), ("id", "rev", "panels", "groups", "prefs"))
        made = dict(name=text(w["name"]), panels=several(w.get("panels", []), MOST_PANELS, panel),
                    groups=several(w.get("groups", []), MOST_GROUPS, group), prefs=free(w.get("prefs", {})))
        known = {g["id"] for g in made["groups"]}
        if any(p["group"] not in known for p in made["panels"] if p["group"]):
            raise ValueError("a panel names a group that is not there")
        key = None if w.get("id") is None else ident(w["id"])

        def edit(d):
            old = d["workspaces"].get(key) if key else None
            if key and old is None:
                raise KeyError(key)
            if old and w.get("rev") != old["rev"]:
                raise Conflict(copy.deepcopy(old))
            if not old and len(d["workspaces"]) >= MOST_WORKSPACES:
                raise Full("There are 24 workspaces already.")
            new = key or "ws_" + secrets.token_hex(6)
            d["workspaces"][new] = dict(made, id=new, rev=old["rev"] + 1 if old else 1, updated=round(time.time() * 1000))
            return d["workspaces"][new]
        return self._change(edit)

    def remove(self, key):
        def edit(d):
            del d["workspaces"][ident(key)]
            if d["active"] == key:
                d["active"] = None
        return self._change(edit)

    def activate(self, key):
        def edit(d):
            if key is not None:
                d["workspaces"][ident(key)]
            d["active"] = key
            return d["workspaces"][key] if key else None
        return self._change(edit)
