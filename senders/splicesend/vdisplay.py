"""Virtual monitors for app windows. Windows only, and only when the owner has installed the driver himself.

The rest of the program uses nothing but this interface. Nothing here installs or trusts a driver.
"""
from dataclasses import dataclass


class DisplayError(Exception):
    """No virtual monitor could be made or kept. The caller goes back to capturing the window itself."""


@dataclass(frozen=True)
class Display:
    key: int              # ours, for remove()
    device: str           # Windows' name, such as \\\\.\\DISPLAY5
    left: int
    top: int
    width: int
    height: int
    hz: int


class Displays:
    """Owns every virtual monitor that this program made, and removes them when it ends for any reason.

    What the rest counts on: every method may be called from any thread. The monitors go away by themselves when
    this program is killed. They extend the desktop, are never the primary monitor, lie beside the real ones
    without moving them, and are not turned: an upright one is made upright, at 100% scale. The owner's other
    monitors keep their sizes and places."""

    def available(self):
        """(True, "") or (False, why not, in words for the owner). Quick, and changes nothing."""
        return False, "No virtual display driver is installed."

    def add(self, width, height, hz=60):
        """Make one and wait until Windows shows it. Returns a Display, with its real position. The caller waits
        2.5 seconds for it and the window together, and calls remove() for one that comes later."""
        raise DisplayError(self.available()[1])

    def remove(self, key):
        """Within a second or so, because our own window closing leaves five for everything. Safe to call twice."""

    def close(self):
        """Remove them all. Safe to call twice."""
