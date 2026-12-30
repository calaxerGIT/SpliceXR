import sys
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "senders"))
from splicesend.wgc import CaptureError, WindowCapture
from capture_bench import BITS, marker, report, run_trials
import multiprocessing as mp
import os
import time


def synthetic_child(width, height, times, writer, cancel):
    times[0] = time.perf_counter()
    writer.send((123, (width, height)))
    writer.close()
    cancel.wait(10)


class CaptureTest(unittest.TestCase):
    def test_isolated_card(self):
        calls = []
        def sample(name, trial, key, size, times, cancel):
            self.assertEqual(size, (1600, 900))
            self.assertEqual(key[0], 123)
            self.assertNotEqual(key[1], os.getpid())
            self.assertLessEqual(0, time.perf_counter()-times[0])
            self.assertGreater(times[0], 0)
            calls.append((trial, name))
        run_trials(mp.get_context("spawn"), 1600, 900, sample, synthetic_child)
        self.assertEqual(calls, [(1, 'PrintWindow'), (1, 'WGC'), (2, 'WGC'), (2, 'PrintWindow'),
                                 (3, 'PrintWindow'), (3, 'WGC'), (4, 'WGC'), (4, 'PrintWindow')])

    def test_bgra(self):
        for number in (0, 1, 42, 32768, 65535):
            code = (number ^ (number >> 1)) * 2 + 1
            row = b"".join(bytes([255 if code & (1 << i) else 0])*4*50 for i in range(BITS+2))
            self.assertEqual(marker(row*300, 900, 300), number)
        self.assertIsNone(marker(bytes(900*300*4), 900, 300))
        self.assertIsNone(marker(bytes([255])*900*300*4, 900, 300))
        self.assertIsNone(marker(b"", 900, 300))

    def test_a_bar_that_is_not_repainted_reads_as_an_old_picture(self):
        """Why the card has to fit on the screen."""
        def shown(n, stuck=0):
            code = (((n ^ (n >> 1)) & ~stuck) << 1) | 1
            row = b"".join((b"\xff" if code & (1 << (x*(BITS+2)//720)) else b"\0")*4 for x in range(720))
            return marker(row*300, 720, 300)
        self.assertEqual([shown(n) for n in (1023, 1024, 1188)], [1023, 1024, 1188])
        self.assertEqual([shown(n, 1 << 10) for n in (1023, 1024, 1029, 1188)], [1023, 1023, 1018, 859])

    def test_metrics(self):
        result = report([0, 1, 1.25, 1.5, 1.75, 2],
                        [(0, .9), (1, 1.01), (1, 1.02), (None, 1.3), (3, 1.52), (5, 2)], 1, 2)
        self.assertEqual(result, dict(source_fps=4, unique_fps=2, unseen=2, repeats=1,
                                     invalid_or_boundary=1, age_ms_p50=10, age_ms_p95=20, gap_ms_p95=510))
        self.assertIsNone(report([], [], 0, 1)["gap_ms_p95"])


class WindowTest(unittest.TestCase):
    def setUp(self):
        self.window = Mock(key=(17, 39))
        self.window.find.return_value = (17, "visible", "outer")
        self.session = Mock()
        self.handlers = {}
        self.session.event.side_effect = lambda f: self.handlers.setdefault(f.__name__, f)
        self.factory = Mock(return_value=self.session)

    def start(self, method="auto"):
        c = WindowCapture(self.window, method=method, factory=self.factory)
        self.addCleanup(c.close)
        return c

    def emit(self, data):
        frame = SimpleNamespace(width=1, height=1, frame_buffer=memoryview(data))
        self.handlers["on_frame_arrived"](frame, None)

    def test_latest_owned_bytes(self):
        c = self.start()
        self.factory.assert_called_once_with(window_hwnd=17, cursor_capture=False)
        self.emit(b"1234")
        buf = bytearray(b"abcd")
        self.emit(buf)
        buf[:] = b"xxxx"
        self.assertEqual(c.read(0), (1, 1, b"abcd"))
        self.assertIsNone(c.read(0))
        self.window.capture.assert_not_called()
        c.close()
        self.session.start_free_threaded.return_value.stop.assert_called_once()
        with self.assertRaises(CaptureError):
            c.read(0)

    def test_live_quiet_resize_blank_and_recovery(self):
        c = self.start()
        fallback = self.window.capture.return_value = (1, 1, b"same")
        self.emit(b"abcd")
        self.assertEqual(c.read(0, expected_size=(1, 1))[2], b"abcd")
        self.assertEqual(c.last_method, "WGC")
        self.assertEqual(c.read(0, expected_size=(1, 1)), fallback)
        self.assertEqual(c.last_method, "PrintWindow")
        self.emit(b"defg")
        self.assertEqual(c.read(0, expected_size=(2, 2)), fallback)
        self.emit(bytes(4))
        self.assertEqual(c.read(0, expected_size=(1, 1)), fallback)
        self.emit(b"new!")
        self.assertEqual(c.read(0, expected_size=(1, 1))[2], b"new!")
        self.assertEqual(c.last_method, "WGC")

    def test_invalid_handle(self):
        for hwnd in (0, None, -1, True):
            self.window.key = (hwnd, 39)
            with self.assertRaises(CaptureError):
                self.start()
        self.factory.assert_not_called()

    def test_ineligible_during_read(self):
        c = self.start()
        self.emit(b"abcd")
        self.window.find.side_effect = [(17, 0, 0), None]
        with self.assertRaises(CaptureError):
            c.read(0)
        self.window.capture.assert_not_called()

    def test_replacement(self):
        c = self.start()
        self.window.key = (17, 40)
        with self.assertRaises(CaptureError):
            c.read(0)
        self.window.capture.assert_not_called()

    def test_wrong_handle(self):
        self.window.find.return_value = (18, 0, 0)
        with self.assertRaises(CaptureError):
            self.start()
        self.factory.assert_not_called()

    def test_fallback(self):
        c = self.start()
        self.handlers["on_closed"]()
        c.read(0)
        self.assertEqual(c.method, "PrintWindow")
        self.window.capture.assert_called_once_with(17, "visible", "outer")

    def test_unavailable(self):
        self.factory.side_effect = ImportError()
        self.start().read()
        self.window.capture.assert_called_once_with(17, "visible", "outer")
        with self.assertRaises(CaptureError):
            self.start("WGC")

    def test_no_silent_benchmark_fallback(self):
        c = self.start("WGC")
        self.emit(b"bad")
        with self.assertRaises(CaptureError):
            c.read(0)
        self.window.capture.assert_not_called()

    def test_print_only(self):
        self.start("PrintWindow").read()
        self.factory.assert_not_called()
        self.window.capture.assert_called_once_with(17, "visible", "outer")


if __name__ == "__main__":
    unittest.main()
