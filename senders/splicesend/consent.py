"""A yes or no that only somebody at the PC can give. Windows only.

While the question is on the screen the phone's mouse does nothing, so the phone cannot answer it itself.
No answer means no.
"""
import ctypes
import secrets
import sys
import threading

WAIT = 30        # seconds


def box(title, text, wait=WAIT):
    """True only for a click on Yes. No is the default button."""
    if not sys.platform.startswith("win"):
        return False
    show = ctypes.WinDLL("user32").MessageBoxTimeoutW
    show.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_ushort, ctypes.c_uint]
    # Yes and No, a warning sign, No is the default, in front of everything
    return show(None, text, title, 0x4 | 0x30 | 0x100 | 0x40000 | 0x10000, 0, wait * 1000) == 6


class Consent:
    def __init__(self, ask=box, freeze=lambda on: None, tell=lambda state: None):
        """freeze(True) must stop all input from the phone. tell(state) hears each change."""
        self._ask, self._freeze, self._tell = ask, freeze, tell
        self._lock, self.state = threading.Lock(), dict(id=None, what=None, state="none")

    def request(self, what, text, done):
        """Put the question. Returns its id at once, or None while another one is open. done(yes) runs after the answer."""
        with self._lock:
            if self.state["state"] == "waiting":
                return None
            key = secrets.token_hex(6)
            self.state = dict(id=key, what=what, state="waiting")
        self._tell(self.state)
        threading.Thread(target=self._run, args=(key, what, text, done), name="consent", daemon=True).start()
        return key

    def _run(self, key, what, text, done):
        yes = False
        try:
            self._freeze(True)
            yes = self._ask("Splice XR", text) is True
        except Exception:        # a question that could not be asked was not answered with yes
            yes = False
        finally:
            self._freeze(False)
        result = "allowed" if yes else "denied"
        try:
            done(yes)
        except Exception:
            result = "failed"
        with self._lock:
            self.state = dict(id=key, what=what, state=result)
        self._tell(self.state)
