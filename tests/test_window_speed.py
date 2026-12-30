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
    def test_live_backend_session_lifetime(self):
        from splicesend.popout import Backend, Feed
        from splicesend.wgc import WindowCapture
        self.window = Mock(key=(17, 39))
        self.window.find.return_value = (17, "visible", "outer")
        self.session = Mock()
        handlers = {}
        self.session.event.side_effect = lambda f: handlers.setdefault(f.__name__, f)
        from splicesend.monitors import Monitor
        feed = Feed()
        self.window.monitor.return_value = m = Monitor('window-6', 'test', 0, 0, 1, 1)
        def factory(window):
            c = WindowCapture(window, factory=Mock(return_value=self.session))
            handlers["on_frame_arrived"](SimpleNamespace(width=1, height=1, frame_buffer=memoryview(b"test")), None)
            return c
        selected = True
        backend = Backend(self.window, feed, lambda: selected, factory)
        self.addCleanup(backend.close)
        self.assertEqual(backend.grab(m), (1, 1, b"test"))
        self.assertTrue(backend.event_driven)
        selected = False
        backend.grab(m)
        self.window.grab.assert_called_once()
        self.assertFalse(backend.event_driven)
        selected = True
        backend.grab(m)
        self.window.monitor.return_value = None
        with self.assertRaises(stream.CaptureError):
            backend.monitors()
        self.assertFalse(backend.event_driven)
        self.window.monitor.return_value = m
        backend.grab(m)
        feed.close()
        with self.assertRaises(stream.CaptureError):
            backend.monitors()
        self.assertFalse(backend.event_driven)
        self.assertEqual(self.session.start_free_threaded.return_value.stop.call_count, 3)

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

    def test_letterbox_and_empty_frame(self):
        block = len(windows._ZERO_BLOCK)
        for count in (16, block, block+1, block*2, block*3+5):
            data = bytearray(count)
            self.assertTrue(windows._blank(bytes(data)))
            for i in (0, count//2, count-1, *range(block-1, count, block)):
                data[i] = 1
                self.assertFalse(windows._blank(bytes(data)))
                data[i] = 0

    def test_frame_notification(self):
        feed = phone.SideFeed()
        feed.publish(6, b'first')
        n = feed.latest()[0]
        feed.publish(6, bytes(bytearray(b'first')))
        self.assertEqual(feed.latest()[0], n)
        feed.publish(6, b'second')
        # A frame that arrived before we started waiting must not cost another period.
        with patch.object(feed._lock, 'wait', side_effect=AssertionError):
            feed.wait_for_frame(n, 1)
        last = feed.latest()[0]
        feed.close()
        feed.publish(6, b'late')
        with patch.object(feed._lock, 'wait', side_effect=AssertionError):
            feed.wait_for_frame(last, 1)
        self.assertIsNone(feed.latest())

    def test_closed_slot_does_not_follow_replacement(self):
        first, second = phone.SideFeed(), phone.SideFeed()
        first.publish(6, b'first')
        second.publish(6, b'second')
        handler = Mock(headers={'X-Splice-Viewer': 'sample12', 'X-Five-Quality': 'full'})
        handler.server.desk = Desk()
        handler.server.given = {}
        handler.server.given_lock = handler.server.desk.lock
        handler.server.popouts.feed.return_value = second
        phone.Phone.flow(handler, 6, first)
        handler.reply.assert_called_once_with(status=404)

    def test_monitor_notification(self):
        desk = Desk()
        desk.publish(0, b'a')
        number = desk.snapshot(0)['number']
        desk.publish(0, b'b')
        with patch.object(desk.frames[0], 'wait', side_effect=AssertionError):
            desk.wait_for_frame(0, number, 1)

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
            now[0] += wait or .25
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
