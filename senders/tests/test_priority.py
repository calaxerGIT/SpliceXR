import http.client
import threading
import time
import unittest
from unittest.mock import patch

import phone
from server import Demand, server
from splicesend import stream
from splicesend.priority import Budget
from splicesend.relay import Relay
from splicesend.stream import Picture, Stream

FULL, BACK = 1/45, .1
ONE, TWO = "phone0001", "mirror002"


class Sharing(unittest.TestCase):
    """Several screens on a simulated clock. usual: seconds per picture of the selected one, which others slow."""

    def setUp(self):
        self.now = 1000.
        clock = patch("time.monotonic", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.asked = Demand()
        self.budget = Budget(self.asked)

    def run_for(self, seconds, usual=.033, slows=0., changes=lambda n: True, sizes=(.12, .12), look=None):
        """Slot 0 is selected, the others are visible beside it. Returns pictures per second, and every share."""
        due, count, shares, end = [self.now]*(1+len(sizes)), [0]*(1+len(sizes)), [], self.now+seconds
        recent = []
        while self.now < end:
            self.asked.record(0, True, ONE, .3)
            for s, size in enumerate(sizes, 1):
                self.asked.record(s, False, ONE, size)
            if look:
                look()
            for s in range(len(due)):
                if self.now < due[s]:
                    continue
                recent = [t for t in recent if self.now-t < 1]
                cost = usual*(1+slows*len(recent)) if s == 0 else .031
                pace = self.budget.pace(s, FULL, BACK)
                self.budget.took(s, self.now, cost, changes(count[s]))
                if s:
                    recent.append(self.now)
                count[s] += 1
                due[s] = self.now+max(pace, cost)
            shares.append(self.budget.share)
            self.now += .001
        return [n/seconds for n in count], shares

    def test_others_get_their_rate_back_when_they_do_no_harm(self):
        self.run_for(20)
        rates, _ = self.run_for(5)
        self.assertGreater(rates[0], 28)
        self.assertGreater(min(rates[1:]), 9)

    def test_others_give_way_and_it_does_not_swing(self):
        self.run_for(30, slows=.03)
        rates, shares = self.run_for(30, slows=.03)       # at 20 a second in total it would take 1.6 times as long
        self.assertGreater(rates[0], 25)
        self.assertGreater(min(rates[1:]), 1.5)           # but they never stop
        cuts = sum(b < a for a, b in zip(shares, shares[1:]))
        self.assertLessEqual(cuts, 4)

    def test_they_come_back_after_the_trouble(self):
        self.run_for(20, slows=.1)
        low = self.budget.share
        self.run_for(80)
        self.assertGreater(self.budget.share, 3*low)

    def test_a_larger_window_does_not_keep_the_others_down(self):
        self.run_for(20, usual=.023)
        self.run_for(60, usual=.040)                      # slower by itself, whatever the others do
        self.assertGreater(self.run_for(5, usual=.040)[0][1], 5)

    def test_a_film_counts_as_moving_and_typing_does_not(self):
        self.run_for(3, changes=lambda n: n % 5 != 0)     # 24 pictures a second, taken 30 times
        self.assertTrue(self.budget._use[0].moving(self.now))
        self.run_for(3, changes=lambda n: n % 6 == 0)
        self.assertFalse(self.budget._use[0].moving(self.now))
        self.assertAlmostEqual(self.budget.pace(1, FULL, BACK), BACK)

    def test_larger_and_moving_ones_get_more(self):
        self.run_for(1, sizes=(.3, .1, 0))
        large, small, hidden = (self.budget.pace(s, FULL, BACK) for s in (1, 2, 3))
        self.assertLess(large, small)
        self.assertEqual(hidden, Budget.HIDDEN)
        self.budget._use[1].changes.extend([False]*8)
        self.assertGreater(self.budget.pace(1, FULL, BACK), large)

    def test_the_relay_keeps_a_hidden_screen(self):
        self.assertLess(Budget.HIDDEN, stream.MAX_AGE)
        self.assertLess(2*Budget.HIDDEN + .25, 1.5)       # even when one is lost

    def test_two_viewers_do_not_demote_each_other(self):
        for _ in range(20):
            self.asked.record(1, True, ONE, 1)
            self.asked.record(2, False, ONE, 0)
            self.asked.record(2, True, TWO, .4)
            self.asked.record(1, False, TWO, .1)
            self.assertEqual([self.budget.pace(s, FULL, BACK) for s in (1, 2)], [FULL, FULL])
            self.assertEqual((self.asked.size(1), self.asked.size(2)), (1, .4))
            self.now += .1
        self.asked.record(3, True, ONE, 1)                # one of them looks elsewhere
        self.assertEqual([self.asked.selected(s) for s in (1, 2, 3)], [False, True, True])

    def test_old_pages_and_video_hold_a_screen_too(self):
        self.asked.record(1, True)
        self.asked.hold(2)                                # as the video branch calls it
        self.assertTrue(self.asked.selected(1) and self.asked.selected(2))
        self.now += 1.3
        self.assertFalse(self.asked.selected(1) or self.asked.selected(2))

    def test_using_a_screen_boosts_it_for_a_moment(self):
        self.run_for(5)
        before, event = self.budget.pace(2, FULL, BACK), self.asked.wakeup(1)
        event.clear()
        self.asked.touch(1)
        self.assertTrue(event.is_set())
        self.assertEqual(self.budget.pace(1, FULL, BACK), FULL)
        self.assertGreater(self.budget.pace(2, FULL, BACK), before)
        self.now += 1
        self.asked.record(1, False, ONE, .12)
        self.assertGreater(self.budget.pace(1, FULL, BACK), FULL)

    def test_coming_into_view_does_not_wait(self):
        event = self.asked.wakeup(1)
        self.asked.record(1, False, ONE, 0)
        self.assertFalse(event.is_set())
        self.asked.record(1, False, ONE, .2)
        self.assertTrue(event.is_set())


class Times(unittest.TestCase):
    def test_the_time_of_capture_reaches_the_page(self):
        import io
        from PIL import Image
        relay = server(0, share=True)
        srv = phone.phone_server(relay.desk, "me@example.com", port=0)
        for s in (relay, srv):
            s.daemon_threads = True
            threading.Thread(target=s.serve_forever, daemon=True).start()
            self.addCleanup(s.server_close)
            self.addCleanup(s.shutdown)
        raw = io.BytesIO()
        Image.new("RGB", (64, 36), "red").save(raw, "JPEG")
        at = time.monotonic()-.2
        Relay(relay.server_address[1]).publish(0, Picture(raw.getvalue(), at))
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
        c.request("GET", "/frame/0", headers={"Host": "x.ts.net", "Tailscale-User-Login": "me@example.com",
                                              "X-Five-Quality": "full", "X-Splice-Viewer": "abcdef123"})
        r = c.getresponse()
        r.read()
        c.close()
        self.assertEqual(r.status, 200)
        self.assertAlmostEqual(float(r.headers["Taken"]), at*1000, delta=.2)
        # Another clock, or nonsense, counts as now.
        for wrong in (at+99, at-99, float("nan")):
            relay.desk.screens[0]["live"] = None
            Relay(relay.server_address[1]).publish(0, Picture(raw.getvalue(), wrong))
            self.assertLess(abs(relay.desk.snapshot(0)["taken"]-time.monotonic()), 1)

    def test_a_capture_method_can_give_a_better_time(self):
        class Shot(tuple):
            taken = 5.
        s = Stream(0, "m", None, None)
        for shot, want in ((Shot((8, 8, bytes(256))), 5.), ((8, 8, bytes(256)), None)):
            now = time.monotonic()
            s.shots.put((now, shot, False, s._valid))
            s._halt.clear()
            s.box.put = lambda item: (setattr(self, "got", item), s._halt.set())[0] or False
            s._encode()
            self.assertEqual(self.got[1].taken, want or now)
