"""Sender integration checks using synthetic frames and simulated time."""
import ctypes
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "senders"))
import phone
from server import Desk
from splicesend import stream, windows


class Speed(unittest.TestCase):
    def test_overlap_counter(self):
        worker = stream.Stream(1, '', None, None)
        during = []
        def grab(_):
            during.append(worker._clock())
            return 'frame'
        worker._frame = grab
        with patch('time.monotonic', side_effect=[1, 3, 4, 6, 9]):
            before = worker._clock()
            self.assertEqual(worker._timed_frame(None), 'frame')
            after = worker._clock()
        self.assertEqual(before, (1, 0))
        self.assertEqual(during, [(4, 1)])
        self.assertEqual(after, (9, 3))

    def test_crop(self):
        raw = ctypes.create_string_buffer(bytes(range(120)))
        self.assertEqual(windows._pixels(raw, 6, 5, 1, 1, 4, 2),
                         raw[28:44] + raw[52:68])
        self.assertEqual(windows._pixels(raw, 6, 5, 0, 1, 6, 1), raw[24:48])
        for x in (-1, 4):
            with self.assertRaises(stream.CaptureError):
                windows._pixels(raw, 6, 5, x, 0, 3, 5)
        with self.assertRaises(stream.CaptureError):
            windows._pixels(ctypes.create_string_buffer(120), 6, 5, 0, 0, 6, 5)

    def test_phone_and_mirror(self):
        desk = Desk()
        priority = SimpleNamespace(slot=2, asked=desk.asked)
        streams = [stream.Stream(i, '', None, None, 45, priority=priority) for i in (1, 2)]
        self.assertEqual(streams[0]._pace(), stream.UNSEEN)
        for handler, slot, quality in [(phone.Phone, 1, 'full'), (phone.Watch, 2, 'swift'),
                                       (phone.Watch, 1, 'preview')]:
            handler.wanted(SimpleNamespace(server=SimpleNamespace(desk=desk),
                                            headers={'X-Five-Quality': quality}), slot)
        self.assertTrue(streams[0]._wake.is_set())
        for worker in streams:
            self.assertEqual(worker._pace(), 1/45)
        with patch('time.monotonic', return_value=time.monotonic()+4):
            self.assertEqual(streams[0]._pace(), stream.UNSEEN)

    def test_idle_heartbeat(self):
        # A static picture is verified every 450 ms. Lose one refresh and delay the next.
        relay = Mock()
        worker = stream.Stream(1, '', None, relay)
        now, delivered = [10.0], []
        worker._confirmed = (10., 10.)
        worker.box.put((10., b'picture', 0))
        first = worker.box.take(0)

        def take(wait):
            if not relay.publish.call_count:
                return first
            now[0] += wait
            worker._confirmed = (10., 10. + int((now[0]-10)/.45)*.45)
            if now[0] > 12:
                worker._halt.set()
            return None

        def publish(slot, pic):
            self.assertEqual(pic, b'picture')
            if relay.publish.call_count == 2:
                return  # silently lost
            if relay.publish.call_count == 3:
                now[0] += .65
            delivered.append(now[0])
            if len(delivered) == 3:
                worker._drop()  # no further repeats after a capture failure

        worker.box.take = take
        relay.publish.side_effect = publish
        with patch('time.monotonic', side_effect=lambda: now[0]):
            worker._publish()
        self.assertEqual(len(delivered), 3)
        self.assertLess(max(b-a for a,b in zip(delivered, delivered[1:])), 1.5)

    def test_preview_numbers(self):
        desk = Desk()
        desk.publish(0, b'a')
        handler = Mock(headers={'X-Five-Quality': 'preview'}, server=SimpleNamespace(desk=desk))
        phone.Phone.frame(handler, 0)
        self.assertEqual(handler.reply.call_args.kwargs['Frame'], desk.snapshot(0)['number'])
        phone.Phone.side_frame(handler, SimpleNamespace(latest=lambda: (12, b'b')))
        self.assertEqual(handler.reply.call_args.kwargs['Frame'], 12)


if __name__ == '__main__':
    unittest.main()
