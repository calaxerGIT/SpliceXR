"""Halo's Music, Spaces and Assistant pages against the real Halo routes, over real HTTP through phone.py.

Windows, the players and the person at the PC are stand-ins, and the phone is Chromium, so this is not an iPhone or
Windows pass. Run from senders with Playwright Chromium (CHROMIUM=path). SHOTS=folder also saves pictures.
"""
import http.client
import io
import json
import os
import queue
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import Mock

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2] / "sim")]

from PIL import Image  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

import phone  # noqa: E402
from server import Desk  # noqa: E402
from splicesend.catalog import Catalog  # noqa: E402
from splicesend.consent import Consent  # noqa: E402
from splicesend.halo import Halo  # noqa: E402
from splicesend.media import Media  # noqa: E402
from splicesend.monitors import CaptureError  # noqa: E402
from splicesend.popout import Feed  # noqa: E402
from splicesend.store import Store  # noqa: E402

LOGIN, EVIL = "me@example.com", "<img src=x onerror=window.hacked=1><b>Song</b>"
os.environ["SPLICE_TOKENS"] = "a" * 32 + " " + "b" * 32       # a PC that comes back has the same ones, as after an update
SHOTS = os.getenv("SHOTS")


def picture(colour, size=(960, 540)):
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, "JPEG")
    return out.getvalue()


class Apps:
    def __init__(self):
        self.gone, self.desktop, self.focus = set(), Mock(), Mock(return_value=1)
        self.desktop.aumid.return_value = None
        self.cards = [dict(id=f"w{i}", title=t, icon="0", slot=0, minimized=False, group=g, browser=False, bounds=[.1, .1, .9, .9])
                      for i, (t, g) in enumerate((("Ableton", "ableton"), (EVIL, None), ("Notes", None), ("Mail", None), ("Photos", None)))]

    def listing(self):
        return [c for c in self.cards if c["id"] not in self.gone]

    def key(self, token):
        return next(((i + 1, 100 + i) for i, c in enumerate(self.cards) if c["id"] == token), None)

    def resolve(self, token):
        card = next((c for c in self.listing() if c["id"] == token), None)
        if card is None:
            raise CaptureError("Window changed")
        return self.key(token)[0], card

    def preview(self, token):
        return picture("teal", (64, 36))


class Popouts:
    def __init__(self, apps):
        self.apps, self.at = apps, {}

    def mark(self, cards):
        return [dict(c, out=self.at.get(c["id"], (None,))[0]) for c in cards]

    def listing(self):
        return [dict(slot=s, label=n, near=0) for s, n, _ in self.at.values()]

    def feed(self, slot):
        return next((f for s, _, f in self.at.values() if s == slot), None)

    def open(self, token):
        if token not in self.at:
            slot, feed = next(n for n in range(6, 11) if not self.feed(n)), Feed()
            feed.publish(slot, PICTURES["purple"])
            self.at[token] = slot, self.apps.resolve(token)[1]["title"], feed
        slot, name, _ = self.at[token]
        return dict(slot=slot, label=name, near=0)

    def close(self, slot):
        key = next((k for k, v in self.at.items() if v[0] == slot), None)
        return bool(key and self.at.pop(key))


class Players:
    """Two players that do what they are told, and write it down."""

    def __init__(self):
        everything = dict.fromkeys(("play", "pause", "toggle", "stop", "next", "previous", "seek"), True)
        cover = io.BytesIO()
        Image.linear_gradient("L").resize((96, 96)).save(cover, "PNG")
        import base64
        art = "data:image/png;base64," + base64.b64encode(cover.getvalue()).decode()
        self.commands, self.rows = [], [
            dict(id="s1", source="Spotify.exe", current=True, track="t1", title=EVIL, artist="An artist", album="An album", state="playing",
                 position=61.0, duration=200.0, rate=1.0, art=art, can=everything),
            dict(id="s2", source="chrome", current=False, track="t2", title="A video", artist="", album="", state="paused",
                 position=5.0, duration=0.0, rate=1.0, art=None, can=dict(everything, next=False, previous=False))]
        self.began = time.time()

    def read(self, known):
        return [dict(s, position=s["position"] + (time.time() - self.began if s["state"] == "playing" else 0)) for s in self.rows]

    def command(self, key, action, value):
        self.commands.append((key, action))
        row = next(s for s in self.rows if s["id"] == key)
        if action in ("play", "pause"):
            row["state"] = "playing" if action == "play" else "paused"
        if action == "next":
            row.update(track="t3", title="The next one")
        return True


class PC:
    """phone.py's own server with stand-ins behind it. It can go away and come back on the same port."""

    def __init__(self, home, sound=True, control=True):
        self.home, self.sound, self.control, self.port = home, sound, control, 0
        self.apps, self.players, self.answers, self.volumes = Apps(), Players(), queue.Queue(), []
        self.popouts, self.row = Popouts(self.apps), dict(id="m1", name="Spotify", volume=.5, muted=False)
        self.start()

    def change(self, key, volume, muted):
        self.volumes.append((volume, muted))
        self.row.update({k: v for k, v in (("volume", volume), ("muted", muted)) if v is not None})
        return True

    def ask(self, title, text):
        """The person at the PC. No answer in time is a no."""
        try:
            return self.answers.get(timeout=8)
        except queue.Empty:
            return False

    def start(self):
        desk = Desk()
        self.srv = srv = phone.phone_server(desk, LOGIN, self.port, mouse=Mock(admin=False))
        srv.mouse.act.return_value, srv.mouse.where.return_value = True, ""
        self.port = srv.server_address[1]
        self.token = srv.token = getattr(self, "token", srv.token)      # the sender keeps it when it restarts itself
        srv.origin = self.url = f"http://127.0.0.1:{self.port}"
        srv.apps, srv.popouts, mixer = (self.apps, self.popouts, Mock()) if self.control else (None, None, Mock())
        mixer.listing.side_effect = lambda: dict(apps=[dict(self.row)])
        mixer.change.side_effect = self.change
        store = Store(Path(self.home) / "halo.json")
        srv.halo = Halo(srv, store, Catalog(store, lambda: [], lambda i: None, Mock()) if self.control else None,
                        Media(self.players, mixer) if self.sound else None, Consent(self.ask, freeze=srv.mouse.freeze))
        self.lines, accept = [], srv.get_request

        def remember():
            line = accept()
            self.lines.append(line[0])
            return line
        srv.get_request, srv.handle_error = remember, lambda *a: None      # lines are cut on purpose
        self.up = True

        def frames():
            while self.up and self.srv is srv:
                for i, colour in enumerate(("navy", "darkgreen", "maroon")):
                    desk.publish(i, PICTURES[colour])
                for slot, _, feed in list(self.popouts.at.values()):
                    feed.publish(slot, PICTURES["purple"])
                time.sleep(.3)
        threading.Thread(target=frames, daemon=True).start()
        threading.Thread(target=srv.serve_forever, daemon=True).start()

    def stop(self):
        self.up = False
        self.srv.shutdown()
        self.srv.server_close()
        for line in self.lines:
            try:
                line.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def post(self, route, **body):
        """Another page of the same owner, or a helper."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("POST", "/halo/v1/" + route, json.dumps(body),
                  {"Tailscale-User-Login": LOGIN, "Origin": self.srv.origin, "X-Splice-Control": self.srv.token})
        answer = json.loads(c.getresponse().read())
        c.close()
        return answer


PICTURES = {c: picture(c) for c in ("navy", "darkgreen", "maroon", "purple")}
done = []


def said(what):
    done.append(what)
    print("ok  " + what, flush=True)


def until(check, why, seconds=6):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return
        time.sleep(.05)
    raise AssertionError(why)


with sync_playwright() as p, tempfile.TemporaryDirectory() as home:
    path = os.getenv("CHROMIUM") or "/opt/pw-browsers/chromium"
    browser = p.chromium.launch(executable_path=path if Path(path).is_file() else None)
    errors, logs, made = [], [], []

    def visit(pc, size=(844, 390), store=None, ahead=0):
        context = browser.new_context(viewport=dict(width=size[0], height=size[1]), has_touch=True, service_workers="block",
                                      extra_http_headers={"Tailscale-User-Login": LOGIN})
        context.grant_permissions(["clipboard-read", "clipboard-write"], origin=pc.url)
        context.add_init_script("Element.prototype.requestFullscreen=undefined")
        if ahead:
            context.add_init_script(f"{{const now=Date.now;Date.now=()=>now()+{ahead}}}")
        if store:
            context.add_init_script(f"for(const[k,v]of Object.entries({json.dumps(store)}))localStorage.getItem(k)??localStorage.setItem(k,v)")
        page = context.new_page()
        page.set_default_timeout(5000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: logs.append(m.text))

        def inside(route):       # the room's own parts, which the page keeps to itself
            answer, mark = route.fetch(), "Halo.spaces={snapshot,planOf}"
            assert mark in answer.text()
            route.fulfill(response=answer, body=answer.text().replace(mark, "window.room={S,pops,popped,place,remember,select,usePlan,sendBack};" + mark))
        page.route(pc.url + "/", inside)
        page.goto(pc.url)
        page.wait_for_function("Halo.link.live")
        return page

    def go(page, name):
        if page.locator("#halo header").count() == 0:
            page.click("#apps")
            if page.locator("#halo header").count() == 0:
                page.locator("#halob").evaluate("b => b.click()")
        if name == "Music":
            page.locator("#halo nav").last.get_by_role("button", name="Wrist").click()
            page.locator("#halo article").get_by_role("button", name="Music", exact=True).click()
        else:
            page.locator("#halo nav").last.get_by_role("button", name=name).click()

    def button(page, name, exact=True):
        return page.locator("#halo article").get_by_role("button", name=name, exact=exact)

    def text(page):
        return page.locator("#halo article").inner_text()

    def sees(page, words, seconds=6):
        until(lambda: words in text(page), f"missing {words!r} in {text(page)!r}", seconds)

    def fits(page, name):
        """No scrolling, and every target of the page is at least 40 px. Also saves a picture."""
        page.wait_for_timeout(800)
        if SHOTS:
            page.screenshot(path=f"{SHOTS}/{name}.png")
        made.append(name)
        bad = page.evaluate("""()=>{const t=document.getElementById('appTree'),b=t.getBoundingClientRect(),out=[]
            if(t.scrollHeight>t.clientHeight+1||t.scrollWidth>t.clientWidth+1)out.push(`scrolls: ${t.scrollWidth}x${t.scrollHeight} in ${t.clientWidth}x${t.clientHeight}`)
            for(const n of document.querySelectorAll('#halo article button,#halo article input,#haloHelpers button')){const r=n.getBoundingClientRect();if(!r.width)continue
             if(r.width<39.5||r.height<39.5)out.push(`small: ${n.textContent} ${r.width}x${r.height}`)
             if(!n.textContent.trim()&&!n.getAttribute('aria-label'))out.push('no name')
             if(n.closest('article')&&(r.left<b.left||r.right>b.right))out.push('outside: '+n.textContent)}
            return out}""")
        assert not bad, (name, bad)

    def space(page, name):
        """Tap a space, which may be on a later page of the list."""
        more, it = page.locator("#halo").get_by_role("button", name="More: Spaces on your PC"), page.locator(".hp-list button").filter(
            has=page.get_by_text(name, exact=True))
        while not it.count():
            assert more.get_attribute("aria-disabled") != "true", name
            more.click()
        it.click()

    # Music
    pc = PC(home)
    page = visit(pc)
    go(page, "Music")
    sees(page, "An artist · An album")
    assert EVIL in text(page) and not page.evaluate("window.hacked") and page.locator("#halo article .hp-words img").count() == 0
    page.locator(".hp-art img").wait_for()
    said("a title with HTML is shown as text")
    fits(page, "music")
    before = page.locator(".hp-time").inner_text()
    until(lambda: page.locator(".hp-time").inner_text() != before, "the time stands still")
    assert before.startswith("1:"), before
    button(page, "Pause").click()
    button(page, "Play").wait_for()
    button(page, "Play").click()
    button(page, "Pause").wait_for()
    button(page, "Next").click()
    sees(page, "The next one")
    assert pc.players.commands == [("s1", "pause"), ("s1", "play"), ("s1", "next")], pc.players.commands
    button(page, "Louder").click()
    sees(page, "60%")
    button(page, "Mute").click()
    sees(page, "Muted")
    button(page, "Unmute").click()
    sees(page, "60%")
    assert pc.volumes == [(.6, None), (None, True), (None, False)], pc.volumes
    button(page, "Chrome").click()
    sees(page, "A video")
    for name in ("Next", "Previous"):
        assert button(page, name).get_attribute("aria-disabled") == "true"
        button(page, name).evaluate("b=>b.click()")
    page.wait_for_timeout(200)
    assert len(pc.players.commands) == 3 and not page.locator("#halo").get_by_role("button", name="Louder").is_visible()
    button(page, "Spotify").click()
    said("music: live events, commands once each, what a player cannot do, volume and mute, two players")

    # What is aimed at or pressed stays, with the same focus and without a second entry
    page.evaluate("""()=>{window.kept=[...document.querySelectorAll('#halo article button')].find(b=>b.title==='Next');kept.classList.add('aim')
        window.at=JSON.stringify(kept.getBoundingClientRect());window.had=document.activeElement}""")
    pc.players.rows.pop()
    pc.players.rows[0].update(track="t4", title="Changed elsewhere")
    sees(page, "Changed elsewhere")
    page.wait_for_timeout(700)
    assert page.evaluate("kept.isConnected&&at===JSON.stringify(kept.getBoundingClientRect())&&had===document.activeElement&&!!had")
    assert not page.evaluate("document.querySelector('#halo article').getAnimations({subtree:true}).filter(a=>a.playState==='running').length")
    page.evaluate("kept.classList.remove('aim')")
    until(lambda: not button(page, "Chrome").is_visible(), "the closed player stays")
    said("an update keeps the aimed button, its place and the focus, and plays no entry")

    # The widget
    button(page, "Float the player over the room").click()
    float_ = page.locator("#floatHalo")
    until(lambda: "Changed elsewhere" in float_.inner_text() and "Demo" not in float_.inner_text(), "the widget is not live")
    if SHOTS:
        page.wait_for_timeout(300)
        page.screenshot(path=f"{SHOTS}/widget.png")
    float_.get_by_role("button", name="Pause").click()
    float_.get_by_role("button", name="Play").wait_for()
    float_.get_by_role("button", name="Close").click()
    said("the floating player is the real one")
    pc.players.rows[:] = []
    go(page, "Music")
    sees(page, "Nothing is playing")
    fits(page, "music-nothing")
    pc.players.rows[:] = Players().rows
    sees(page, "An artist")

    # The PC goes away and comes back
    count = len(pc.players.commands)
    pc.stop()
    sees(page, "Reconnecting to your PC", 15)
    fits(page, "music-offline")
    button(page, "Next").evaluate("b=>b.click()")
    assert "error" in page.evaluate("Halo.link.call('media/command',{session:'s1',action:'next'}).catch(e=>'error '+e.code)")
    pc.start()
    until(lambda: page.evaluate("Halo.link.live") and "Reconnecting" not in text(page), "it did not come back", 20)
    page.wait_for_timeout(1500)
    assert len(pc.players.commands) == count, pc.players.commands[count:]
    button(page, "Next").click()
    sees(page, "The next one")
    assert len(pc.players.commands) == count + 1
    said("the PC goes away and comes back: nothing is sent again")
    page.context.close()

    # Spaces
    spots = {"splice-spots": json.dumps({"PC 1": [-41.3, 12.5, 1.35], "PC 2": [3.2, -8.1, .8], "Ableton": [31.7, 4.4, 1.6]}), "splice-screen-2": "off"}
    pc.popouts.open("w0")
    page = visit(pc, store=spots)
    page.wait_for_function("Halo.spaces.snapshot().panels.some(p=>p.id==='p6')")
    now = "()=>JSON.parse(JSON.stringify(Halo.spaces.planOf(Halo.spaces.snapshot()).L))"
    first = page.evaluate(now)
    assert first["at"]["PC 1"] == [-41.3, 12.5, 1.35] and first["at"]["Ableton"] == [31.7, 4.4, 1.6] and first["out"] == ["Ableton"], first
    assert "PC 3" not in first["on"] and "PC 1" in first["on"], first
    go(page, "Spaces")
    sees(page, "No spaces on your PC yet")
    fits(page, "spaces-empty")
    button(page, "Save this layout").click()
    page.get_by_label("Name of the space").fill("Studio")
    fits(page, "spaces-name")
    button(page, "Save on PC").click()
    sees(page, "Saved “Studio”")
    w = pc.post("workspaces")["data"]["items"][0]
    kept = pc.post("workspaces/get", id=w["id"])["data"]
    one = next(q for q in kept["panels"] if q["source"] == dict(kind="monitor", ref="0", device="pc"))
    assert one["size"] == [1.6 * 1.35, .9 * 1.35] and one["rotation"][:2] == [12.5, 41.3] and one["position"][0] < 0 < one["position"][1], one
    said("a layout is saved, in metres and degrees")

    # Something else is arranged, then the space is used again
    button(page, "Productivity").click()
    until(lambda: page.evaluate(now)["at"]["PC 1"] != [-41.3, 12.5, 1.35], "the layout did not change")
    go(page, "Spaces")
    pc.post("workspaces/save", name="Reading")
    pc.post("workspaces/save", name=EVIL[:60])
    pc.post("workspaces/save", name="Other")
    page.locator("#halo").get_by_role("button", name="More: Spaces on your PC").wait_for()
    fits(page, "spaces")
    space(page, "Studio")
    until(lambda: page.evaluate(now) == first, f"not the same again: {page.evaluate(now)} {first}")
    assert pc.post("workspaces")["data"]["active"] == w["id"] and not page.evaluate("window.hacked")
    said("a space comes back exactly: places, sizes, what is on and which windows are out")

    # Two windows of one name come back as two, each to its place. Focus keeps the second one
    pc.apps.cards.append(dict(pc.apps.cards[2], id="w9"))
    outs = "()=>[...room.pops.values()].map(s=>s.n).sort()"
    for card in ("w2", "w9"):
        page.evaluate("one=>room.popped(one)", pc.popouts.open(card))
    until(lambda: page.evaluate("room.S.filter(s=>s.pop).length") == 3, "the twins are not in the room")
    page.evaluate("()=>{for(const[n,at]of[['Notes',[-20,10,.7]],['Notes 2',[25,-12,1.1]]]){const s=room.S.find(s=>s.n===n);[s.y,s.p,s.k]=at;room.place(s);room.remember(s)}}")
    twins = page.evaluate("()=>JSON.parse(JSON.stringify(Halo.spaces.snapshot()))")
    pair = pc.post("workspaces/save", name="Twins", panels=twins["panels"], prefs=twins["prefs"])
    assert pair["ok"], pair
    page.evaluate("()=>{room.select(room.S.findIndex(s=>s.n==='Notes 2'));return room.usePlan('Focus')}")
    assert page.evaluate(outs) == ["Notes 2"], page.evaluate(outs)
    page.evaluate("async()=>{for(const s of [...room.pops.values()])await room.sendBack(s)}")
    assert page.evaluate(outs) == [] and not pc.popouts.at
    go(page, "Spaces")
    space(page, "Twins")
    until(lambda: page.evaluate("room.S.filter(s=>s.pop).map(s=>s.n).sort()") == ["Ableton", "Notes", "Notes 2"], page.evaluate(outs))
    until(lambda: page.evaluate("['Notes','Notes 2'].map(n=>{const s=room.S.find(s=>s.n===n);return [s.y,s.p,s.k]})") == [[-20, 10, .7], [25, -12, 1.1]], "a twin is elsewhere")
    said("two windows of one name come back as two, and Focus keeps the second")
    pc.post("workspaces/delete", id=pair["data"]["id"])
    go(page, "Spaces")
    space(page, "Studio")
    until(lambda: page.evaluate(outs) == ["Ableton"] and page.evaluate(now) == first, "Studio is not as it was")

    go(page, "Spaces")
    space(page, "Reading")
    sees(page, "nothing was moved")
    assert page.evaluate(now) == first
    pc.post("workspaces/activate", id=w["id"])

    # Someone else saves a newer version, with a panel that this page does not know
    extra = dict(id="p1", source=dict(kind="widget"), position=[0, 0, -2])
    saved = pc.post("workspaces/save", id=w["id"], rev=1, name="Studio", panels=[*kept["panels"][:1], extra])
    assert saved["ok"], saved
    go(page, "Spaces")
    button(page, "Change a space").click()
    space(page, "Studio")
    fits(page, "spaces-change")
    button(page, "Save layout here").click()
    sees(page, "was changed on another device")
    fits(page, "spaces-conflict")
    assert pc.post("workspaces/get", id=w["id"])["data"]["rev"] == 2
    button(page, "Replace theirs").click()
    sees(page, "Saved “Studio”")
    after = pc.post("workspaces/get", id=w["id"])["data"]
    kinds = [q["source"]["kind"] for q in after["panels"]]
    assert after["rev"] == 3 and "widget" in kinds and "window" in kinds, after
    # and one that slips in between reading and saving
    page.route("**/halo/v1/workspaces/save", lambda r: (pc.post("workspaces/save", id=w["id"], rev=3, name="Studio"), r.continue_())[1])
    button(page, "Change a space").click()
    space(page, "Studio")
    button(page, "Save layout here").click()
    sees(page, "was changed on another device")
    page.unroute("**/halo/v1/workspaces/save")
    assert pc.post("workspaces/get", id=w["id"])["data"]["rev"] == 4
    button(page, "Keep both").click()
    sees(page, "Saved “Studio 2”")
    assert len(pc.post("workspaces")["data"]["items"]) == 5
    said("a conflict overwrites nothing until it is chosen, and unknown panels stay")
    button(page, "Change a space").click()
    space(page, "Studio 2")
    button(page, "Delete").click()
    button(page, "Tap again to delete").click(delay=20)
    page.wait_for_timeout(100)
    assert len(pc.post("workspaces")["data"]["items"]) == 5         # a double tap by accident
    page.wait_for_timeout(400)
    button(page, "Tap again to delete").click()
    sees(page, "Deleted “Studio 2”")
    assert len(pc.post("workspaces")["data"]["items"]) == 4
    said("deleting takes a second tap")

    # Assistant
    go(page, "Assistant")
    sees(page, "AI helpers are off")
    sees(page, "includes no AI")
    chip = page.locator("#haloHelpers")
    assert not chip.is_visible()

    def signed(words):
        return chip.locator("button").evaluate("b=>b.textContent") == words
    fits(page, "assistant-off")
    button(page, "Allow AI helpers").click()
    sees(page, "Answer on your PC")
    fits(page, "assistant-asking")
    pc.answers.put(False)
    sees(page, "The PC did not say yes")
    assert not pc.srv.halo.assist.enabled
    button(page, "Allow AI helpers").click()
    sees(page, "Answer on your PC")
    pc.answers.put(True)
    sees(page, "No helper has access")
    fits(page, "assistant-on")
    said("AI helpers: a no at the PC keeps them off, a yes allows them")

    button(page, "Add a helper").click()
    assert button(page, "View only").get_attribute("aria-pressed") == "true" and "15 min" in text(page)
    assert button(page, "Give access").get_attribute("aria-disabled") == "true"
    button(page, EVIL).click()
    page.get_by_label("Name of the helper").fill("Reader")
    fits(page, "assistant-grant")
    button(page, "Give access").click()
    sees(page, "Key for Reader")
    grant, key = page.locator(".hp-code code").all_inner_texts()
    fits(page, "assistant-key")
    button(page, "Copy").click()
    sees(page, "Copied")
    assert page.evaluate("navigator.clipboard.readText()") == json.dumps(dict(grant=grant, key=key), separators=(",", ":"))
    assert pc.post("ai/observe", grant=grant, key=key)["ok"]
    assert pc.post("ai/suggest", grant=grant, key=key, text="x")["error"]["code"] == "level"
    button(page, "Done").click()
    sees(page, "Reader | View only")
    page.wait_for_function("!document.documentElement.outerHTML.includes(" + json.dumps(key) + ")")
    assert key not in page.evaluate("JSON.stringify([{...localStorage},{...sessionStorage},Halo.link.state])") and not any(key in t for t in logs)
    assert chip.is_visible() and signed("Reader | View only")
    said("a helper gets one window, and its key is shown once and kept nowhere")

    button(page, "Add a helper").click()
    button(page, "Ableton").click()
    button(page, "Can suggest").click()
    page.get_by_label("Name of the helper").fill("Muse")
    button(page, "Give access").click()
    sees(page, "Key for Muse")
    grant, key = page.locator(".hp-code code").all_inner_texts()
    button(page, "Done").click()
    long = "Try <b onclick=window.hacked=1>this</b>: " + "turn the drums down a little and listen to the voice again. " * 7
    first_idea = pc.post("ai/suggest", grant=grant, key=key, text=long[:480])["data"]["id"]
    pc.post("ai/suggest", grant=grant, key=key, text="A second idea")
    button(page, "2 suggestions").click()
    sees(page, "Try <b onclick")
    fits(page, "assistant-suggestion")
    button(page, "Accept").click()
    sees(page, "A second idea")
    sees(page, "nothing was done")
    button(page, "Dismiss").click()
    sees(page, "No open suggestions")
    states = {s["id"]: s["state"] for s in pc.post("ai")["data"]["suggestions"]}
    assert states.pop(first_idea) == "accepted" and list(states.values()) == ["dismissed"]
    button(page, "Back").click()
    said("suggestions are shown as text, accepted and dismissed")

    def clicker(yes):
        button(page, "Add a helper").click()
        button(page, "Notes").click()
        button(page, "Can click").click()
        page.get_by_label("Name of the helper").fill("Hands")
        button(page, "Give access").click()
        sees(page, "Answer on your PC")
        assert not any(g["level"] == "control" for g in pc.post("ai")["data"]["grants"])
        pc.answers.put(yes)
    clicker(False)
    sees(page, "Nobody said yes at the PC")
    collected, real = [], pc.srv.halo.routes["ai/collect"]
    pc.srv.halo.routes["ai/collect"] = lambda e: (collected.append(1), real(e))[1]
    clicker(True)
    sees(page, "Key for Hands")
    button(page, "Done").click()
    sees(page, "Hands | Can click")
    assert collected == [1] and signed("Hands | Can click +2")
    fits(page, "assistant-three")
    said("clicking needs a yes at the PC, and its key is collected once")

    button(page, "Stop Muse").click()
    until(lambda: "Muse" not in text(page), "Muse stays")
    assert pc.post("ai/observe", grant=grant, key=key)["error"]["code"] == "not_granted"
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    assert chip.is_visible()
    if SHOTS:
        page.screenshot(path=f"{SHOTS}/indicator.png")
    chip.get_by_role("button").click()
    sees(page, "Hands | Can click")
    button(page, "Stop all").click()
    sees(page, "No helper has access")
    until(lambda: not chip.is_visible(), "the sign stays")
    button(page, "Switch off").click()
    sees(page, "AI helpers are off")
    assert not pc.srv.halo.assist.enabled
    said("stop, stop all, switch off, and the sign outside the panel")

    # Time runs out, also when the PC does not say so. This shortens a grant behind its back.
    pc.srv.halo.assist.enabled = True
    pc.srv.halo.assist.grant("Brief", "observe", "w2", "Notes", .05)
    pc.srv.halo.assist._changed()
    sees(page, "Brief | View only")
    until(lambda: "Brief" not in text(page) and not chip.is_visible(), "it stays after its time", 8)
    said("a helper whose time is over is not shown any more")

    # Narrow, and with another clock on the phone
    pc.post("ai/grant", name="Reader", level="observe", window="w2", minutes=10)
    small = visit(pc, (390, 844), ahead=3_600_000)
    for name in ("Music", "Spaces", "Assistant"):
        go(small, name)
        fits(small, "tall-" + name.lower())
    sees(small, "Reader | View only")
    sees(small, "10 min left")
    assert small.locator("#haloHelpers").is_visible()
    go(small, "Music")
    first_time = small.locator(".hp-time").inner_text()
    assert first_time[:2] in ("1:", "2:"), first_time
    said("an upright phone, and one whose clock is an hour ahead")
    small.context.close()

    # Devices
    until(lambda: page.evaluate("Halo.deviceState('pc')?.state") == "live", "no state of the PC")
    assert page.evaluate("[Halo.deviceState('linux').state,Halo.deviceState(0).state,Halo.deviceState(9).state]") == ["offline", "live", "offline"]

    # Refused: a page with an old token
    pc.stop()
    until(lambda: not page.evaluate("Halo.link.live"), "still live", 15)
    pc.start()
    pc.srv.token = "c" * 32
    sees(page, "Reload the page to reconnect", 20)
    fits(page, "assistant-refused")
    go(page, "Spaces")
    sees(page, "Reload the page to reconnect")
    assert button(page, "Save this layout").get_attribute("aria-disabled") == "true" and button(page, "Focus").is_visible()
    said("403 says to reload, and the phone's own layouts still work")
    page.context.close()
    pc.stop()

    # Sound and control not allowed
    with tempfile.TemporaryDirectory() as other:
        pc = PC(other, sound=False, control=False)
        page = visit(pc)
        go(page, "Music")
        sees(page, "Sound was not allowed on this PC")
        fits(page, "music-not-allowed")
        go(page, "Assistant")
        sees(page, "Control was not chosen on this PC")
        assert not button(page, "Allow AI helpers").is_visible()
        page.context.close()
        pc.stop()
    said("parts that were not allowed say so")

    # No PC at all: the room's own demo
    page = browser.new_page(viewport=dict(width=844, height=390))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_content(phone.assemble(phone.ROOM))
    for name in ("Music", "Spaces", "Assistant"):
        go(page, name)
        assert page.locator("#halo article.hp").count() == 0 and page.locator("#halo article button").count()
    assert page.evaluate("Halo.link.demo&&Halo.deviceState('pc')===null") and page.locator("#haloHelpers").count() == 0
    said("without a PC the demo is as it was")
    assert not errors, errors
    browser.close()
print(f"Halo pages: {len(done)} checks passed, {len(made)} views fit. Stand-ins and Chromium only: not an iPhone or Windows pass.")
