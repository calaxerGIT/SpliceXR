"""Synthetic PC mixer. No device access."""
import threading
import unittest
from unittest.mock import Mock

from splicesend.volume_slide import VolumeSlide


class Volume(unittest.TestCase):
    def begin(self, seconds=3):
        self.mix = Mock()
        self.mix.listing.return_value = {"pc": {"volume": .36, "muted": True}}
        self.slide = VolumeSlide(seconds)
        result = self.slide.request(self.mix, {"slide": "begin"})
        self.assertEqual(result["volume"], .36)
        self.token = result["token"]

    def send(self, op):
        self.slide.request(self.mix, dict(slide=op, volume=.75, token=self.token))

    def test_failed_change(self):
        self.begin()
        self.send("move")
        self.mix.change.side_effect = [False, True]
        with self.assertRaises(ValueError):
            self.send("finish")
        self.mix.change.assert_called_with("pc", .36)
        with self.assertRaises(ValueError):
            self.send("move")

    def test_missing_confirmation(self):
        self.begin(.1)
        restored = threading.Event()
        self.mix.change.side_effect = lambda ident, level: (level == .36 and restored.set()) or True
        self.send("finish")
        self.assertTrue(restored.wait(2))
        self.mix.change.assert_called_with("pc", .36)

    def test_confirm(self):
        self.begin()
        self.send("finish")
        self.send("confirm")
        self.assertIsNone(self.slide.timer)
        self.mix.change.assert_called_once_with("pc", .75)

    def test_cancel(self):
        self.begin()
        self.send("move")
        self.send("cancel")
        self.mix.change.assert_called_with("pc", .36)
