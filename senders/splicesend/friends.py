"""Opens the live view in a window of its own on this PC, to be shared in Discord. Windows only.

It is one fixed address in a browser that is already installed, with a profile of its own. That way the
owner's browser is left alone, and this window goes on drawing while other windows cover it.
"""
import os
from pathlib import Path
import subprocess
import threading

ADDRESS = "http://127.0.0.1:8768/"
BROWSERS = ("msedge.exe", "chrome.exe", "brave.exe")
AWAKE = ("--disable-features=CalculateNativeWinOcclusion", "--disable-backgrounding-occluded-windows",
         "--disable-renderer-backgrounding", "--disable-background-timer-throttling")


def browser():
    """The full path of an installed browser that can do this, or None."""
    import winreg
    for name in BROWSERS:
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                path = winreg.QueryValue(root, "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\" + name).strip('"')
            except OSError:
                continue
            if Path(path).is_file():
                return path
    return None


class Friends:
    def __init__(self, find=browser, run=subprocess.Popen, home=None):
        self._find, self._run, self._lock, self._open = find, run, threading.Lock(), None
        self._home = home or Path(os.environ.get("LOCALAPPDATA", ".")) / "SpliceXR" / "live-view"

    def show(self):
        """True if a window was opened, False if it is still open."""
        with self._lock:
            if self._open and self._open.poll() is None:
                return False
            path = self._find()
            if not path:
                raise OSError("No browser for the live view.")
            self._open = self._run([path, "--app=" + ADDRESS, f"--user-data-dir={self._home}", "--window-size=1280,760",
                                    "--no-first-run", "--no-default-browser-check", *AWAKE])
            return True

    def show_if_asked(self, note):
        """Open it once at the start, if this small file was put next to the program. True if it did."""
        try:
            Path(note).unlink()
        except OSError:
            return False
        return self.show()


if __name__ == "__main__":        # show-friends.bat
    Friends().show()
