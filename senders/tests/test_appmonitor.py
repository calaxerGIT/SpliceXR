import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import phone
from server import Desk
from splicesend import appmonitor
from splicesend.appmonitor import AppMonitors, Journal, Screen, Seen, fit, recover, size_for
from splicesend.monitorgrab import MonitorGrab
from splicesend.monitors import CaptureError, Monitor
from splicesend.mouse import Mouse
from splicesend.popout import OneWindow, Popouts
from splicesend.vdisplay import Display, DisplayError, Displays
from test_popout import Desktop

ONE, TWO = "\\\\.\\DISPLAY1", "\\\\.\\DISPLAY2"
OLD = (100, 100, 1100, 700)


class FakeShell:
    """A small Windows. Windows are listed front to back."""

    def __init__(self):
        self.list = [Screen(ONE, (0, 0, 1920, 1080), (0, 0, 1920, 1040), True), Screen(TWO, (-1280, 0, 0, 1024), (-1280, 0, 0, 1024))]
        self.w, self.order = {}, []
        self.waiting = None      # a list while programs hang
        self.stuck, self.log, self.is_locked, self.is_aside, self.limit = set(), [], False, False, None
        self.add(1, 10, OLD)

    def add(self, hwnd, pid, rect, kind="Window", owner=None, front=True, **more):
        self.w[hwnd] = dict(dict(pid=pid, started=pid * 100, rect=tuple(rect), normal=tuple(rect), kind=kind, owner=owner or hwnd,
                                 full=False, min=False, hidden=False, top=False), **more)
        self.order.insert(0 if front else len(self.order), hwnd)

    def screens(self):
        return list(self.list)

    def identity(self, hwnd):
        w = self.w.get(hwnd)
        return w and (w["pid"], w["started"])

    def hung(self, hwnd):
        return False

    def hidden(self, hwnd):
        return self.w[hwnd]["hidden"]

    def minimized(self, hwnd):
        return self.w[hwnd]["min"]

    def full(self, hwnd):
        return self.w[hwnd]["full"]

    def frame(self, hwnd):
        return self.w[hwnd]["rect"] if hwnd in self.w else None

    def windows(self, inside, always=0):
        found = [(h, self.w[h]) for h in self.order if h in self.w]
        return [Seen(h, w["pid"], w["kind"], w["owner"], w["rect"]) for h, w in found
                if not w["hidden"] and not w["min"] and (h == always or appmonitor.meet(w["rect"], inside))]

    def under(self, x, y):
        return next((s for s in self.windows((x, y, x + 1, y + 1))), None)

    def lift(self, hwnd):
        self.order.remove(hwnd)
        self.order.insert(0, hwnd)

    def placement(self, hwnd):
        w = self.w.get(hwnd)
        if not w:
            return None
        middle = ((w["rect"][0] + w["rect"][2]) // 2, (w["rect"][1] + w["rect"][3]) // 2)
        home = next((s for s in self.list if s.rect[0] <= middle[0] < s.rect[2] and s.rect[1] <= middle[1] < s.rect[3]), self.list[0])
        return dict(rect=list(w["rect"]), normal=list(w["normal"]), full=w["full"], top=w["top"], home=home.device, at=list(home.rect[:2]))

    def wake(self):
        """A program that hung does everything that waited for it, in order."""
        waiting, self.waiting = self.waiting, None
        for work in waiting:
            work()

    def move(self, hwnd, rect, edge=False):
        self.log.append(("move", hwnd))
        if self.waiting is not None:
            self.waiting.append(lambda: self.move(hwnd, rect, edge))
            return True
        if hwnd in self.stuck:
            return False
        w = self.w[hwnd]
        if self.limit:
            rect = (rect[0], rect[1], rect[0] + min(self.limit, rect[2] - rect[0]), rect[3])
        w.update(rect=tuple(rect), normal=tuple(rect), full=False, min=False)
        return True

    def restore(self, hwnd, place, rect):
        self.log.append(("restore", hwnd))
        if self.waiting is not None:
            return self.waiting.append(lambda: self.restore(hwnd, place, rect))
        if hwnd in self.stuck:
            return
        w = self.w[hwnd]
        w.update(rect=tuple(rect), normal=tuple(place["normal"]), full=False, min=False, top=place["top"])
        if place["full"] and not w["hidden"]:
            on = max(self.list, key=lambda s: appmonitor.area(appmonitor.meet(rect, s.rect)))
            w.update(full=True, rect=on.work)

    def locked(self):
        return self.is_locked

    def aside(self):
        return self.is_aside


class FakeDisplays:
    def __init__(self, shell):
        self.shell, self.made, self.count, self.delay, self.fail, self.able, self.closed = shell, {}, 0, 0, None, True, 0

    def available(self):
        return self.able, "" if self.able else "none"

    def add(self, width, height, hz=60):
        time.sleep(self.delay)
        if self.fail:
            raise self.fail
        self.count += 1
        left = 1920 + 2000 * (self.count - 1)
        d = Display(self.count, f"\\\\.\\DISPLAY{4 + self.count}", left, 0, width, height, hz)
        self.made[d.key] = d
        rect = (left, 0, left + width, height)
        self.shell.list.append(Screen(d.device, rect, rect))
        return d

    def remove(self, key):
        d = self.made.pop(key, None)
        if not d:
            return
        self.shell.log.append(("remove", key))
        self.shell.list = [s for s in self.shell.list if s.device != d.device]
        for w in self.shell.w.values():     # Windows moves what is left to the primary monitor
            if d.left <= w["rect"][0] < d.left + d.width:
                n = w["rect"]
                w["rect"] = (n[0] - d.left, n[1], n[2] - d.left, n[3])

    def close(self):
        self.closed += 1
        for key in list(self.made):
            self.remove(key)


class Grab:
    """Pictures that say which monitor they came from."""
    broken, method, taken = False, "fake", None
    opened = []

    def __init__(self, device):
        self.device = device
        Grab.opened.append(device)

    def grab(self, size, part):
        if Grab.broken:
            raise CaptureError("simulated")
        return part[2], part[3], self.device.encode()

    def close(self):
        pass


class Window:
    """Stands in for OneWindow: today's way."""
    def __init__(self, key, label, slot, welcome=None):
        self.key, self.label, self.id, self.shell, self.thinned = key, label, f"window-{slot}", None, []

    def thin(self, on):
        self.thinned.append((on, self.shell.w[self.key[0]]["rect"]))

    def gone(self):
        return self.key[0] not in self.shell.w

    def monitor(self):
        l, t, r, b = self.shell.w[self.key[0]]["rect"]
        return Monitor(self.id, self.label, l, t, r - l, b - t, False, True)

    def grab(self):
        return 1, 1, b"window"

    def reach(self, x, y, front):
        return True


class Base(unittest.TestCase):
    def setUp(self):
        Grab.broken, Grab.opened = False, []
        for name, value in (("EVERY", 99), ("SETTLE", .05), ("PATIENCE", .6), ("BACK", .4)):   # the tests call tick() themselves
            p = patch.object(appmonitor, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.journal, self.choice = self.dir / "app-monitors.json", self.dir / "app-monitors.txt"
        self.shell = FakeShell()
        self.displays = FakeDisplays(self.shell)
        self.said = []
        self.m = self.new()
        self.m.on = True

    def new(self):
        m = AppMonitors(self.displays, self.journal, self.choice, self.shell, Grab, lambda k, t: self.said.append(t))
        self.addCleanup(m._stop.set)
        return m

    def out(self, hwnd=1, pid=10, near=0, expect=""):
        w = Window((hwnd, pid), "App", 5 + hwnd)
        w.shell = self.shell
        s = self.m.screen(w, near)
        self.assertEqual(self.m.pull(s), expect)
        return s

    def device(self, s):
        return s.display.device

    def home(self, s, rect=OLD, hwnd=1):
        """Back in its place, no monitor left, nothing in the file, and shown today's way."""
        self.assertEqual(self.shell.w[hwnd]["rect"], tuple(rect))
        self.assertEqual(self.displays.made, {})
        self.assertFalse(self.journal.exists())
        self.assertIn(s.state, ("window", "ended"))
        done = [e for e in self.shell.log if e in (("restore", hwnd), ("remove", 1))]
        if ("remove", 1) in done and ("restore", hwnd) in done:
            self.assertLess(done.index(("restore", hwnd)), done.index(("remove", 1)))


class Places(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(size_for((0, 0, 1000, 700)), (1280, 720))
        self.assertEqual(size_for((0, 0, 1400, 700)), (1600, 900))
        self.assertEqual(size_for((0, 0, 3000, 1900)), (1920, 1080))
        self.assertEqual(size_for((0, 0, 600, 1040)), (720, 1280))

    def test_clamped_to_a_real_monitor(self):
        screens = FakeShell().list
        self.assertEqual(fit(OLD, screens), OLD)
        across = (-300, 10, 700, 800)               # on two monitors, which is fine
        self.assertEqual(fit(across, screens), across)
        self.assertEqual(fit((5000, 100, 6000, 700), screens, TWO), (-1000, 100, 0, 700))
        self.assertEqual(fit((5000, 100, 9000, 9000), screens), (0, 0, 1920, 1040))


class NoDriver(unittest.TestCase):
    def test_the_real_interface_offers_nothing(self):
        d = Displays()
        self.assertFalse(d.available()[0])
        self.assertRaises(DisplayError, d.add, 1280, 720)
        d.remove(1), d.close()


class ThereAndBack(Base):
    def test_out_and_sent_back(self):
        self.shell.w[1]["top"] = True
        s = self.out()
        frame = self.shell.w[1]["rect"]
        self.assertEqual(frame, (1920, 0, 3200, 720))
        self.assertEqual(s.monitor(), Monitor("window-6", "App", 1920, 0, 1280, 720, False, True))
        self.assertEqual(s.grab(), (1280, 720, self.device(s).encode()))
        self.assertEqual(self.m.away(), {1: {(1920, 0, 1280, 720): 0}})
        kept = json.loads(self.journal.read_text())
        self.assertEqual(kept["windows"][0]["place"]["rect"], list(OLD))
        self.shell.w[1]["top"] = False
        s.end()
        self.home(s)
        self.assertTrue(self.shell.w[1]["top"])
        self.assertIsNone(s.monitor())

    def test_maximized_comes_back_maximized_on_its_own_monitor(self):
        self.shell.w[1].update(rect=(-1280, 0, 0, 1024), normal=(-1200, 50, -400, 600), full=True)
        s = self.out()
        s.end()
        self.home(s, (-1280, 0, 0, 1024))
        self.assertTrue(self.shell.w[1]["full"])
        self.assertEqual(self.shell.w[1]["normal"], (-1200, 50, -400, 600))

    def test_its_old_monitor_is_gone(self):
        self.shell.w[1].update(rect=(-1200, 50, -400, 600), normal=(-1200, 50, -400, 600))
        s = self.out()
        self.shell.list = [x for x in self.shell.list if x.device != TWO]
        s.end()
        self.assertEqual((self.shell.w[1]["rect"], self.displays.made), ((0, 50, 800, 600), {}))
        self.assertTrue(self.journal.exists())              # it may come back
        self.m.later[1] = 0, self.m.later[1][1]             # but not for ever
        self.shell.log.clear()
        self.m.tick()
        self.home(s, (0, 50, 800, 600))

    def test_its_old_monitor_has_another_place_now(self):
        self.shell.w[1].update(rect=(-1200, 50, -400, 600), normal=(-1200, 50, -400, 600))
        s = self.out()
        self.shell.list[1] = Screen(TWO, (0, 1080, 1280, 2104), (0, 1080, 1280, 2104))     # now below the first
        s.end()
        self.home(s, (80, 1130, 880, 1680))

    def test_its_old_monitor_wakes_up_later(self):
        there = (-1200, 50, -400, 600)
        for moved, now in (False, time.time()), (True, time.time() + 9999):
            self.shell.w[1].update(rect=there, normal=there)
            s = self.out()
            two = self.shell.list.pop(1)
            self.m.tick(now + 3600)                         # slept, and that monitor is slower than the PC
            self.assertEqual((s.state, self.shell.w[1]["rect"]), ("window", (0, 50, 800, 600)))
            self.assertTrue(self.journal.exists())
            if moved:                                       # by somebody at the PC, who is right
                self.shell.w[1]["rect"] = (400, 400, 1200, 950)
            self.m.tick(now + 3603)
            self.shell.list.insert(1, two)
            self.m.tick(now + 3606)
            self.assertEqual(self.shell.w[1]["rect"], (400, 400, 1200, 950) if moved else there)
            self.assertFalse(self.journal.exists())

    def test_ours_is_the_only_monitor_left(self):
        s = self.out()
        real, self.shell.list = self.shell.list[:2], [Screen(s.display.device, s._screen.rect, s._screen.rect, True)]
        s.fall_back("test")
        self.assertTrue(self.journal.exists())              # the primary one, but nobody can see it
        self.shell.list = real
        self.shell.log.clear()
        self.m.tick()
        self.home(s)

    def test_a_program_that_hangs(self):
        self.shell.waiting = []
        s = self.out(expect="This app does not fit a monitor of its own, so it is shown the usual way.")
        self.assertEqual(self.shell.w[1]["rect"], OLD)
        self.shell.wake()                                   # our move was still waiting, and then the way back
        self.home(s)

    def test_off_or_no_driver_changes_nothing(self):
        self.m.on = False
        self.assertIsInstance(self.out(), Window)            # not even wrapped
        self.m.on, self.displays.able = True, False
        with patch.object(appmonitor, "on_close") as told:
            self.assertIsInstance(self.out(expect="App monitors are not available on the PC, so this app is shown the usual way."), Window)
            self.m.start()
        told.assert_not_called()
        self.assertEqual((self.displays.count, self.shell.log, self.m._thread, self.m.away()), (0, [], None, {}))
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_three_at_most(self):
        for h in (2, 3, 4):
            self.shell.add(h, h * 10, OLD)
        for h in (1, 2, 3):
            self.out(h, h * 10)
        self.out(4, 40, expect="Three apps already have a monitor, so this one is shown the usual way.")
        self.m.close()
        self.assertEqual([self.shell.w[h]["rect"] for h in (1, 2, 3)], [OLD] * 3)
        self.assertEqual(self.displays.made, {})
        self.assertEqual(self.displays.closed, 1)
        self.assertFalse(self.journal.exists())


class GoesWrong(Base):
    USUAL = "The app monitor did not work, so this app is shown the usual way."

    def usual(self, s):
        self.home(s)
        self.assertEqual(s.grab(), (1, 1, b"window"))
        self.assertIsNotNone(s.monitor())

    def test_no_monitor_could_be_made(self):
        self.displays.fail = DisplayError("no")
        self.usual(self.out(expect=self.USUAL))
        self.displays.fail = RuntimeError("driver")
        self.usual(self.out(expect=self.USUAL))

    def test_a_monitor_that_comes_too_late_is_removed(self):
        self.displays.delay = 1
        began = time.monotonic()
        s = self.out(expect=self.USUAL)
        self.assertLess(time.monotonic() - began, .9)
        time.sleep(.6)
        self.assertEqual(self.displays.count, 1)
        self.usual(s)

    def test_a_window_that_will_not_fill_it(self):
        self.shell.limit = 500
        self.usual(self.out(expect="This app does not fit a monitor of its own, so it is shown the usual way."))

    def test_the_file_cannot_be_written(self):
        with patch.object(Journal, "_save", side_effect=OSError("disk full")):
            s = self.out(expect=self.USUAL)
        self.assertEqual(self.shell.w[1]["rect"], OLD)
        self.assertEqual((s.state, self.displays.made), ("window", {}))
        self.assertNotIn(("move", 1), self.shell.log)

    def test_locked(self):
        self.shell.is_locked = True
        self.usual(self.out(expect="The PC is locked, so this app is shown the usual way."))

    def test_switched_off_while_on_its_way(self):
        self.displays.delay = .3
        w = Window((1, 10), "App", 6)
        w.shell = self.shell
        s = self.m.screen(w, 0)
        t = threading.Thread(target=self.m.pull, args=(s,))
        t.start()
        time.sleep(.1)
        self.m.turn(False)
        t.join(3)
        time.sleep(.3)
        self.usual(s)

    def test_closed_while_on_its_way(self):
        self.displays.delay = .3
        w = Window((1, 10), "App", 6)
        w.shell = self.shell
        s = self.m.screen(w, 0)
        t = threading.Thread(target=self.m.pull, args=(s,))
        t.start()
        time.sleep(.1)
        s.end()
        t.join(3)
        time.sleep(.3)
        self.home(s)

    def test_pictures_fail(self):
        s = self.out()
        with patch.object(appmonitor, "OVERSTAY", .2):
            Grab.broken = True
            end = time.monotonic() + 3
            while s.state == "monitor" and time.monotonic() < end:
                self.assertIsNotNone(s.monitor())
                self.assertRaises(CaptureError, s.grab)
                time.sleep(.05)
                self.m.tick()
        self.usual(s)

    def test_locked_later_and_sleep(self):
        s = self.out()
        self.shell.is_locked = True
        self.m.tick(time.time() + 2)
        self.usual(s)
        self.shell.is_locked = False
        self.shell.log.clear()
        s = self.out()
        self.m.tick(time.time() + 3600)
        self.assertEqual((s.state, self.shell.w[1]["rect"]), ("window", OLD))
        self.assertIn("the PC was asleep", self.said)

    def test_the_monitor_disappears(self):
        s = self.out()
        self.displays.remove(1)
        self.shell.log.clear()
        self.assertIsNone(s.monitor())
        self.m.tick()
        self.usual(s)

    def test_the_app_ends(self):
        s = self.out()
        self.shell.add(2, 10, (2000, 50, 2500, 400))      # something of it stays behind
        del self.shell.w[1]
        self.assertIsNone(s.monitor())
        self.m.tick()
        self.assertEqual((s.state, self.displays.made, self.journal.exists()), ("window", {}, False))
        self.assertLess(self.shell.w[2]["rect"][2], 1921)

    def test_its_number_belongs_to_another_window_now(self):
        s = self.out()
        self.shell.w[1].update(started=5)
        at = self.shell.w[1]["rect"]
        self.shell.log.clear()
        self.m.tick()
        self.assertNotIn(("restore", 1), self.shell.log)
        self.assertEqual(self.displays.made, {})
        self.assertNotEqual(self.shell.w[1]["rect"], at)    # still moved to where it can be seen
        self.assertEqual(s.state, "window")

    def test_closed_to_the_notification_area_stays_hidden(self):
        s = self.out()
        self.shell.w[1]["hidden"] = True
        self.m.tick()
        self.home(s)
        self.assertTrue(self.shell.w[1]["hidden"])

    def test_minimized_keeps_its_monitor(self):
        s = self.out()
        self.shell.w[1]["min"] = True
        self.assertIsNone(s.monitor())
        with patch.object(appmonitor, "OVERSTAY", 0):
            self.m.tick()
        self.assertEqual(s.state, "monitor")
        s.end()
        self.home(s)

    def test_the_owner_drags_it_away(self):
        s = self.out()
        self.shell.w[1]["rect"] = there = (300, 300, 900, 800)
        self.assertIsNone(s.monitor())
        self.m.tick()
        self.assertEqual(s.state, "monitor")                # perhaps on its way back
        s._good -= 2
        self.m.tick()
        self.assertEqual((s.state, self.shell.w[1]["rect"], self.displays.made), ("window", there, {}))
        self.assertFalse(self.journal.exists())

    def test_moved_a_little_is_filled_again(self):
        s = self.out()
        self.shell.w[1]["rect"] = (2000, 100, 2700, 600)
        self.assertIsNone(s.monitor())                      # the wallpaper is not for the phone
        self.m.tick()
        self.assertEqual(self.shell.w[1]["rect"], (1920, 0, 3200, 720))
        time.sleep(.06)
        self.assertIsNotNone(s.monitor())

    def test_a_window_that_will_not_go_back_is_tried_again(self):
        s = self.out()
        self.shell.stuck.add(1)
        with patch.object(FakeShell, "screens", lambda shell: [x for x in shell.list if not x.primary and x.device != TWO]):
            s.end()                                         # and no real monitor is on
        self.assertEqual(self.displays.made, {})
        self.assertTrue(self.journal.exists())
        self.shell.stuck.clear()
        self.shell.log.clear()
        self.m.tick()
        self.home(s)

    def test_switched_off(self):
        s = self.out()
        self.assertFalse(self.m.turn(False))
        self.usual(s)
        self.assertFalse(self.new().on)
        self.m.turn(True)
        self.assertTrue(self.new().on)
        self.displays.able, self.m._able = False, (-1e9, False)
        self.assertRaises(CaptureError, self.m.turn, True)


class Crash(Base):
    def test_next_start_puts_it_back(self):
        self.out()
        self.displays.remove(1)                             # the program is gone, and its monitor with it
        self.assertNotEqual(self.shell.w[1]["rect"], OLD)
        self.assertEqual(recover(self.journal, self.shell), [])
        self.assertEqual(self.shell.w[1]["rect"], OLD)
        self.assertFalse(self.journal.exists())

    def test_what_recover_could_not_do_is_done_later(self):
        self.out()
        self.displays.remove(1)
        m = self.new()
        self.assertIsNone(m._thread)                        # another copy may still be running
        m.start()
        self.assertIsNotNone(m._thread)
        m.tick()
        self.assertEqual(self.shell.w[1]["rect"], OLD)
        self.assertFalse(self.journal.exists())

    def test_no_titles_in_the_file(self):
        self.out()
        kept = json.loads(self.journal.read_text())
        self.assertEqual(set(kept["windows"][0]), {"hwnd", "pid", "started", "place"})
        self.assertEqual(set(kept["windows"][0]["place"]), {"rect", "normal", "full", "top", "home", "at"})
        self.assertNotIn("App", self.journal.read_text())

    def test_its_monitor_is_still_there_and_is_not_shared(self):
        self.out()
        self.assertEqual(recover(self.journal, self.shell, sleep=lambda s: None), [(1920, 0, 1280, 720)])
        self.assertEqual(self.shell.w[1]["rect"], OLD)
        self.displays.remove(1)
        self.assertEqual(recover(self.journal, self.shell), [])
        self.assertFalse(self.journal.exists())

    def test_another_window_with_the_same_number_is_left_alone(self):
        self.out()
        self.displays.remove(1)
        self.shell.w[1].update(started=5, rect=(7, 7, 500, 500))
        recover(self.journal, self.shell)
        self.assertEqual(self.shell.w[1]["rect"], (7, 7, 500, 500))
        self.assertFalse(self.journal.exists())

    def test_the_primary_monitor_always_counts_as_real(self):
        Journal(self.journal).made(ONE, (0, 0, 1920, 1080))
        self.assertEqual(recover(self.journal, self.shell, sleep=lambda s: None), [])

    def test_a_broken_file(self):
        for text in ("", "{", "[]", '{"windows": [{}], "monitors": {}}', '{"windows": 5}',
                     '{"windows": [{"hwnd": 1, "pid": 10, "started": 1000, "place": {"rect": ["a"], "normal": []}}], "monitors": {}}'):
            self.journal.write_text(text)
            self.assertEqual(recover(self.journal, self.shell), [])
            self.assertEqual(self.shell.w[1]["rect"], OLD)

    def test_not_while_another_copy_runs(self):
        self.journal.write_text("{}")
        with patch.object(phone, "MOVED", self.journal), patch.object(phone, "recover", return_value=["x"]) as r:
            with patch("phone.socket.create_connection"):
                self.assertEqual(phone.windows_home(), [])
            r.assert_not_called()
            with patch("phone.socket.create_connection", side_effect=OSError):
                self.assertEqual(phone.windows_home(), ["x"])
                r.side_effect = RuntimeError("x")
                self.assertEqual(phone.windows_home(), [])


class Privacy(Base):
    def test_another_program_pauses_the_picture_and_is_moved(self):
        s = self.out()
        s.monitor(), s.grab()
        self.shell.add(5, 50, (2000, 100, 2600, 500))
        self.assertIsNone(s.monitor())
        self.m.tick()
        self.assertTrue(fit(self.shell.w[5]["rect"], [self.shell.list[0]]) == self.shell.w[5]["rect"])
        self.assertIsNone(s.monitor())                      # not at once: its last picture may still be there
        time.sleep(.06)
        self.assertIsNotNone(s.monitor())
        Grab.opened.clear()
        s.grab()
        self.assertEqual(Grab.opened, [self.device(s)])     # started over, so nothing old is sent

    def test_half_on_the_monitor_is_moved_too(self):
        s = self.out()
        self.shell.add(5, 50, (1500, 100, 2000, 500))
        self.assertIsNone(s.monitor())
        self.m.tick()
        self.assertEqual(self.shell.w[5]["rect"], (1420, 100, 1920, 500))

    def test_one_that_will_not_move_ends_the_monitor(self):
        s = self.out()
        self.shell.add(5, 50, (2900, 600, 3190, 710), kind="Windows.UI.Core.CoreWindow")   # a notification
        self.shell.stuck.add(5)
        self.assertIsNone(s.monitor())
        self.m.tick()
        self.assertEqual(s.state, "monitor")
        s._good -= appmonitor.OVERSTAY
        self.m.tick()
        self.home(s)

    def test_dialogs_of_the_same_app_are_shown(self):
        s = self.out()
        self.shell.add(5, 10, (2100, 100, 2600, 500), owner=1)
        self.assertIsNotNone(s.monitor())
        self.assertTrue(s.reach(2200, 200, True))
        self.assertEqual(self.shell.order[0], 5)            # and not covered again by the click
        s.end()
        self.assertLessEqual(self.shell.w[5]["rect"][2], 1920)

    def test_store_apps_share_a_process(self):
        self.shell.w[1]["kind"] = "ApplicationFrameWindow"
        s = self.out()
        self.shell.add(5, 10, (2100, 100, 2600, 500), kind="ApplicationFrameWindow")
        self.assertIsNone(s.monitor())
        self.shell.w[5]["owner"] = 1
        time.sleep(.06)
        self.assertIsNotNone(s.monitor())

    def test_behind_the_app(self):
        s = self.out()
        self.shell.add(5, 50, (2100, 100, 2600, 500), front=False)
        self.shell.add(6, 4, (1920, 0, 3200, 720), kind="Progman", front=False)
        self.assertIsNotNone(s.monitor())                   # fully covered
        self.m.tick()
        self.assertLessEqual(self.shell.w[5]["rect"][2], 1920)

    def test_taskbar(self):
        s = self.out()
        d = self.shell.list[-1]
        self.shell.list[-1] = Screen(d.device, d.rect, (1920, 0, 3200, 680))
        self.shell.add(6, 4, (1920, 680, 3200, 720), kind="Shell_SecondaryTrayWnd")
        self.shell.w[1]["rect"] = (1920, 0, 3200, 680)
        self.assertEqual(s.monitor().rect, (1920, 0, 1280, 680))
        self.assertEqual(s.grab()[:2], (1280, 680))
        self.shell.w[6]["rect"] = (1920, 600, 3200, 720)
        self.assertIsNone(s.monitor())

    def test_nothing_while_windows_asks_for_permission(self):
        s = self.out()
        self.shell.is_aside = True
        self.m.tick()
        self.assertIsNone(s.monitor())
        self.assertEqual(s.state, "monitor")

    def test_nobody_knows_what_is_on_it(self):
        s = self.out()
        with patch.object(FakeShell, "windows", side_effect=CaptureError("changing")):
            self.assertIsNone(s.monitor())

    def test_only_the_named_monitor_is_ever_opened(self):
        s = self.out()
        s.monitor(), s.grab()
        self.assertEqual(Grab.opened, ["\\\\.\\DISPLAY5"])


class Pointer:
    def __init__(self):
        self.at, self.log = (500, 500), []

    def where(self):
        return self.at

    def refused(self, x, y):
        return False

    def move(self, x, y):
        self.at = x, y
        return True

    def button(self, down, right=False):
        self.log.append((down, right, self.at))
        return True

    def wheel(self, dx, dy):
        self.log.append((dx, dy, self.at))
        return True

    def keys(self, *presses):
        return True


class Fingers(Base):
    def setUp(self):
        super().setUp()
        self.p = Pointer()
        self.mouse = Mouse({}, lambda: [], self.p)
        self.s = self.out()
        self.mouse.attach(6, self.s)

    def test_click_and_return(self):
        self.assertTrue(self.mouse.act(6, "click", .5, .5))
        self.assertEqual(self.p.log, [(True, False, (2560, 360)), (False, False, (2560, 360))])
        self.assertEqual(self.p.at, (2560, 360))            # a menu may still ask where it is
        time.sleep(1.1)
        self.assertEqual(self.p.at, (500, 500))

    def test_drag_and_scroll(self):
        self.mouse.act(6, "down", 0, 0)
        time.sleep(1)
        self.assertTrue(self.mouse.act(6, "move", 1, 1))
        self.assertEqual(self.p.at, (3199, 719))            # held, so it stays, and never leaves the monitor
        self.mouse.act(6, "up", 1, 1)
        self.mouse.act(6, "scroll", .5, .5, 0, 120)
        self.assertEqual(self.p.log[-1], (0, 120, (2560, 360)))
        time.sleep(1.1)
        self.assertEqual(self.p.at, (500, 500))

    def test_wanders_in_by_itself(self):
        time.sleep(.9)
        self.p.at = (700, 40)
        time.sleep(.3)
        self.p.at = (2000, 40)
        time.sleep(.5)
        self.assertEqual(self.p.at, (700, 40))

    def test_nowhere_to_go_back_to(self):
        self.p.at = (2000, 40)
        self.mouse._home = None
        time.sleep(1)
        self.assertEqual(self.p.at, (960, 540))

    def test_no_click_while_paused(self):
        self.shell.add(5, 50, (2000, 100, 2600, 500))
        self.assertFalse(self.mouse.act(6, "click", .1, .2))
        self.assertEqual((self.p.log, self.p.at), ([], (500, 500)))

    def test_sent_back_while_the_pointer_is_there(self):
        self.mouse.act(6, "move", .5, .5)
        self.mouse.detach(6)
        self.assertEqual(self.p.at, (500, 500))


class Together(Base):
    """With the real Popouts, streams and routes."""

    def setUp(self):
        super().setUp()
        self.apps, self.mouse = Mock(), Mock(admin=False)
        self.apps.key.side_effect = lambda t: (int(t), int(t) * 10)
        self.apps.resolve.side_effect = lambda t: (int(t), dict(title="App", minimized=False, group=None, slot=1))

        def window(key, label, slot, welcome):
            w = Window(key, label, slot)
            w.shell = self.shell
            w.grab = lambda: (64, 48, bytes([90, 120, 30, 0]) * (64 * 48))
            return w
        p = patch.object(Grab, "grab", lambda g, size, part: (part[2], part[3], bytes([9, 9, 200, 0]) * (part[2] * part[3])))
        p.start()
        self.addCleanup(p.stop)
        self.pops = Popouts(self.apps, self.mouse, window=window, monitors=self.m)
        self.addCleanup(self.pops.stop)

    def test_streams_the_monitor_and_then_the_window(self):
        self.assertEqual(self.pops.open("1"), dict(slot=6, label="App", near=1))
        self.assertEqual(self.apps.away(), {1: {(1920, 0, 1280, 720): 1}})
        import io
        from PIL import Image

        def size():
            now = self.pops.feed(6).latest()
            return now and Image.open(io.BytesIO(now[1])).size

        def wait(what):
            end = time.monotonic() + 4
            while size() != what and time.monotonic() < end:
                time.sleep(.03)
            self.assertEqual(size(), what)
        wait((1280, 720))
        self.pops._out[6]["window"].fall_back("test")
        wait((64, 48))
        self.pops.close(6)
        self.assertEqual(self.shell.w[1]["rect"], OLD)

    def test_failure_is_told_and_the_window_is_out_anyway(self):
        self.displays.fail = DisplayError("no")
        got = self.pops.open("1")
        self.assertEqual((got["slot"], got["why"]), (6, GoesWrong.USUAL))
        self.assertIsNotNone(self.pops.feed(6))

    def test_others_go_on_while_one_is_on_its_way(self):
        self.shell.add(2, 20, OLD)
        self.pops.open("2")
        self.displays.delay = .5
        t = threading.Thread(target=self.pops.open, args=("1",))
        t.start()
        time.sleep(.1)
        began = time.monotonic()
        self.assertIsNotNone(self.pops.feed(6))
        self.assertLess(time.monotonic() - began, .2)
        t.join(3)

    def test_thin_before_it_goes_and_undone_when_it_is_back(self):
        self.pops.open("1")
        window = self.pops._out[6]["window"]
        self.assertIsInstance(window, appmonitor.AppScreen)
        self.pops.close(6)
        self.assertEqual([on for on, _ in window._window.thinned], [True, False])
        self.assertEqual(window._window.thinned[0][1], OLD)
        self.assertEqual(self.shell.w[1]["rect"], OLD)
        self.pops.open("1")
        window = self.pops._out[6]["window"]
        self.m.leave()                                      # our console window was closed
        self.assertEqual([on for on, _ in window._window.thinned], [True, False])
        self.assertEqual((self.shell.w[1]["rect"], self.displays.made), (OLD, {}))

    def test_thin_with_the_real_window(self):
        shell = self.shell

        class User(Desktop):                                # what thin() asks of Windows, about the same window
            def GetWindowThreadProcessId(self, hwnd, pid):
                pid._obj.value = shell.w[hwnd]["pid"]
                return 1

            def GetWindowRect(self, hwnd, rect):
                rect._obj.left, rect._obj.top, rect._obj.right, rect._obj.bottom = shell.w[hwnd]["rect"]
                return True

            def SetWindowPos(self, hwnd, after, x, y, w, h, flags):
                l, t, r, b = shell.w[hwnd]["rect"]
                shell.w[hwnd]["rect"] = x, y, x + r - l, y + b - t
        user = User()

        class Real(OneWindow):
            def __init__(self, key, label, slot, welcome):
                self.key, self.label, self.id, self._u = key, label, f"window-{slot}", user

            def monitor(self):
                return None
        pops = Popouts(self.apps, self.mouse, window=Real, monitors=self.m)
        self.addCleanup(pops.stop)
        pops.open("1")
        s = pops._out[6]["window"]
        self.assertEqual((s.state, user.style, user.attributes), ("monitor", 0x80100, (254, 2)))
        self.assertIsNotNone(s.monitor())
        s.fall_back("test")                                 # shown the usual way, and still over other windows
        self.assertEqual((user.style, shell.w[1]["rect"]), (0x80100, OLD))
        pops.close(6)
        self.assertEqual((user.style, shell.w[1]["rect"]), (0x100, OLD))

    def test_without_a_driver_everything_is_as_it_was(self):
        self.displays.able, self.m.on = False, False
        self.assertEqual(self.pops.open("1"), dict(slot=6, label="App", near=1))
        window = self.pops._out[6]["window"]
        self.assertIsInstance(window, Window)
        self.mouse.attach.assert_called_with(6, window)
        self.pops.close(6)
        self.pops.stop()
        self.assertEqual([on for on, _ in window.thinned], [True, False])
        self.assertEqual((self.shell.log, self.displays.count, self.m._thread), ([], 0, None))
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_stop_puts_everything_back(self):
        self.shell.add(2, 20, OLD)
        self.pops.open("1"), self.pops.open("2")
        self.pops.stop()
        self.assertEqual([self.shell.w[h]["rect"] for h in (1, 2)], [OLD, OLD])
        self.assertEqual((self.displays.made, self.displays.closed), ({}, 1))
        self.assertFalse(self.journal.exists())

    def test_route(self):
        import http.client
        srv = phone.phone_server(Desk(), "me@example.com", 0, self.mouse, "https://my.pc")
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        good = {"Tailscale-User-Login": "me@example.com", "Origin": "https://my.pc", "X-Splice-Control": srv.token}

        def ask(body, method="POST", path="/appmonitors", **extra):
            c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
            c.request(method, path, body and json.dumps(body), {**good, **extra})
            r = c.getresponse()
            data = r.read()
            c.close()
            return r.status, data
        on = dict(id=True)
        self.assertEqual(ask(on)[0], 403)                    # off unless control was chosen
        self.assertIn(b"window.spliceMonitors=null", ask(None, "GET", "/")[1])
        srv.popouts = self.pops
        self.m.on = False
        self.assertIn(b"window.spliceMonitors=false", ask(None, "GET", "/")[1])
        for key in good:
            self.assertEqual(ask(on, **{key: "wrong"})[0], 403)
        self.assertEqual(ask(on, **{"Tailscale-Funnel-Request": "?1"})[0], 403)
        for bad in (dict(id="on"), dict(id=1), dict(x=1)):
            self.assertEqual(ask(bad)[0], 400)
        self.assertFalse(self.m.on)
        self.assertEqual(ask(on), (200, b'{"on": true}'))
        self.assertTrue(self.m.on)
        self.displays.able, self.m._able = False, (-1e9, False)
        self.assertEqual(ask(on)[0], 409)
        self.assertIn(b"window.spliceMonitors=null", ask(None, "GET", "/")[1])
        self.pops.monitors = None
        self.assertEqual(ask(on)[0], 403)


class Ways(unittest.TestCase):
    def test_next_way_after_three_failures(self):
        made = []

        class First:
            name, taken = "first", None

            def __init__(self, device):
                made.append(device)
                raise CaptureError("refused")

        class Second(Grab):
            name = "second"
        g = MonitorGrab("X", (First, Second))
        for _ in range(3):
            self.assertRaises(CaptureError, g.grab, (9, 9), (0, 0, 9, 9))
        self.assertEqual(g.grab((9, 9), (0, 0, 9, 9)), (9, 9, b"X"))
        self.assertEqual((made, g.method), (["X"] * 3, "second"))
        g.close()
        self.assertIsNone(g.method)

    def test_rows(self):
        import ctypes
        from splicesend.monitorgrab import _rows
        data = bytes(range(240))                            # 4 rows of 12 pixels, 48 bytes, and padding
        buf = ctypes.create_string_buffer(data)
        self.assertEqual(_rows(ctypes.addressof(buf), 60, 2, 1, 3, 2), data[68:80] + data[128:140])
        self.assertEqual(_rows(ctypes.addressof(buf), 60, 0, 0, 15, 4), data)


if __name__ == "__main__":
    unittest.main()
