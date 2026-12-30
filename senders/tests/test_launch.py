import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from splicesend.launch import open_local


class StremioTest(unittest.TestCase):
    def test_starts_the_installed_program_only(self):
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, LOCALAPPDATA=home), \
                patch("splicesend.launch.subprocess.Popen") as start:
            self.assertRaises(FileNotFoundError, open_local, "stremio")
            old, new = (Path(home) / "Programs" / p for p in ("LNV/Stremio-4/stremio.exe", "Stremio/stremio-shell-ng.exe"))
            for app in (old, new):
                app.parent.mkdir(parents=True)
                app.touch()
                open_local("stremio")
                start.assert_called_with([str(app)], cwd=app.parent)


if __name__ == "__main__":
    unittest.main()
