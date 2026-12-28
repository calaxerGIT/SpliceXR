import time
import unittest

from splicesend.monitors import Monitor
from splicesend.mouse import Mouse

LEFT = Monitor("mon-left", "L", -1280, 100, 1280, 720)
MAIN = Monitor("mon-main", "M", 0, 0, 1920, 1080)


class Pointer:
    def __init__(self):
        self.log, self.accept, self.above = [], True, False

    def refused(self, x, y):
        return self.above

    def move(self, x, y):
        self.log.append(("move", x, y))
        return self.accept

    def button(self, down, right=False):
        self.log.append((("right" if right else "left"), down))
        return self.accept

    def wheel(self, dx, dy):
        self.log.append(("wheel", dx, dy))
        return self.accept


class MouseTest(unittest.TestCase):
    def setUp(self):
        self.p, self.found = Pointer(), [LEFT, MAIN]
        self.m = Mouse({0: "mon-left", 1: "mon-main"}, lambda: self.found, self.p)

    def test_stays_on_the_shared_monitor(self):
        for slot, x, y, want in ((0, 0, 0, (-1280, 100)), (0, 1, 1, (-1, 819)), (1, 1, 1, (1919, 1079)), (1, .5, .5, (960, 540))):
            self.m.act(slot, "move", x, y)
            self.assertEqual(self.p.log[-1], ("move", *want))

    def test_click_and_right_click(self):
        self.m.act(1, "click", 0, 0)
        self.m.act(1, "right", 0, 0)
        self.assertEqual(self.p.log, [("move", 0, 0), ("left", True), ("left", False),
                                      ("move", 0, 0), ("right", True), ("right", False)])

    def test_drag_lets_go_when_the_phone_disappears(self):
        self.m.act(1, "down", 0, 0)
        time.sleep(1)
        self.m.act(1, "move", .1, .1)
        time.sleep(1)
        self.assertNotIn(("left", False), self.p.log)
        time.sleep(1.2)
        self.assertEqual(self.p.log[-1], ("left", False))

    def test_unshared_or_unplugged_screen(self):
        self.assertFalse(self.m.act(2, "click", 0, 0))
        self.assertEqual(self.p.log, [])
        self.m.act(1, "down", 0, 0)
        self.found = [LEFT]
        self.m._at = -1e9
        self.assertFalse(self.m.act(1, "move", 0, 0))
        self.assertEqual(self.p.log[-1], ("left", False))

    def test_bad_input(self):
        for kind, x, y, dx in (("type", 0, 0, 0), ("move", 1.01, 0, 0), ("move", float("nan"), 0, 0), ("move", True, 0, 0),
                               ("scroll", 0, 0, 99999), ("scroll", 0, 0, 1.5)):
            with self.assertRaises(ValueError):
                self.m.act(1, kind, x, y, dx)
        self.assertEqual(self.p.log, [])

    def test_administrator_window(self):
        self.p.above = True
        self.assertEqual(self.m.act(1, "click", 0, 0), "admin")
        self.assertEqual(self.p.log, [])
        self.p.above = False
        self.m.act(1, "down", 0, 0)
        self.p.above = True   # a drag that crosses one must still be let go
        self.assertIs(self.m.act(1, "up", 0, 0), True)
        self.assertEqual(self.p.log[-1], ("left", False))

    def test_windows_refusing(self):
        self.p.accept = False
        self.assertFalse(self.m.act(1, "click", 0, 0))


if __name__ == "__main__":
    unittest.main()
