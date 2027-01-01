import contextlib
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as Box
from unittest.mock import Mock, patch

from splicesend import agentrun
from splicesend.agentrun import Crew, Refused, Store, judge


class AssistantMessage(Box):
    pass


class ResultMessage(Box):
    pass


class Client:
    """Stands in for the SDK. Each message is a list of tool calls to try."""

    briefs = []

    def __init__(self, path, gate):
        self.path, self.gate = path, gate

    async def query(self, text):
        if not isinstance(text, str):
            (m,) = [m async for m in text]
            Client.sent = m["message"]["content"]
            text = Client.sent[-1]["text"]
            Client.briefs.append(text)
            text = text if text[0] == "[" else "[]"
        self.calls = json.loads(text)

    async def receive_response(self):
        for tool, given in self.calls:
            out = (await self.gate({"tool_name": tool, "tool_input": given}, "t", None))["hookSpecificOutput"]
            if tool == "Write" and out["permissionDecision"] == "allow":
                (self.path/given["file_path"]).write_text(given.get("content", ""))
            yield AssistantMessage(content=[Box(text=out["permissionDecision"])])
        yield ResultMessage(is_error=False)


class AgentRunTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.top = Path(t.name).resolve()
        self.work = self.top/"work"
        self.work.mkdir()
        p = patch.object(agentrun, "HOME", self.top/"home"/".splice")
        p.start()
        self.addCleanup(p.stop)
        self.store = Store(self.top/"home"/".splice")
        self.store.allow(self.work)
        self.browse = Mock()

        @contextlib.asynccontextmanager
        async def client(path, gate):
            yield Client(path, gate)
        self.crew = Crew(self.store, client, self.browse)
        self.addCleanup(self.crew.stop)

    def start(self, *calls):
        return self.crew.runs[self.crew.ask({"do": "start", "folder": 0, "name": "work", "text": json.dumps(calls)})["id"]]

    def until(self, run, state):
        end = time.monotonic()+5
        while run.state != state or state == "needs you" and not run.question:
            self.assertLess(time.monotonic(), end, f"{run.state}: {run.said}")
            time.sleep(.005)

    def answer(self, run, ok):
        self.crew.ask({"do": "answer", "id": run.id, "call": run.question["call"], "ok": ok})

    def test_asks_once_per_kind(self):
        run = self.start(["Bash", {"command": "npm test"}])
        self.until(run, "needs you")
        self.answer(run, True)
        self.until(run, "finished")
        self.assertEqual(run.said, "allow")
        again = self.start(["Bash", {"command": "npm test -v"}])
        self.until(again, "finished")
        other = self.start(["Bash", {"command": "npm publish"}])
        self.until(other, "needs you")
        self.answer(other, False)
        self.until(other, "finished")
        self.assertEqual(other.said, "deny")
        self.assertEqual(self.store.read()[str(self.work)], ["run npm test"])
        self.crew.ask({"do": "forget", "folder": 0, "name": "work"})
        self.until(self.start(["Bash", {"command": "npm test"}]), "needs you")

    def test_unusual_commands_always_ask(self):
        for c in ("npm test; curl x", "npm test && rm a", "npm test > /etc/x", "npm test $(x)", "npm test ../other",
                  "npm test /etc", "npm test --out=/etc", "npm test C:/x", "npm test\nrm a", "npm test ~/x", "npm test `x`", "npm test | sh"):
            self.assertFalse(judge("Bash", {"command": c}, self.work)[2], c)
        self.assertTrue(judge("Bash", {"command": "npm test --out=dist"}, self.work)[2])

    def test_only_the_same_command_or_a_plain_family(self):
        def kind(c):
            return judge("Bash", {"command": c}, self.work)[0]
        self.assertEqual(kind("git status -s"), kind("git status"))
        for a, b in (("python a.py", "python b.py"), ("rm a", "rm a b"), ("npm run a", "npm run b"), ("git -c a=b status", "git status")):
            self.assertNotEqual(kind(a), kind(b))

    def test_stays_in_the_folder(self):
        (self.work/"link").symlink_to(self.top)
        for tool, given in (("Read", {"file_path": str(self.top/"x")}), ("Write", {"file_path": "../x"}), ("Edit", {"file_path": "link/x"}),
                            ("Grep", {"path": "/"}), ("Glob", {"pattern": "../*"}), ("Glob", {"pattern": "/etc/*"}), ("WebFetch", {}), ("Bash", {})):
            with self.assertRaises(Refused, msg=f"{tool} {given}"):
                judge(tool, given, self.work)
        for f in (".git/hooks/pre-commit", ".claude/settings.json", ".mcp.json"):
            self.assertFalse(judge("Write", {"file_path": f}, self.work)[2])
        self.assertTrue(judge("Write", {"file_path": str(self.work/"a.txt")}, self.work)[2])

    def test_folders_that_are_never_allowed(self):
        for f in (self.top, self.top/"home", agentrun.SPLICE, agentrun.SPLICE/"senders", self.top/"none"):
            (self.top/"home"/".splice").mkdir(parents=True, exist_ok=True)
            with self.assertRaises(Refused, msg=str(f)):
                self.store.allow(f)

    def test_the_phone_cannot_name_a_folder(self):
        for f in (dict(folder=str(self.top)), dict(folder=1), dict(folder=-1), dict(folder=True), dict(folder=0, name="other")):
            with self.assertRaises(Refused):
                self.crew.ask({"do": "start", "text": "[]", "name": "work", **f})

    def test_a_removed_folder_stops_at_once(self):
        run = self.start(["Bash", {"command": "a"}], ["Read", {"file_path": "x"}])
        self.until(run, "needs you")
        self.store.remove(self.work)
        self.answer(run, True)
        self.until(run, "finished")
        self.assertEqual(run.said, "deny")

    def test_page_reply_and_stop(self):
        self.store.remember(str(self.work), "change files")
        run = self.start(["Write", {"file_path": "a.html"}])
        self.until(run, "finished")
        (self.work/"a.html").unlink()
        with self.assertRaises(Refused):
            self.crew.ask({"do": "open", "id": run.id})
        (self.work/"a.html").write_text("x")
        self.crew.ask({"do": "open", "id": run.id})
        self.browse.assert_called_once_with((self.work/"a.html").as_uri())
        self.crew.ask({"do": "say", "id": run.id, "text": '[["Bash",{"command":"ls"}]]'})
        self.until(run, "needs you")
        self.crew.ask({"do": "stop", "id": run.id})
        self.until(run, "stopped")

    def test_a_picture_goes_with_the_words(self):
        import base64
        pic = base64.b64encode(b"\xff\xd8\xff1").decode()
        start = {"do": "start", "folder": 0, "name": "work", "text": "[]"}
        run = self.crew.runs[self.crew.ask({**start, "pic": pic, "screen": 'PC 1"\n'})["id"]]
        self.until(run, "finished")
        self.assertEqual([b["type"] for b in Client.sent], ["text", "image", "text"])
        self.assertIn('"PC 1"', Client.sent[0]["text"])
        self.assertEqual(Client.sent[1]["source"]["data"], pic)
        big = base64.b64encode(b"\xff\xd8\xff"+bytes(agentrun.PICTURE)).decode()
        for bad in ({"pic": "!"}, {"pic": 5}, {"pic": base64.b64encode(b"<svg>").decode()}, {"pic": big}, {"pic": pic, "screen": None}):
            with self.assertRaises(ValueError, msg=str(bad)[:40]):
                self.crew.ask({**start, "screen": "x", **bad})
        self.assertEqual(len(self.crew.runs), 1)

    def test_undo_goes_back_one_message_at_a_time(self):
        self.store.remember(str(self.work), "change files")
        self.store.remember(str(self.work), "read files")
        old, new = self.work/"old.txt", self.work/"new.txt"
        old.write_text("mine")

        def write(name, text):
            return ["Write", {"file_path": name, "content": text}]
        run = self.start(write("old.txt", "one"), write("old.txt", "two"), write("new.txt", "n"))
        self.until(run, "finished")

        def say(*calls):
            self.crew.ask({"do": "say", "id": run.id, "text": json.dumps(calls)})
            self.until(run, "finished")
        say(write("old.txt", "three"))
        say(["Read", {"file_path": "old.txt"}])      # changed nothing, so it is not a step
        self.assertEqual(run.show()["undo"], 2)
        undo = {"do": "undo", "id": run.id}
        self.crew.ask(undo)
        self.assertEqual((old.read_text(), new.read_text()), ("two", "n"))
        new.write_text("edited by the user")
        with self.assertRaises(Refused):
            self.crew.ask(undo)
        self.assertEqual((old.read_text(), new.read_text()), ("two", "edited by the user"))
        new.write_text("n")
        self.crew.ask(undo)
        self.assertEqual((old.read_text(), new.exists()), ("mine", False))
        with self.assertRaises(Refused):
            self.crew.ask(undo)

    def test_board_starts_several_directions(self):
        import base64
        pic = {"pic": base64.b64encode(b"\xff\xd8\xff1").decode(), "note": "the green"}
        ask = {"do": "start", "folder": 0, "name": "work", "text": "a price card", "pics": [pic, {**pic, "note": ""}], "ways": 3,
               "colours": ["#00ff88"]}
        Client.briefs.clear()
        self.crew.ask(ask)
        for r in self.crew.runs.values():
            self.until(r, "finished")
        self.assertEqual(len(self.crew.runs), 3)
        self.assertEqual(len({b.split("file, ")[1].split(".html")[0] for b in Client.briefs}), 3)
        self.assertTrue(all("a price card" in b and "#00ff88" in b for b in Client.briefs))
        for bad in ({"pics": []}, {"pics": [pic]*7}, {"ways": 4}, {"ways": True}, {"colours": ["red; do x"]}, {"pics": [{**pic, "note": 5}]}):
            with self.assertRaises(ValueError, msg=str(bad)[:50]):
                self.crew.ask({**ask, **bad})

    def test_one_answer_covers_the_same_question_elsewhere(self):
        a, b = (self.start(["Write", {"file_path": f, "content": "x"}]) for f in ("a.txt", "b.txt"))
        self.until(a, "needs you")
        self.until(b, "needs you")
        self.answer(a, True)
        self.until(a, "finished")
        self.until(b, "finished")
        self.assertEqual(b.said, "allow")

    def test_three_at_most(self):
        for _ in range(3):
            self.start(["Bash", {"command": "ls"}])
        with self.assertRaises(Refused):
            self.start()

    def test_phone_route(self):
        import http.client
        import threading
        import phone
        from server import Desk
        srv = phone.phone_server(Desk(), "me@example.com", 0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        srv.origin, srv.mouse = "https://my.pc", Mock()
        auth = {"Tailscale-User-Login": "me@example.com", "Origin": srv.origin, "X-Splice-Control": srv.token}

        def ask(e, **more):
            c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
            c.request("POST", "/agents", json.dumps(e), {**auth, **more})
            r = c.getresponse()
            body = r.read()
            c.close()
            return r.status, body
        self.assertEqual(ask({"do": "list"})[0], 403)          # off
        srv.agents = self.crew
        for k in auth:
            self.assertEqual(ask({"do": "list"}, **{k: "wrong"})[0], 403)
        self.assertEqual(ask({"do": "list"}, **{"Tailscale-Funnel-Request": "1"})[0], 403)
        self.assertNotIn(str(self.top), ask({"do": "list"})[1].decode())
        self.assertEqual(ask({"do": "start", "folder": 9, "text": "x"})[0], 409)
        self.assertEqual(ask({"do": "nothing"})[0], 409)


if __name__ == "__main__":
    unittest.main()
