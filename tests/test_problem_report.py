import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import problem_report


class Report(unittest.TestCase):
    def test_preview_and_privacy(self):
        with tempfile.TemporaryDirectory() as tmp:
            sender = Path(tmp)
            output = sender / "report.zip"
            marker = "PLANTED"
            private = " ".join([marker, marker + chr(64) + "example.invalid",
                                "192.0.2.7", "token=" + marker, "title=" + marker,
                                "C:/Users/" + marker, "host-" + marker])
            (sender / "phone.py").write_text("# " + private)
            (sender / "remembered.txt").write_text("control sound " + marker + "\n")
            (sender / "camera.jpg").write_text(private)
            (sender / "mouse-log.txt").write_text("12:34:56 refused: " + private)
            (sender / "speed-log.txt").write_text(
                "12:34:56 screen 1: taken 3.0/s in 11 ms, made 3.0/s in 4 ms, sent 3.0/s, JPEG during grab 0%\n"
                "12:34:56 screen 2: taken 3.0/s in 12 ms, made 3.0/s in 5 ms, sent 3.0/s, JPEG during grab 0%, WGC 3.0/s\n"
                "12:34:56 phone: drew 2.0/s, reply 7 ms, load 8 ms\n"
                "12:34:56 phone: drew 2.0/s, reply 9 ms, load 8 ms " + private)
            preview = io.StringIO()

            def approve(prompt):
                self.assertIn("recent_error_counts", preview.getvalue())
                self.assertFalse(output.exists())
                return "yes"

            with patch("sys.stdout", preview), patch("builtins.input", side_effect=approve):
                problem_report.save(sender, output)
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(archive.namelist(), ["report.json"])
                payload = archive.read("report.json").decode()
            self.assertIn(payload, preview.getvalue())
            for planted in private.split():
                self.assertNotIn(planted, preview.getvalue())
                self.assertNotIn(planted.encode(), output.read_bytes())
            doc = json.loads(payload)
            self.assertEqual(doc["settings"], {"remember_control": True, "remember_clipboard": False, "remember_sound": True})
            self.assertEqual(doc["recent_error_counts"], {"refused": 1})
            self.assertEqual(doc["recent_timings_ms"], [{"capture": 11, "encode": 4}, {"capture": 12, "encode": 5},
                                                        {"reply": 7, "load": 8}])

    def test_decline(self):
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.input", return_value="no"), \
                patch("sys.stdout", io.StringIO()):
            root = Path(tmp)
            problem_report.save(root, root / "out.zip")
            self.assertFalse(list(root.iterdir()))
