import threading
import time
import unittest

try:
    from pythonosc.dispatcher import Dispatcher
    from pythonosc.osc_server import BlockingOSCUDPServer
    from pythonosc.udp_client import SimpleUDPClient
except ImportError:
    raise unittest.SkipTest("Install python-osc for Ableton tests")

from splicesend.ableton import Link


class Fake(BlockingOSCUDPServer):
    def __init__(self):
        dispatch = Dispatcher()
        dispatch.set_default_handler(self.handle_message)
        super().__init__(("127.0.0.1", 11000), dispatch)
        self.out = SimpleUDPClient("127.0.0.1", 11001)
        self.events = []

    def handle_message(self, path, *args):
        self.events.append((path, args, time.monotonic()))
        replies = {"tempo": [120], "selected_device": [2, 3], "selected_track": [2],
                   "is_playing": [1], "name": ["Mix"], "value": [.5], "min": [0], "max": [1]}
        if "/get/" in path:
            self.out.send_message(path, list(args) + replies[path.split("/")[-1]])


class TestLink(unittest.TestCase):
    def test_session(self):
        with Fake() as server:
            client = Link()
            self.addCleanup(client.close)
            self.addCleanup(server.out._sock.close)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                self.assertEqual(client.state(), dict(tempo=120, selected_track=2, is_playing=1))
                self.assertEqual(client.device(), (2, 3, [("Mix", .5, 0, 1)]))
                client.action("play")
                client.action("record", True)
                client.action("duplicate_clip", 2, 0, 2, 1)
                self.assertRaises(NotImplementedError, client.action, "quantize")
                self.assertRaises(ValueError, client.notes, 2, 1, 0, [0], [(61, 0, 1, 100)])
                client.notes(2, 1, 0, [0], [(60, 0, 1, 100)])
                self.assertTrue(client.set_parameter(0, 3, .05))
                client.state()
                data = {p: a for p, a, t in server.events}
                self.assertEqual(data["/live/song/start_playing"], ())
                self.assertEqual(data["/live/song/set/record_mode"], (1,))
                self.assertEqual(data["/live/clip_slot/duplicate_clip_to"], (2, 0, 2, 1))
                self.assertEqual(data["/live/clip/add/notes"], (2, 1, 60, 0, 1, 100, 0))
                ramps = [(a, t) for p, a, t in server.events if "/set/parameter/" in p]
                self.assertEqual(ramps[-1][0], (2, 3, 0, 1))
                self.assertEqual(len(ramps), 3)
                self.assertGreater(ramps[-1][1] - ramps[0][1], .031)
            finally:
                server.shutdown()
                thread.join()
        self.assertIsNone(client.state())
        with Fake() as restarted:
            self.addCleanup(restarted.out._sock.close)
            threading.Thread(target=restarted.serve_forever, daemon=True).start()
            try:
                self.assertEqual(client.state()["tempo"], 120)
            finally:
                restarted.shutdown()
