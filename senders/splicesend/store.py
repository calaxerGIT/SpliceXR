"""What the owner wants kept for the Halo page: shortcuts, settings, workspaces and approved apps.

One small JSON file on this PC. It is replaced in one step, so a power cut leaves the old one or the new one.
"""
import copy
import json
import math
import os
import re
import secrets
import threading
import time
from pathlib import Path

VERSION = 1
MOST_WORKSPACES, MOST_PANELS, MOST_GROUPS, MOST_SHORTCUTS = 24, 32, 16, 64
FREE = 16_384            # bytes for settings the PC does not look into
EMPTY = dict(version=VERSION, shortcuts=[], prefs={}, workspaces={}, active=None, approved=[], known={})
IDENT = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
KINDS = ("monitor", "app", "window", "shortcut", "media", "widget", "stream")


class Conflict(Exception):
    """Somebody saved a newer version."""

    def __init__(self, current):
        super().__init__("changed elsewhere")
        self.current = current


def folder():
    base = os.environ.get("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / ".local" / "share") / "SpliceXR"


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
            not all(type(n) in (int, float) and math.isfinite(n) and low <= n <= high for n in value):
        raise ValueError("numbers")
    return [round(n, 4) for n in value]


def number(value, low, high):
    return numbers([value], 1, low, high)[0]


def free(value):
    """Anything the page wants to keep for itself: a JSON object of limited size."""
    if type(value) is not dict or len(json.dumps(value, allow_nan=False).encode()) > FREE:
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


class Store:
    def __init__(self, path=None):
        self.path, self._lock = Path(path) if path else folder() / "halo.json", threading.RLock()
        self.trouble = None
        self._data = self._read()

    def _read(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if type(data) is not dict or type(data.get("version")) is not int or \
                    any(type(data.get(k, v)) is not type(v) for k, v in EMPTY.items() if v is not None):
                raise ValueError
            if data["version"] > VERSION:       # written by a newer Splice XR: look, but do not touch
                self.trouble = "saved by a newer version"
            return {**copy.deepcopy(EMPTY), **data}
        except FileNotFoundError:
            pass
        except OSError:
            self.trouble = "cannot be read"
        except ValueError:
            try:        # keep what is there, for somebody to look at
                os.replace(self.path, self.path.with_suffix(".broken"))
            except OSError:
                self.trouble = "is damaged"
        return copy.deepcopy(EMPTY)

    def _change(self, edit):
        """edit(data) changes a copy. Only once that is on the disk does it count."""
        with self._lock:
            if self.trouble:
                raise OSError("The saved Halo settings " + self.trouble)
            data = copy.deepcopy(self._data)
            result = edit(data)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            new = self.path.with_suffix(".new")
            with open(new, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
                f.flush()
                os.fsync(f.fileno())
            os.replace(new, self.path)
            self._data = data
            return copy.deepcopy(result)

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
                raise ValueError("too many workspaces")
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
