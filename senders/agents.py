"""A status screen for Claude Code sessions on this PC.

python agents.py         serve http://127.0.0.1:8769/
python agents.py setup   print the hooks to merge into ~/.claude/settings.json
python agents.py hook    called by Claude Code; reports one event
python agents.py allow FOLDER    let your phone start agents there (restart the phone starter after the first)
python agents.py remove FOLDER   and stop that
python agents.py folders         list them, with what runs without asking

The status screen only watches. Prompts, commands and file contents are dropped by the hook and never sent.
"""
import json
import re
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = 8769
EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Notification", "Stop", "SessionEnd")
WITH_TOOL = ("PreToolUse", "PostToolUse")
ASKING = ("", None, "permission_prompt", "elicitation_dialog", "agent_needs_input")  # older versions send no type
QUIET = 600  # seconds without news before a working session is called quiet
KEEP = 6*3600
MOST = 50


def last(path):
    return re.split(r"[\\/]", str(path or "").rstrip("\\/"))[-1][:60]


def trim(data):
    """The only parts of a hook's input that leave the hook."""
    given = data.get("tool_input")
    file = given.get("file_path") if isinstance(given, dict) else None
    return {"id": str(data.get("session_id", ""))[:64], "event": str(data.get("hook_event_name", "")),
            "folder": last(data.get("cwd")), "tool": str(data.get("tool_name") or "")[:60], "file": last(file),
            "kind": str(data.get("notification_type") or "")[:40]}


class Board:
    def __init__(self, clock=time.time):
        self.clock, self.lock, self.all = clock, threading.Lock(), {}

    def take(self, e):
        key, event = e.get("id"), e.get("event")
        if not isinstance(key, str) or not key or event not in EVENTS:
            return False
        with self.lock:
            now = self.clock()
            if event == "SessionEnd":
                self.all.pop(key, None)
                return True
            s = self.all.setdefault(key, {"state": "ready", "doing": "", "since": now})
            s["folder"] = last(e.get("folder")) or s.get("folder", "")
            s["seen"] = now
            old = s["state"]
            if event == "UserPromptSubmit":
                s.update(state="working", doing="Thinking")
            elif event in WITH_TOOL:
                name = " ".join(str(e.get(k) or "")[:60] for k in ("tool", "file")).strip()
                s.update(state="working", doing=name if event == "PreToolUse" else "Thinking")
            elif event == "Notification" and e.get("kind") in ASKING:
                s.update(state="needs you", doing="")
            elif event == "Stop":
                s.update(state="finished", doing="")
            if s["state"] != old:
                s["since"] = now
            while len(self.all) > MOST:
                del self.all[min(self.all, key=lambda k: self.all[k]["seen"])]
        return True

    def now(self):
        with self.lock:
            t = self.clock()
            self.all = {k: s for k, s in self.all.items() if t-s["seen"] < KEEP}
            rows = [{"id": k[:4], "folder": s["folder"], "doing": s["doing"], "for": int(t-s["since"]),
                     "state": "quiet" if s["state"] == "working" and t-s["seen"] > QUIET else s["state"]}
                    for k, s in self.all.items()]
        order = ["needs you", "working", "quiet", "finished", "ready"]
        return sorted(rows, key=lambda r: (order.index(r["state"]), r["folder"], r["id"]))


PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><title>Agents</title>
<style>body{margin:0;padding:28px;background:#0c1420;color:#fff;font:24px/1.35 system-ui,sans-serif}
h1{font-size:30px;margin:0 0 20px}ul{list-style:none;margin:0;padding:0;display:grid;gap:14px}
li{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 20px;padding:18px 22px;border-radius:16px;background:#1a2940}
li *{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}b{font-size:28px}small{font-size:20px;color:#b9c9df}
.needs{background:#ffd179;color:#0c1420}.needs small{color:#3b2c08}.working i{color:#8ff5e2}i{font-style:normal;font-weight:600}</style>
<h1>Agents</h1><ul id="list"></ul><p id="none">No Claude Code sessions yet. Run "python agents.py setup" to connect them.</p>
<script>const list=document.getElementById('list'),none=document.getElementById('none')
const ago=s=>s<60?s+' s':s<3600?Math.floor(s/60)+' min':Math.floor(s/3600)+' h'
async function tick(){try{const rows=await(await fetch('/state',{cache:'no-store'})).json()
 list.replaceChildren(...rows.map(r=>{const li=document.createElement('li');li.className=r.state.split(' ')[0]
  for(const[tag,text]of[['b',r.folder||'Session'],['i',r.state[0].toUpperCase()+r.state.slice(1)],['small',r.doing||'Session '+r.id],['small',ago(r.for)]]){const e=document.createElement(tag);e.textContent=text;li.append(e)}return li}))
 none.hidden=rows.length>0;none.textContent='No Claude Code sessions yet. Run "python agents.py setup" to connect them.'
}catch{list.replaceChildren();none.hidden=false;none.textContent='The agent screen has stopped on this PC.'}setTimeout(tick,1000)}tick()</script></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body=b"", kind="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def local(self):  # another site that points its name at this PC sends its own Host
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def do_GET(self):
        if not self.local():
            return self.reply(403)
        if self.path == "/":
            return self.reply(200, PAGE.encode(), "text/html; charset=utf-8")
        if self.path == "/state":
            return self.reply(200, json.dumps(self.server.board.now()).encode())
        self.reply(404)

    def do_POST(self):
        # A web page cannot send this header here without permission, which is never given.
        if not self.local() or self.path != "/event" or self.headers.get("X-Splice-Agent") != "1":
            return self.reply(403)
        try:
            size = int(self.headers.get("Content-Length", ""))
            if not 0 < size <= 4096:
                return self.reply(413)
            event = json.loads(self.rfile.read(size))
        except ValueError:
            return self.reply(400)
        self.reply(204 if isinstance(event, dict) and self.server.board.take(event) else 400)


def serve(port=PORT):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    server.board = Board()
    return server


def hook(source, port=PORT):
    """Never delays or fails the agent, also when the screen is not running."""
    try:
        body = json.dumps(trim(json.load(source))).encode()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        opener.open(urllib.request.Request(f"http://127.0.0.1:{port}/event", body,
                    {"Content-Type": "application/json", "X-Splice-Agent": "1"}), timeout=1).close()
    except Exception:
        pass


def setup():
    run = " ".join(f'"{Path(p).resolve().as_posix()}"' for p in (sys.executable, __file__))+" hook"
    entry = {"type": "command", "command": run, "timeout": 5}
    return {"hooks": {e: [{**({"matcher": "*"} if e in WITH_TOOL else {}), "hooks": [entry]}] for e in EVENTS}}


if __name__ == "__main__":
    what = sys.argv[1:] or ["serve"]
    if what == ["hook"]:
        sys.stdin.reconfigure(encoding="utf-8")
        hook(sys.stdin)
    elif what == ["setup"]:
        print(json.dumps(setup(), indent=2))
    elif what[0] in ("allow", "remove") and len(what) == 2 or what == ["folders"]:
        from splicesend.agentrun import Refused, Store
        store = Store()
        try:
            if what[0] == "allow":
                print(f"Your phone can start agents in {store.allow(what[1])}")
            elif what[0] == "remove":
                store.remove(what[1])
            for folder, known in store.read().items():
                print(f"{folder}\n    without asking: {', '.join(known) or 'nothing yet'}")
        except Refused as e:
            sys.exit(str(e))
    elif what == ["serve"]:
        try:
            server = serve()
        except OSError:
            sys.exit(f"Port {PORT} is in use. The agent screen may already be running.")
        print(f"Agent screen: http://127.0.0.1:{PORT}/  (Ctrl+C to stop)")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    else:
        sys.exit(__doc__)
