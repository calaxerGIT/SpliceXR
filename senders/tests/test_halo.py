"""The Halo routes over HTTP, with stand-ins for everything that needs Windows."""
import http.client
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import phone
from server import Desk
from splicesend.assist import Assist, Refused
from splicesend.catalog import Catalog, useful
from splicesend.consent import Consent
from splicesend.events import Busy, Hub
from splicesend.halo import Halo
from splicesend.health import LEVELS, Adapt, Health
from splicesend.icons import code
from splicesend.media import Media, MediaError, friendly
from splicesend.monitors import CaptureError
from splicesend.store import Conflict, Store

INSTALLED = [("Spotify", "SpotifyAB.SpotifyMusic_x!Spotify", None), ("Editor", r"{GUID}\Editor\editor.exe", r"C:\Editor\editor.exe"),
             ("Editor manual", r"{GUID}\Editor\manual.pdf", None), ("Uninstall Editor", r"{GUID}\Editor\un.exe", None)]


class FakeApps:
    def __init__(self):
        self.gone = set()
        self.desktop = Mock()
        self.desktop.aumid.side_effect = lambda hwnd, pid: "SpotifyAB.SpotifyMusic_x!Spotify" if hwnd == 1 else None
        self.cards = [dict(id="w1", title="Song", icon="0", slot=0, minimized=False),
                      dict(id="w2", title="notes", icon=code(r"C:\Editor\editor.exe"), slot=1, minimized=True),
                      dict(id="w3", title="Other", icon="f", slot=1, minimized=False)]
        self.focus = Mock(return_value=1)
        self.preview = Mock(return_value=b"jpeg")

    def listing(self):
        return [c for c in self.cards if c["id"] not in self.gone]

    def everything(self):
        return []

    def key(self, token):
        return next(((i + 1, 100 + i) for i, c in enumerate(self.cards) if c["id"] == token), None)

    def resolve(self, token):
        card = next((c for c in self.listing() if c["id"] == token), None)
        if card is None:
            raise CaptureError("Window changed")
        return self.key(token)[0], card


class Popouts:
    def __init__(self):
        self.at = {}

    def mark(self, cards):
        return [dict(c, out=self.at.get(c["id"])) for c in cards]

    def listing(self):
        return [dict(slot=s, label="x", near=0) for s in self.at.values()]

    def feed(self, slot):
        return None

    def open(self, token):
        if len(self.at) >= 1 and token not in self.at:
            raise CaptureError("full")
        self.at[token] = 6
        return dict(slot=6, label="x", near=0)


def session(**more):
    return {**dict(id="s1", source="Spotify.exe", current=True, track="t1", title="A", artist="B", album="C", state="playing", position=10.0,
                   duration=100.0, rate=1.0, art="data:image/png;base64,AA==", can=dict(play=True)), **more}


def until(check, seconds=3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(.01)
    return False


class Base(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.path = Path(home.name) / "halo.json"
        self.store = Store(self.path)


class Routes(Base):
    def setUp(self):
        super().setUp()
        self.srv = srv = phone.phone_server(Desk(), "me@example.com", 0, mouse=Mock(admin=False), origin="https://my.pc")
        srv.mouse.act.return_value = True
        srv.mouse.where.return_value = ""
        srv.apps, srv.popouts = FakeApps(), Popouts()
        self.answers, self.run = [], Mock()
        self.asked = Mock(side_effect=lambda title, text: self.answers.pop(0) if self.answers else False)
        self.players = Mock()
        self.players.read.return_value = [session()]
        self.players.command.return_value = True
        self.mixer = Mock()
        self.mixer.listing.return_value = dict(apps=[dict(id="m1", name="Spotify", volume=.5, muted=False)])
        self.mixer.change.return_value = True
        srv.halo = Halo(srv, self.store, Catalog(self.store, lambda: INSTALLED, lambda i: b"png", self.run),
                        Media(self.players, self.mixer), Consent(self.asked, freeze=srv.mouse.freeze))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.auth = {"Tailscale-User-Login": "me@example.com", "Origin": srv.origin, "X-Splice-Control": srv.token}

    def raw(self, path, body, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=5)
        self.addCleanup(c.close)
        c.request("POST", path, body if type(body) in (str, bytes) else json.dumps(body), headers or self.auth)
        return c.getresponse()

    def ask(self, route, headers=None, /, **body):
        r = self.raw("/halo/v1/" + route, body, headers)
        return r.status, json.loads(r.read())

    def ok(self, route, **body):
        status, answer = self.ask(route, **body)
        self.assertEqual((status, answer["ok"]), (200, True), answer)
        return answer["data"]

    def fails(self, expected, route, /, **body):
        status, answer = self.ask(route, **body)
        self.assertEqual((answer["ok"], answer.get("error", {}).get("code")), (False, expected), answer)
        self.assertGreaterEqual(status, 400)
        return answer["error"]

    def settled(self, what):
        self.assertTrue(until(lambda: self.srv.halo.consent.state["state"] not in ("waiting", "none")))
        self.assertEqual(self.srv.halo.consent.state["what"], what)
        return self.srv.halo.consent.state["state"]

    def test_every_route_needs_the_owner_the_origin_and_the_token(self):
        for route in [*self.srv.halo.routes, "events"]:
            for key in self.auth:
                status, answer = self.ask(route, {**self.auth, key: "wrong"})
                self.assertEqual((status, answer["error"]["code"]), (403, "forbidden"), route)
            self.assertEqual(self.ask(route, {**self.auth, "Tailscale-Funnel-Request": "1"})[0], 403)
        self.srv.mouse.act.assert_not_called()
        self.srv.halo = None
        self.assertEqual(self.raw("/halo/v1/hello", {}).status, 403)

    def test_bad_requests(self):
        for body in ("", "[", "[]", "3", '{"a":NaN}', '{"x":1}', "[" * 50000):
            r = self.raw("/halo/v1/hello", body)
            self.assertEqual((r.status, json.loads(r.read())["error"]["code"]), (400, "bad_request"), body[:20])
        self.fails("not_found", "nothing")
        self.fails("not_found", "__init__")
        for route in ("apps/launch", "media/command", "input/select", "ai/act", "streams/report", "workspaces/save"):
            self.fails("bad_request", route, wrong=1)
        for bad in ([], {}, 5, None):
            for route in ("apps/icon", "apps/launch", "windows/focus", "windows/stream", "media/art", "workspaces/get"):
                self.assertIn(self.ask(route, id=bad)[0], (400, 404), (route, bad))

    def test_hello_says_what_is_missing(self):
        h = self.ok("hello")
        self.assertTrue(h["can"]["apps"]["available"] and h["can"]["media"]["available"])
        self.assertFalse(h["can"]["webrtc"]["available"])
        self.assertIn("--video", h["can"]["webrtc"]["why"])
        self.assertIn("media", h["topics"])
        self.assertIn("events", h["routes"])

    def test_apps_and_their_windows(self):
        found = self.ok("apps")
        self.assertEqual([(a["name"], a["windows"], a["approved"]) for a in found["apps"]], [("Editor", ["w2"], False), ("Spotify", ["w1"], False)])
        self.assertEqual(found["other"], ["w3"])
        self.assertNotIn("editor.exe", json.dumps(found))       # no paths
        self.assertEqual(self.ok("apps/icon", id=found["apps"][0]["id"]), {"png": "cG5n"})

    def test_only_an_app_approved_at_the_pc_starts(self):
        app = self.ok("apps")["apps"][0]["id"]
        self.fails("not_approved", "apps/launch", id=app)
        self.ok("apps/approve", id=app)          # the answer at the PC is no
        self.assertEqual(self.settled("apps.approve"), "denied")
        self.fails("not_approved", "apps/launch", id=app)
        self.run.assert_not_called()
        self.answers.append(True)
        self.ok("apps/approve", id=app)
        self.assertTrue(until(lambda: self.store.get("approved") == [app]))
        self.assertTrue(self.ok("apps/launch", id=app)["started"])
        self.assertFalse(self.ok("apps/launch", id=app)["started"])      # a second tap
        self.run.assert_called_once_with(r"{GUID}\Editor\editor.exe")
        self.assertEqual(Store(self.path).get("approved"), [app])
        self.ok("apps/revoke", id=app)
        self.fails("not_approved", "apps/launch", id=app)
        self.fails("not_found", "apps/launch", id=r"C:\Windows\System32\cmd.exe")
        self.fails("not_found", "apps/approve", id="calc")
        self.srv.mouse.admin = True
        self.fails("forbidden", "apps/launch", id=app)

    def test_phone_input_is_off_while_the_pc_is_asked(self):
        hold = threading.Event()
        self.addCleanup(hold.set)
        self.asked.side_effect = lambda *a: hold.wait(3)
        app = self.ok("apps")["apps"][0]["id"]
        self.ok("apps/approve", id=app)
        self.assertTrue(until(lambda: self.srv.mouse.freeze.call_args_list))
        self.srv.mouse.freeze.assert_called_once_with(True)
        self.fails("busy", "ai/enable")
        hold.set()
        self.assertEqual(self.settled("apps.approve"), "allowed")
        self.srv.mouse.freeze.assert_called_with(False)

    def test_input_goes_to_the_selected_panel_only(self):
        def click(slot, viewer=None, hand=None):
            more = {k: v for k, v in (("X-Splice-Viewer", viewer), ("X-Splice-Hand", hand)) if v}
            r = self.raw("/mouse", dict(slot=slot, kind="click", x=.5, y=.5), {**self.auth, **more})
            return r.status, json.loads(r.read()).get("code")
        self.assertEqual(click(1), (200, None))                  # a page from before Halo
        self.assertEqual(click(1, "viewer01"), (409, "not_selected"))
        self.ok("input/select", viewer="viewer01", slot=1, hand="right")
        self.assertEqual(click(1, "viewer01", "right"), (200, None))
        self.assertEqual(click(2, "viewer01", "right"), (409, "other_panel"))
        self.assertEqual(click(1, "viewer01", "left"), (409, "other_hand"))
        self.assertEqual(click(1, "viewer01"), (409, "other_hand"))
        self.srv.mouse.release.reset_mock()
        self.ok("input/select", viewer="viewer01", slot=1, hand="right")
        self.srv.mouse.release.assert_not_called()               # a renewal keeps a drag alive
        self.ok("input/select", viewer="viewer02", slot=2)
        self.srv.mouse.release.assert_called_once()
        self.assertEqual(click(1, "viewer01", "right"), (409, "not_selected"))
        self.assertEqual(click(2, "viewer02"), (200, None))
        self.srv.halo.lease._now["until"] = 0
        self.assertEqual(click(2, "viewer02"), (409, "not_selected"))
        self.assertEqual(self.srv.mouse.act.call_count, 3)
        self.fails("bad_request", "input/select", viewer="viewer02", slot=99)
        self.fails("bad_request", "input/select", viewer="x", slot=1)

    def test_a_panel_that_closes_takes_its_input_along(self):
        self.ok("input/select", viewer="viewer01", slot=6)
        self.srv.popouts.closed(6)                                # another window may get number 6 next
        r = self.raw("/mouse", dict(slot=6, kind="click", x=.5, y=.5), {**self.auth, "X-Splice-Viewer": "viewer01"})
        self.assertEqual((r.status, self.srv.mouse.act.call_count), (409, 0))

    def test_no_panel_is_chosen_between_the_check_and_the_input(self):
        lease, order = self.srv.halo.lease, []
        lease._let_go = lambda: order.append("let go")
        lease.choose("viewer01", 1)
        order.clear()
        other = threading.Thread(target=lease.choose, args=("viewer02", 2))

        def down():
            other.start()
            time.sleep(.1)
            order.append("down")
            return True
        self.assertEqual(lease.use("viewer01", 1, None, down), (None, True))
        other.join()
        self.assertEqual(order, ["down", "let go"])

    def test_the_page_always_gets_an_answer(self):
        self.srv.halo.catalog.listing = Mock(side_effect=RuntimeError("C:/secret"))
        status, answer = self.ask("apps")
        self.assertEqual((status, answer["error"]["code"]), (500, "failed"))
        self.assertNotIn("secret", answer["error"]["message"])
        w = dict(name="A", panels=[dict(id="p", source=dict(kind="app"), position=[10 ** 400, 0, 0])])
        self.fails("bad_request", "workspaces/save", **w)
        with patch("splicesend.store.os.replace", side_effect=PermissionError(13, "x")):
            self.fails("failed", "prefs", set=dict(a=1))          # not "approve this app"

    def test_a_media_command_is_never_offered_twice(self):
        self.players.read.side_effect = TimeoutError
        self.ok("media/command", session="s1", action="next")     # done, though the list could not be read again
        self.players.command.side_effect = TimeoutError
        status, answer = self.ask("media/command", session="s1", action="next")
        self.assertEqual((status, answer["error"]["code"], answer["error"]["retry"]), (504, "timed_out", False))

    def test_windows(self):
        self.assertEqual(self.ok("windows/focus", id="w2"), {"slot": 1})
        self.assertEqual(self.ok("windows/stream", id="w1")["slot"], 6)
        self.fails("limit", "windows/stream", id="w2")
        self.assertEqual(self.ok("windows")["streamed"][0]["slot"], 6)
        self.srv.apps.focus.side_effect = CaptureError("Windows refused focus")
        self.fails("blocked", "windows/focus", id="w2")

    def test_media(self):
        s = self.ok("media")["sessions"][0]
        self.assertEqual((s["app"], s["title"], s["volume"]["id"], s["art"]), ("Spotify", "A", "m1", "t1"))
        self.assertTrue(self.ok("media/art", id="t1")["url"].startswith("data:image/png"))
        self.fails("not_found", "media/art", id="t2")
        self.ok("media/command", session="s1", action="seek", value=20)
        self.players.command.assert_called_with("s1", "seek", 20)
        self.ok("media/command", session="s1", action="volume", value=.25)
        self.mixer.change.assert_called_with("m1", .25, None)
        for action, value in (("seek", -1), ("seek", None), ("volume", 2), ("mute", 1), ("eject", None), ("next", 3)):
            self.fails("bad_request", "media/command", session="s1", action=action, value=value)
        self.players.command.return_value = False
        self.fails("not_supported", "media/command", session="s1", action="next")
        self.players.read.side_effect = ImportError
        self.fails("unavailable", "media")

    def test_reports_steer_quality(self):
        good = dict(rtt_ms=20, load_ms=5, decode_ms=4)
        self.assertEqual(self.ok("streams/report", viewer="viewer01", slot=0, measures=good)["quality"], "full")
        for _ in range(4):
            told = self.ok("streams/report", viewer="viewer01", slot=0, measures=dict(rtt_ms=200, load_ms=200))
        self.assertGreater(told["level"], 0)
        self.assertEqual(self.ok("state", topics=["health"])["health"]["data"]["viewers"]["viewer01"]["level"], told["level"])
        for bad in ({}, dict(rtt_ms=1), dict(rtt_ms=-1, load_ms=1), dict(rtt_ms=1, load_ms=1, more=1), dict(rtt_ms=True, load_ms=1)):
            self.fails("bad_request", "streams/report", viewer="viewer01", slot=0, measures=bad)

    def test_events(self):
        r = self.raw("/halo/v1/events", dict(topics=["prefs", "media", "windows", "streams", "devices", "health"]))
        self.assertEqual((r.status, r.getheader("Content-Type")), (200, "application/x-ndjson"))
        self.assertEqual(json.loads(r.readline())["topic"], "hello")
        first = {(e := json.loads(r.readline()))["topic"]: e for _ in range(6)}
        self.assertEqual(set(first), {"prefs", "media", "windows", "streams", "devices", "health"})
        self.assertEqual(first["devices"]["data"]["devices"][0]["id"], "pc")
        self.ok("prefs", set=dict(theme="x"))
        while (e := json.loads(r.readline()))["topic"] != "prefs":
            pass
        self.assertEqual(e["data"], dict(theme="x"))
        self.fails("unavailable", "events", topics=["nope"])
        self.fails("bad_request", "events", topics=[])

    def test_workspaces(self):
        p = dict(id="p1", source=dict(kind="app", ref="abc"), position=[0, 1.5, -2], group="g")
        w = self.ok("workspaces/save", name="Work", panels=[p], groups=[dict(id="g", name="PC", device="pc", apps=["abc"])])
        self.assertEqual((w["rev"], w["panels"][0]["size"]), (1, [1.6, .9]))
        w2 = self.ok("workspaces/save", id=w["id"], rev=1, name="Work 2", panels=[p], groups=w["groups"])
        self.assertEqual(w2["rev"], 2)
        self.assertEqual(self.fails("conflict", "workspaces/save", id=w["id"], rev=1, name="Old")["current"]["name"], "Work 2")
        self.ok("workspaces/activate", id=w["id"])
        self.assertEqual(Store(self.path).workspaces()["active"], w["id"])
        for change in (dict(position=[0, 0]), dict(position=[0, 0, "1"]), dict(position=[0, 0, 1e9]), dict(curve=2), dict(visible=1),
                       dict(group="none"), dict(source=dict(kind="file")), dict(colour="red"), dict(id="a b")):
            self.fails("bad_request", "workspaces/save", name="Bad", panels=[{**p, "group": None, **change}])
        self.fails("bad_request", "workspaces/save", name="Bad", panels=[dict(p, group=None)] * 2)
        self.fails("not_found", "workspaces/save", id="ws_none", rev=1, name="x")
        self.ok("workspaces/delete", id=w["id"])
        self.assertEqual(self.ok("workspaces"), dict(active=None, items=[]))
        self.fails("not_found", "workspaces/get", id=w["id"])

    def test_shortcuts_and_prefs(self):
        items = [dict(id="s1", app="abc", label=None, ext={})]
        self.assertEqual(self.ok("shortcuts", set=items)["shortcuts"], items)
        self.fails("bad_request", "shortcuts", set=items * 2)
        self.ok("prefs", set=dict(a=1, b=2))
        self.assertEqual(self.ok("prefs", set=dict(a=None))["prefs"], dict(b=2))
        self.fails("bad_request", "prefs", set=dict(a="x" * 20000))

    def test_ai_is_off_until_the_pc_says_yes(self):
        self.assertFalse(self.ok("ai")["enabled"])
        self.fails("ai_disabled", "ai/grant", name="Helper", level="observe", window="w1")
        self.answers += [True, False, True]
        self.ok("ai/enable")
        self.assertEqual(self.settled("ai.enable"), "allowed")
        made = self.ok("ai/grant", name="Helper", level="suggest", window="w1")
        self.assertEqual(self.ok("ai/observe", **made)["jpeg"], "anBlZw==")
        sg = self.ok("ai/suggest", text="Try this", **made)["id"]
        self.ok("ai/answer", id=sg, accept=True)
        self.fails("not_found", "ai/answer", id=sg, accept=True)
        self.fails("level", "ai/act", kind="click", x=.5, y=.5, **made)
        self.fails("not_granted", "ai/observe", grant=made["grant"], key="wrong")
        ask = self.ok("ai/grant", name="Helper", level="control", window="w1")
        self.assertTrue(until(lambda: self.asked.call_count == 2 and self.srv.halo.consent.state["state"] == "denied"))
        self.fails("not_found", "ai/collect", **ask)
        ask = self.ok("ai/grant", name="Helper", level="control", window="w1")
        self.assertTrue(until(lambda: self.srv.halo.consent.state == dict(id=ask["consent"], what="ai.control", state="allowed")))
        may = self.ok("ai/collect", **ask)
        self.fails("not_found", "ai/collect", **ask)            # the key is given out once
        self.fails("unavailable", "ai/act", kind="click", x=.5, y=.5, **may)     # not streamed
        self.ok("windows/stream", id="w1")
        self.ok("ai/act", kind="click", x=.5, y=.5, **may)
        self.srv.mouse.act.assert_called_once_with(6, "click", .5, .5, 0, 0)
        self.fails("bad_request", "ai/act", kind="down", x=.5, y=.5, **may)
        self.raw("/mouse", dict(slot=1, kind="move", x=.5, y=.5)).read()
        self.fails("owner_active", "ai/act", kind="click", x=.5, y=.5, **may)
        self.ok("ai/revoke", grant=may["grant"])
        self.fails("not_granted", "ai/act", kind="click", x=.5, y=.5, **may)
        self.ok("ai/disable")
        self.assertEqual(self.ok("ai")["grants"], [])
        log = json.dumps(self.ok("ai/log"))
        self.assertIn("taken back", log)
        self.assertNotIn("Try this", log)

    def test_page_and_module(self):
        def get(path, **h):
            c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=5)
            c.request("GET", path, headers=h)
            r = c.getresponse()
            body = r.read()
            c.close()
            return r.status, body
        me = {"Tailscale-User-Login": "me@example.com"}
        self.assertIn(b"window.spliceHalo=1;", get("/", **me)[1])
        self.assertEqual(get("/halo/tracking.js", **me)[0], 200)
        self.assertEqual(get("/halo/tracking.js")[0], 403)


class Saved(Base):
    def test_a_damaged_file_is_kept_aside(self):
        self.path.write_text('{"version": 1, "shortcuts": 5}')
        s = Store(self.path)
        self.assertEqual(s.get("shortcuts"), [])
        s.prefs(dict(a=1))
        self.assertIn("5", next(self.path.parent.glob("*.broken")).read_text())

    def test_no_file_can_stop_the_program(self):
        good = self.store.save(dict(name="A", panels=[dict(id="p", source=dict(kind="app", ref="x"), position=[0, 1, 2], ext=dict(a=1))]))
        self.assertEqual(Store(self.path).workspace(good["id"]), good)
        deep = '{"version":1,"prefs":' + '{"a":' * 5000 + "1" + "}" * 5001
        for bad in ('{"version":1,"workspaces":{"x":5}}', '{"version":1,"workspaces":{"x":{"id":"x","name":"A"}}}', '{"version":1,"approved":[5]}',
                    '{"version":9,"workspaces":{"x":5}}', '{"version":1,"shortcuts":[[]]}', "[]", "", deep):
            self.path.write_text(bad)
            s = Store(self.path)
            self.assertEqual((s.get("prefs"), s.workspaces()["items"], s.get("approved")), ({}, [], []), bad[:50])
        self.assertEqual(len(list(self.path.parent.glob("*.broken"))), 7)      # none written over another

    def test_damage_does_not_let_unpaired_devices_in(self):
        self.store.paired_only(True)
        self.assertTrue(Store(self.path).get("paired_only"))
        self.path.write_text(self.path.read_text()[:-20] + "#")
        self.assertTrue(Store(self.path).get("paired_only"))
        self.path.write_text('{"version": 1, "devices": [5]}')
        self.assertFalse(Store(self.path).get("paired_only"))

    def test_deep_settings_are_refused_and_do_no_harm(self):
        nest = {}
        for _ in range(600):
            nest = dict(a=nest)
        for change in (dict(k=nest), dict(k=[[[[[[[[[[[[[[[[[[[[[1]]]]]]]]]]]]]]]]]]]]])):
            with self.assertRaises(ValueError):
                self.store.prefs(change)
        self.store.prefs(dict(k=1))
        self.assertEqual(Store(self.path).get("prefs"), dict(k=1))

    def test_a_file_in_use_is_tried_again(self):
        import os
        real, busy = os.replace, [PermissionError(13, "x")] * 2
        with patch("splicesend.store.os.replace", side_effect=lambda a, b: (_ for _ in ()).throw(busy.pop()) if busy else real(a, b)):
            self.store.prefs(dict(a=1))
        self.assertEqual(Store(self.path).get("prefs"), dict(a=1))
        with patch("splicesend.store.os.replace", side_effect=PermissionError(13, "x")), self.assertRaisesRegex(OSError, "Another program"):
            self.store.prefs(dict(a=2))

    def test_a_newer_file_is_not_overwritten(self):
        self.path.write_text('{"version": 9, "prefs": {"a": 1}}')
        s = Store(self.path)
        self.assertEqual(s.get("prefs"), dict(a=1))
        with self.assertRaises(OSError):
            s.prefs(dict(a=2))
        self.assertIn('"version": 9', self.path.read_text())

    def test_a_failed_write_changes_nothing(self):
        self.store.prefs(dict(a=1))
        with patch("splicesend.store.os.replace", side_effect=OSError("full")), self.assertRaises(OSError):
            self.store.prefs(dict(a=2))
        self.assertEqual(self.store.get("prefs"), dict(a=1))
        self.assertEqual(Store(self.path).get("prefs"), dict(a=1))

    def test_two_pages_cannot_both_win(self):
        w = self.store.save(dict(name="A"))
        won = []

        def go(n):
            try:
                won.append(self.store.save(dict(id=w["id"], rev=1, name=n)))
            except Conflict:
                pass
        ts = [threading.Thread(target=go, args=(f"n{i}",)) for i in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(len(won), 1)


class HubTest(unittest.TestCase):
    def test_a_slow_listener_gets_only_the_newest(self):
        hub = Hub()
        hub.publish("a", 0)
        got = hub.listen(["a"], beat=.05)
        self.assertEqual(next(got)["data"], 0)
        for i in range(100):
            hub.publish("a", i)
        self.assertEqual(next(got)["data"], 99)
        self.assertIsNone(next(got))
        got.close()

    def test_sources_rest_without_listeners(self):
        hub, reads = Hub(), []
        hub.source("n", lambda: reads.append(1) or len(reads), .02)
        got = hub.listen(["n"])
        next(got), next(got)
        got.close()
        self.assertTrue(until(lambda: not hub._running))
        was = len(reads)
        time.sleep(.1)
        self.assertEqual(len(reads), was)
        many = [hub.listen(["n"]) for _ in range(4)]
        with self.assertRaises(Busy):
            hub.listen(["n"])
        [(next(m), m.close()) for m in many]
        self.assertFalse(hub._subs)

    def test_a_listener_that_never_starts_is_let_go(self):
        hub = Hub()
        hub.publish("a", 1)
        hub.listen(["a"]).close()
        self.assertFalse(hub._subs)

    def test_a_broken_source_says_so(self):
        hub = Hub()
        hub.source("n", lambda: 1 / 0, .02)
        got = hub.listen(["n"])
        self.assertEqual(next(got)["data"], {"error": "ZeroDivisionError"})
        got.close()


class Parts(Base):
    def test_position_is_sent_only_when_it_jumps(self):
        players = Mock()
        media = Media(players)
        with patch("splicesend.media.time.time") as clock:
            clock.return_value = 1000
            players.read.return_value = [session()]
            first = media.read()
            clock.return_value = 1005
            players.read.return_value = [session(position=15.3)]
            self.assertEqual(media.read(), first)                # it only played on
            players.read.return_value = [session(position=60.0)]
            self.assertEqual(media.read()["sessions"][0]["position"], 60)
            players.read.return_value = [session(position=60.0, state="paused")]
            self.assertEqual(media.read()["sessions"][0]["state"], "paused")

    def test_names(self):
        for source, name in (("SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify", "Spotify"), ("AppleInc.AppleMusicWin_x!App", "Apple Music"),
                             ("MSEdge", "Edge"), (r"C:\x\foobar2000.exe", "foobar2000"), ("", "Player")):
            self.assertEqual(friendly(source), name)

    def test_a_closed_player(self):
        players = Mock()
        players.read.return_value = []
        with self.assertRaises(MediaError):
            Media(players, Mock()).command("s1", "volume", .5)

    def test_what_counts_as_a_program(self):
        self.assertTrue(useful("Notepad", "x!App"))
        for name, ident in (("Site", "https://x"), ("Help", r"C:\a.CHM"), ("Uninstall x", "x"), (" ", "x")):
            self.assertFalse(useful(name, ident))

    def test_quality_goes_down_quickly_and_up_carefully(self):
        a, now, seen = Adapt(), 0, []
        for _ in range(2):
            a.heard(now, 500, 50)
        self.assertEqual(a.level, 1)
        for i in range(60):          # good, until it goes up again: then it fails at once
            now += 1
            seen.append(a.heard(now, 500 if a.level == 0 else 5, 50))
        changes = sum(x != y for x, y in zip(seen, seen[1:]))
        self.assertLess(changes, 9)
        for _ in range(40):
            now += 1
            a.heard(now, 5000, 50)
        self.assertEqual(a.level, len(LEVELS) - 1)

    def test_rates(self):
        n = dict(taken=0, made=0, grab=0.0, encode=0.0, overlap=0.0, bytes=0, sent=0, wgc=0)
        counts = {"6": n}
        stream = Mock(slot=6)
        stream.stats.state = "sharing"
        h = Health(lambda: counts, lambda: [stream], Mock(read=lambda: {}))
        with patch("splicesend.health.time.monotonic") as clock:
            clock.return_value = 100
            h.rates()
            counts = {"6": dict(taken=60, made=30, grab=1.2, encode=.3, overlap=0, bytes=1_000_000, sent=30, wgc=60)}
            clock.return_value = 101
            r = h.rates()["6"]
            self.assertEqual((r["captured_fps"], r["unique_fps"], r["capture_ms"], r["encode_ms"], r["mbps"], r["method"], r["state"]),
                             (60, 30, 20, 10, 8, "wgc", "sharing"))

    def test_a_yes_after_switching_off_counts_for_nothing(self):
        hold = threading.Event()
        consent = Consent(lambda *a: hold.wait(3))
        a = Assist(consent)
        a.enable()
        a.disable()
        hold.set()
        self.assertTrue(until(lambda: consent.state["state"] != "waiting"))
        self.assertFalse(a.enabled)

    def test_taking_everything_back_includes_the_open_question(self):
        hold = threading.Event()
        consent = Consent(lambda *a: hold.wait(3))
        a = Assist(consent)
        a.enabled = True
        _, question = a.grant("H", "control", "w1", "t", 1)
        a.revoke()
        hold.set()
        self.assertTrue(until(lambda: consent.state["state"] != "waiting"))
        self.assertEqual(a.state()["grants"], [])
        with self.assertRaises(Refused):
            a.collect(question)

    def test_each_yes_keeps_its_own_key(self):
        consent = Consent(lambda *a: True)
        a, asked = Assist(consent), []
        a.enabled = True
        for name in "AB":
            asked.append(a.grant(name, "control", "w1", "t", 1)[1])
            self.assertTrue(until(lambda: consent.state == dict(id=asked[-1], what="ai.control", state="allowed")))
        got = [a.collect(q)[0] for q in asked]
        self.assertEqual({g["id"]: g["name"] for g in a.state()["grants"]}, dict(zip(got, "AB")))
        with self.assertRaises(Refused):
            a.collect(asked[0])

    def test_the_question_survives_a_mouse_that_fails(self):
        def freeze(on):
            raise OSError
        consent = Consent(lambda *a: True, freeze)
        for _ in range(2):
            self.assertTrue(consent.request("x", "?", lambda yes: self.assertFalse(yes)))
            self.assertTrue(until(lambda: consent.state["state"] != "waiting"))
            self.assertEqual(consent.state["state"], "denied")

    def test_grants_run_out(self):
        gone = set()
        a = Assist(None, look=lambda w: b"x", alive=lambda w: w not in gone)
        a.enabled = True
        key, secret = a.grant("H", "observe", "w1", "t", 1)
        self.assertEqual(a.observe(key, secret), b"x")
        gone.add("w1")
        with self.assertRaises(Refused):
            a.observe(key, secret)
        gone.clear()
        key, secret = a.grant("H", "observe", "w1", "t", 1)
        a._grants[key]["until"] = 0
        with self.assertRaises(Refused):
            a.observe(key, secret)
        key, secret = a.grant("H", "observe", "w1", "t", 1)
        with self.assertRaises(Refused) as x:
            [a.observe(key, secret) for _ in range(9)]
        self.assertEqual(x.exception.code, "slow_down")


if __name__ == "__main__":
    unittest.main()
