"""Exercise the real event builder with fake Windows calls, even on Windows."""
import ctypes
from ctypes import wintypes
from contextlib import redirect_stderr, redirect_stdout
import io
import unittest
from unittest.mock import Mock, patch

from splicesend import keyboard


class Event(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("key", ctypes.c_int),
                ("scan", ctypes.c_int), ("flags", ctypes.c_int)]

    @property
    def ki(self):
        return self


class Typing(unittest.TestCase):
    def setUp(self):
        win = self.win = keyboard._Windows.__new__(keyboard._Windows)
        win._c, win._wintypes, win._input = ctypes, wintypes, Event
        u = self.user = win._user = Mock()
        u.OpenInputDesktop.return_value = 1
        u.GetUserObjectInformationW.side_effect = self.desktop
        u.GetForegroundWindow.return_value = 42
        u.GetAsyncKeyState.return_value = 0
        k = self.kernel = win._kernel = Mock()
        k.QueryFullProcessImageNameW.side_effect = self.image
        win._elevated = Mock(return_value=False)
        self.events = []
        u.SendInput.side_effect = self.accept
        self.keyboard = keyboard.Keyboard(win)

    def desktop(self, handle, kind, name, size, needed):
        name.value = "Default"
        return True

    def image(self, handle, flags, path, size):
        path.value = "editor.exe"
        return True

    def accept(self, count, events, size):
        self.events.extend((e.key, e.scan, e.flags) for e in events)
        return count

    def decoded(self):
        data = bytearray()
        for down, up in zip(self.events[::2], self.events[1::2]):
            self.assertEqual(down, (0, down[1], 4))
            self.assertEqual(up, (0, down[1], 6))
            data.extend(down[1].to_bytes(2, 'little'))
        return data.decode('utf-16-le')

    def test_unicode_and_controls(self):
        self.assertIs(self.keyboard.text(42, "é e\u0301 👩‍💻\0\t\b\x1b\x7f\x90"), True)
        self.assertEqual(self.decoded(), "é e\u0301 👩‍💻")

    def test_invisible(self):
        remove = "".join(map(chr, [*range(0x202a, 0x202f), *range(0x2066, 0x206a), 0x200b, 0x2060, 0xfeff]))
        remove += "\u200e\u200f\u061c\u00ad" + "".join(map(chr, range(0xe0000, 0xe0080)))
        keep = "\u200d\u200c\ufe0f"
        self.assertEqual(self.keyboard.text(42, remove), "Nothing to type.")
        self.assertIs(self.keyboard.text(42, remove + keep), True)
        self.assertEqual(self.decoded(), keep)

    def test_partial_error(self):
        self.user.SendInput.side_effect = [64, OSError()]
        self.assertIn("already", self.keyboard.text(42, "x" * 33))

    def test_breaks(self):
        text = "a\r\nb\rc\nd\u2028e\u2029f\x85g"
        self.assertIs(self.keyboard.text(42, text), True)
        self.assertEqual(self.decoded(), "a b c d e f g")
        self.events.clear()
        self.assertIs(self.keyboard.text(42, text, keep_lines=True), True)
        self.assertEqual(self.decoded(), "a\rb\rc\rd\re\rf\rg")

    def test_limit_and_validation(self):
        for text in ("😀" * 2001, "\ud800", None, "\t", ""):
            self.assertIsInstance(self.keyboard.text(42, text), str)
        self.assertIsInstance(self.keyboard.text(42, "a", keep_lines="false"), str)
        self.assertFalse(self.events)
        self.assertIs(self.keyboard.text(42, "😀" * 2000), True)
        self.assertEqual(self.decoded(), "😀" * 2000)

    def test_keys(self):
        for bad in ("Ctrl+V", "Delete", 13, {}, None):
            self.assertIsInstance(self.keyboard.key(42, bad), str)
        self.assertFalse(self.events)
        for name, code in zip(("Enter", "Backspace", "Tab", "Escape", "ArrowLeft",
                               "ArrowUp", "ArrowRight", "ArrowDown"), (13, 8, 9, 27, 37, 38, 39, 40)):
            self.assertIs(self.keyboard.key(42, name), True)
            flag = int(code >= 37)
            self.assertEqual(self.events[-2:], [(code, 0, flag), (code, 0, flag + 2)])

    def test_protected(self):
        for elevation in (True, None):
            self.win._elevated.return_value = elevation
            self.assertIsInstance(self.keyboard.text(42, "a"), str)
        self.win._elevated.return_value = False
        self.kernel.OpenProcess.return_value = None
        self.assertIn("permissions", self.keyboard.key(42, "Enter"))
        self.assertFalse(self.events)

    def test_lock_and_security_prompt(self):
        self.user.OpenInputDesktop.return_value = None
        self.assertIn("locked", self.keyboard.text(42, "a"))
        self.user.OpenInputDesktop.return_value = 1

        def prompt(handle, flags, path, size):
            path.value = "Consent.exe"
            return True

        self.kernel.QueryFullProcessImageNameW.side_effect = prompt
        self.assertIn("security", self.keyboard.key(42, "Enter"))
        self.assertFalse(self.events)

    def test_focus_and_modifiers(self):
        self.assertIn("front", self.keyboard.text(43, "a"))
        self.user.GetAsyncKeyState.return_value = -32768
        self.assertIn("Release", self.keyboard.key(42, "Tab"))
        self.assertFalse(self.events)

    def test_focus_changes(self):
        def switch(*args):
            self.user.GetForegroundWindow.return_value = 43
            return self.accept(*args)

        self.user.SendInput.side_effect = switch
        reason = self.keyboard.text(42, "a" * 31 + "😀" + "b" * 100)
        self.assertIn("front", reason)
        self.assertIn("already", reason)
        self.assertEqual(self.decoded(), "a" * 31 + "😀")

    def test_short_pair_releases_key(self):
        self.user.SendInput.side_effect = [1, 1]
        self.assertIn("refused", self.keyboard.key(42, "Enter"))
        count, pointer, size = self.user.SendInput.call_args.args
        release = ctypes.cast(pointer, ctypes.POINTER(Event)).contents
        self.assertEqual((count, release.key, release.flags), (1, 13, 2))

    def test_private(self):
        secret = "synthetic-private-draft"
        output = io.StringIO()
        with self.assertNoLogs(), redirect_stdout(output), redirect_stderr(output):
            self.assertIs(self.keyboard.text(42, secret), True)
            self.user.SendInput.side_effect = OSError(secret)
            reason = self.keyboard.text(42, secret)
            self.assertIsInstance(reason, str)
            self.assertNotIn(secret, reason)
            self.user.SendInput.side_effect = None
            self.user.SendInput.return_value = 1
            self.assertIn("refused", self.keyboard.text(42, secret))
        self.assertEqual(output.getvalue(), "")

    @patch("sys.platform", "linux")
    def test_linux(self):
        self.assertIn("Windows only", keyboard.Keyboard().text(42, "abc"))
