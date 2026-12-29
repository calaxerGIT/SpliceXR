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
    """Owns every virtual monitor that this program made, and removes them when it ends for any reason."""

    def available(self):
        """(True, "") or (False, why not, in words for the owner)."""
        return False, "No virtual display driver is installed."

    def add(self, width, height, hz=60):
        """Make one and wait until Windows shows it. Returns a Display, with its real position."""
        raise DisplayError(self.available()[1])

    def remove(self, key):
        """Safe to call twice."""

    def close(self):
        """Remove them all."""
