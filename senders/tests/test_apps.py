import unittest
from unittest.mock import Mock

from splicesend.apps import Apps, shortcut
from splicesend.monitors import CaptureError, Monitor


class AppTest(unittest.TestCase):
    def test_priority_shortcuts(self):
        self.assertEqual(shortcut("chrome.exe", "Live - YouTube"), ("youtube", True))
        for exe, group in [("msedge.exe", "browser"), ("Discord.exe", "discord"),
                           ("Ableton Live 12 Suite.exe", "ableton"), ("explorer.exe", "explorer"),
                           ("stremio-shell-ng.exe", "stremio"), ("stremio-runtime.exe", None),
                           ("notepad.exe", None)]:
            self.assertEqual(shortcut(exe, "Notes")[0], group)
        self.assertEqual(shortcut("notepad.exe", "YouTube"), (None, False))

    def setUp(self):
        self.desktop = Mock()
        self.desktop.windows.return_value = [77]
        self.desktop.describe.return_value = ((77, 18), dict(title="Editor", minimized=False, slot=0))
        self.apps = Apps({0: "pc"}, lambda: [Monitor("pc", "", 0, 0, 640, 480),
                                              Monitor("other", "", 640, 0, 640, 480)], self.desktop)
        self.token = self.apps.listing()[0]["id"]

    def test_only_shared_monitors_and_known_ids(self):
        self.desktop.describe.assert_called_with(77, {(0, 0, 640, 480): 0})
        self.assertEqual(self.apps.listing()[0]["id"], self.token)
        self.assertRaises(CaptureError, self.apps.focus, "77")
        self.desktop.describe.return_value = ((77, 19), {})
        self.assertRaises(CaptureError, self.apps.focus, self.token)
        self.desktop.activate.assert_not_called()
        self.desktop.windows.return_value = []
        self.apps.listing()
        self.assertRaises(CaptureError, self.apps.preview, self.token)

    def test_live_jpeg_and_minimized(self):
        self.desktop.picture.return_value = 2, 1, bytes(8)
        self.assertTrue(self.apps.preview(self.token).startswith(b"\xff\xd8"))
        self.desktop.describe.return_value[1]["minimized"] = True
        self.assertRaises(CaptureError, self.apps.preview, self.token)
        self.desktop.picture.assert_called_once_with(77)
        self.desktop.activate.return_value = False
        self.assertRaises(CaptureError, self.apps.focus, self.token)
        self.desktop.activate.return_value = True
        self.assertEqual(self.apps.focus(self.token), 0)
        self.desktop.activate.assert_called_with(77, None)


class ActivateTest(unittest.TestCase):
    """Windows refuses a background program that did not make the latest input."""
    def desktop(self, minds_input=True):
        from splicesend.apps import Desktop
        d, state = Desktop.__new__(Desktop), dict(front=1, ours=False)
        d._u = Mock()
        d._u.IsIconic.return_value = False
        d._u.GetForegroundWindow.side_effect = lambda: state["front"]
        d._u.SetForegroundWindow.side_effect = lambda h: state.update(front=h) if state["ours"] and minds_input else 0
        return d, lambda: state.update(ours=True)

    def test_needs_the_nudge(self):
        d, nudge = self.desktop()
        self.assertFalse(d.activate(77))
        self.assertTrue(d.activate(77, nudge))

    def test_says_so_when_refused(self):
        d, nudge = self.desktop(minds_input=False)
        self.assertFalse(d.activate(77, nudge))
        self.assertEqual(d._u.SetForegroundWindow.call_count, 3)
