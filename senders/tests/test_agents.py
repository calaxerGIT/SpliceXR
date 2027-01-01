import http.client
import io
import json
import threading
import unittest

import agents


class AgentsTest(unittest.TestCase):
    def setUp(self):
        self.server = agents.serve(0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            c.request(method, path, body, headers)
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def tell(self, event, **more):
        agents.hook(io.StringIO(json.dumps({"session_id": "abcdef", "cwd": "C:\\work\\Splice", "hook_event_name": event, **more})), self.port)
        return json.loads(self.ask("GET", "/state")[1])

    def test_a_session_from_start_to_end(self):
        self.assertEqual(self.tell("SessionStart")[0]["state"], "ready")
        self.assertEqual(self.tell("UserPromptSubmit", prompt="x")[0]["state"], "working")
        row = self.tell("PreToolUse", tool_name="Edit", tool_input={"file_path": "/a/b/room.html"})[0]
        self.assertEqual((row["folder"], row["doing"]), ("Splice", "Edit room.html"))
        self.assertEqual(self.tell("Notification", notification_type="permission_prompt")[0]["state"], "needs you")
        self.assertEqual(self.tell("PostToolUse", tool_name="Edit")[0]["state"], "working")
        self.assertEqual(self.tell("Stop")[0]["state"], "finished")
        self.assertEqual(self.tell("Notification", notification_type="idle_prompt")[0]["state"], "finished")
        self.assertEqual(self.tell("SessionEnd"), [])

    def test_private_parts_are_dropped(self):
        sent = json.dumps(agents.trim({"session_id": "a", "cwd": "/home/me/p", "prompt": "SECRET", "message": "SECRET",
                                       "tool_name": "Bash", "tool_input": {"command": "SECRET"}, "tool_response": "SECRET"}))
        self.assertNotIn("SECRET", sent)
        self.assertNotIn("/home/me", sent)

    def test_other_sites_are_refused(self):
        body = json.dumps({"id": "a", "event": "Stop"})
        self.assertEqual(self.ask("POST", "/event", body)[0], 403)
        self.assertEqual(self.ask("GET", "/state", Host="evil.example")[0], 403)
        self.assertEqual(self.ask("POST", "/event", "[]", **{"X-Splice-Agent": "1"})[0], 400)
        self.assertEqual(self.ask("POST", "/event", "x"*5000, **{"X-Splice-Agent": "1"})[0], 413)

    def test_quiet_then_forgotten(self):
        t = [0]
        board = agents.Board(lambda: t[0])
        board.take({"id": "a", "event": "UserPromptSubmit"})
        t[0] = agents.QUIET+1
        self.assertEqual(board.now()[0]["state"], "quiet")
        t[0] = agents.KEEP+1
        self.assertEqual(board.now(), [])

    def test_the_hook_never_fails(self):
        agents.hook(io.StringIO("not json"), self.port)
        agents.hook(io.StringIO("{}"), 1)


if __name__ == "__main__":
    unittest.main()
