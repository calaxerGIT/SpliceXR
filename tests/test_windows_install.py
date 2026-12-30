import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import windows_install as manager


class Install(unittest.TestCase):
    def test_lifecycle(self):
        def stage(root, sha):
            folder = root / ("release-" + sha)
            (folder / "senders").mkdir(parents=True)
            return folder

        a, b = "a"*40, "b"*40
        with tempfile.TemporaryDirectory() as tmp, patch.object(manager, "stage", stage), \
                patch.object(manager, "probe") as probe, patch.object(manager, "shortcut") as shortcut, \
                patch("builtins.input", return_value="yes") as answer:
            root = Path(tmp) / "app"
            state = root / "versions.json"
            manager.switch(root, "install", a)
            shortcut.assert_called_once_with()
            original = state.read_bytes()
            pref = Path("senders/remembered.txt")
            (root / manager.versions(state)[0][1] / pref).write_text("control")
            answer.return_value = "no"
            manager.switch(root, "update", b)
            self.assertEqual(state.read_bytes(), original)
            answer.return_value = "yes"
            probe.side_effect = RuntimeError
            self.assertRaises(RuntimeError, manager.switch, root, "update", b)
            self.assertEqual(state.read_bytes(), original)
            probe.side_effect = None
            manager.switch(root, "update", b)
            sha, folder = manager.versions(state)[0]
            self.assertEqual(sha, b)
            self.assertEqual((root / folder / pref).read_text(), "control")
            manager.switch(root, "undo")
            self.assertEqual(manager.versions(state)[0][0], a)
            with patch.object(manager, "home", return_value=root), patch("sys.argv", ["", "uninstall"]):
                manager.main()
            self.assertFalse(root.exists())
            shortcut.assert_called_with(True)

    def test_reject_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "versions.json"
            state.write_text(json.dumps([["a"*40, ".."]]))
            self.assertRaises(ValueError, manager.versions, state)
