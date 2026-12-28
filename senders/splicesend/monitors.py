"""Monitor discovery, identity and pixel capture.

A monitor is addressed by an identifier derived from the hardware, never by its
position in a list, because positions change when displays are moved or unplugged.
"""
import hashlib
import os
import sys
from dataclasses import dataclass


class CaptureError(Exception):
    """This frame could not be captured. The caller should publish nothing."""


@dataclass(frozen=True)
class Monitor:
    id: str
    label: str
    left: int
    top: int
    width: int
    height: int
    primary: bool = False
    persistent: bool = True   # False: the id is only the current geometry

    @property
    def rect(self):
        return (self.left, self.top, self.width, self.height)


def _short(kind, text):
    return f"{kind}-{hashlib.sha256(text.encode()).hexdigest()[:10]}"


def identify(raw):
    """Turn mss monitor dictionaries (without the combined entry) into Monitors.

    Windows: the monitor device interface path, which survives rearranging and
    replugging into the same port. X11: EDID model, serial and date. Two identical
    monitors whose EDIDs carry no distinct serial also need the connector name, and it
    is always included in that case so that plugging in a twin does not change the id.
    """
    hardware = [m.get("unique_id") for m in raw]
    outputs = [m.get("output") for m in raw]
    found = []
    for m, hw, out in zip(raw, hardware, outputs):
        geometry = f'{m["width"]}x{m["height"]}+{m["left"]}+{m["top"]}'
        serial_missing = out and hw and "serial=" not in hw
        if hw and hardware.count(hw) == 1 and not serial_missing:
            ident, persistent = _short("mon", hw), True
        elif hw and out and list(zip(hardware, outputs)).count((hw, out)) == 1:
            ident, persistent = _short("mon", f"{hw}|{out}"), True
        elif out and outputs.count(out) == 1:
            ident, persistent = _short("out", out), True
        else:
            # Moving such a display changes its id, so capture stops, never drifts.
            ident, persistent = "pos-" + geometry, False
        name = " / ".join(x for x in (m.get("name"), out) if x) or "Unnamed monitor"
        found.append(Monitor(ident, name, m["left"], m["top"], m["width"], m["height"],
                             bool(m.get("is_primary")), persistent))
    return found


def unsupported_reason(environ=os.environ, platform=sys.platform):
    if platform.startswith("win"):
        return None
    if not platform.startswith("linux"):
        return "Only Windows and Linux (X11) are supported."
    if environ.get("WAYLAND_DISPLAY") or environ.get("XDG_SESSION_TYPE") == "wayland":
        return ("This is a Wayland session. Wayland does not let this tool read the screen, and "
                "XWayland would return black or partial images. Either log in with an "
                "'Xorg'/'X11' session, or use the browser sender at "
                "http://127.0.0.1:8765/sender, which asks through the desktop's own picker.")
    if not environ.get("DISPLAY"):
        return "DISPLAY is not set. Run this inside the desktop session you want to share."
    return None


class ScreenBackend:
    """Real capture through mss. Create and use each instance on a single thread."""

    def __init__(self, cursor=True):
        import mss
        self._mss = mss
        # mss draws the pointer on Linux only. On Windows the pointer is not included.
        self._options = {"with_cursor": True} if cursor and sys.platform.startswith("linux") else {}
        self._grabber = None
        self._layout = None

    def monitors(self):
        # A new instance is needed because mss caches the layout per instance.
        try:
            with self._mss.MSS() as probe:
                found = identify([dict(m) for m in probe.monitors[1:]])
        except (self._mss.ScreenShotError, OSError) as e:
            raise CaptureError(f"cannot list monitors: {e}") from e
        if found != self._layout:
            # An open screen handle can keep the old coordinate origin and then read a
            # neighbouring monitor (seen under Wine). Start afresh after any change.
            self.close()
            self._layout = found
        return found

    def grab(self, monitor):
        """Return (width, height, BGRX bytes) for the monitor's rectangle."""
        try:
            if self._grabber is None:
                self._grabber = self._mss.MSS(**self._options)
            shot = self._grabber.grab(dict(zip(("left", "top", "width", "height"), monitor.rect)))
            return shot.width, shot.height, shot.raw
        except (self._mss.ScreenShotError, OSError) as e:
            self.close()
            raise CaptureError(f"cannot capture: {e}") from e

    def close(self):
        if self._grabber is not None:
            try:
                self._grabber.close()
            except Exception:   # a dead display connection must not block recovery
                pass
            self._grabber = None
