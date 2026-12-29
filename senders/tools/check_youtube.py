"""Works the video page with simulated hands and fingers: the real page and PC routes, a stand-in for Google and a
stand-in for YouTube's player, both with invented data. Run from senders with Playwright Chromium (CHROMIUM=path).
SHOTS=folder keeps pictures of every page."""
import io
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import Mock

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

sys.path[:0] = ["tests", "../sim", "."]
import phone  # noqa: E402
from fake_google import CLIENT, REFRESH, SECRET, Google, Lock  # noqa: E402
from server import Desk  # noqa: E402
from splicesend import youtube  # noqa: E402

SHOTS = os.getenv("SHOTS")
# Hands at places on the page. A list of [x, y, closed], or [x, y, 'little'] for the thumb on the pinky.
DRIVER = """
window.T={get on(){return !!video},get at(){return solo?S[cur].n:'room'},get full(){return full},solo:i=>{S[i].live=S[i].g.canvas;openOne(i)},rests:()=>S.every(s=>s.rest),
 hands(on=true){handed=2;active=on;facing='user';reachMargin=0;Object.defineProperties($('cam'),{videoWidth:{get:()=>room.clientWidth},videoHeight:{get:()=>room.clientHeight}})},
 step(n,...hs){for(let i=0;i<n;i++)readHands(hs.map(([x,y,c])=>{const W=room.clientWidth,H=room.clientHeight,m=Array.from({length:21},()=>({x:1-x/W,y:y/H,z:0}))
  const u=(i,dx,dy)=>{m[i].x-=dx/W;m[i].y+=dy/H};u(0,0,60);u(5,-34,0);u(17,34,0);const g=c===true?4:32;u(4,-g,0);u(8,g,0)
  if(c==='little'){u(20,-32,0);u(8,0,-90);u(12,0,-90)}else u(20,40,60)
  return m}),T.t+=33)},t:1000,
 tap(x,y){T.step(12,[x,y]);T.step(4,[x,y,true]);T.step(3,[x,y])}}
"""
# YouTube's player, as far as the page uses it. It refuses sound until something was really tapped, as phones do.
PLAYER = """
window.YT={Player:function(id,o){
 const v=o.playerVars,f=document.createElement('iframe'),p=this;let s=-1,at=v.start||0,muted=!!v.mute,refused=false;window.stub=this
 f.allow='autoplay';f.src='https://www.youtube.com/embed/'+o.videoId+'?origin='+encodeURIComponent(v.origin);document.getElementById(id).replaceWith(f)
 p.log=[];p.vars=v;p.strict=!!window.STRICT
 const set=n=>{s=n;o.events.onStateChange({data:n})},go=()=>{if(!muted&&p.strict&&!navigator.userActivation.hasBeenActive){set(-1);o.events.onAutoplayBlocked({});return}set(1)}
 setInterval(()=>{if(s===1){at+=.25;if(at>=600){at=600;set(0)}}},250)
 Object.assign(p,{playVideo(){p.log.push('play');go()},pauseVideo(){p.log.push('pause');set(2)},mute(){p.log.push('mute');muted=true},unMute(){p.log.push('unmute');muted=false},
  isMuted:()=>muted,getPlayerState:()=>s,getCurrentTime:()=>at,getDuration:()=>600,seekTo(t){p.log.push('seek');at=t},
  loadVideoById(a){p.log.push('load '+a.videoId);p.id=a.videoId;at=a.startSeconds;go()},fail:n=>o.events.onError({data:n})})
 p.id=o.videoId;setTimeout(()=>{o.events.onReady({target:p});go()},60)}};onYouTubeIframeAPIReady()
"""


def png(size, color, text=""):
    im = Image.new("RGB", size, color)
    ImageDraw.Draw(im).text((8, 8), text, fill="white")
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


google, folder = Google(), tempfile.TemporaryDirectory()
home = Path(folder.name)
(home / "Downloads").mkdir()
srv = phone.phone_server(Desk(), "me@example.com", 0)
srv.origin = f"http://127.0.0.1:{srv.server_port}"
srv.mouse, srv.apps, srv.icons, srv.launcher = Mock(admin=False), Mock(boost={}), Mock(), Mock()
srv.apps.listing.return_value = []
srv.icons.get.side_effect = lambda n: png((64, 64), "gray") if n == "youtube" else None
srv.youtube = youtube.YouTube(home, Lock(), downloads=lambda: home / "Downloads")
other = phone.player_server("me@example.com", srv.origin, 0)
there = f"http://127.0.0.1:{other.server_port}"
srv.player_address = lambda: there
for s in (srv, other):
    threading.Thread(target=s.serve_forever, args=(.05,), daemon=True).start()
frames, embeds, errors, outside = [], [], [], []


def web(route):
    url = route.request.url
    if url == srv.origin + "/":
        r = route.fetch()
        return route.fulfill(response=r, body=r.text().replace("function watch(now){", DRIVER + "\nfunction watch(now){", 1))
    if url.startswith(srv.origin + "/frame/"):
        frames.append(time.monotonic())
        return route.fulfill(status=200, headers={"Mode": "VIEW", "ETag": '"x"'}, content_type="image/png", body=desktop)
    if url.startswith((srv.origin, there)):
        return route.continue_()
    if url == "https://www.youtube.com/iframe_api":
        return route.fulfill(content_type="text/javascript", body=PLAYER)
    if url.startswith("https://www.youtube.com/embed/"):
        embeds.append((url, route.request.headers.get("referer")))
        return route.fulfill(content_type="text/html", body="<body style='margin:0;background:#26a;color:#fff;font:20px sans-serif;display:grid;place-content:center;height:100vh'>Stand-in for YouTube's player")
    if url.startswith("https://i.ytimg.com/"):
        return route.fulfill(content_type="image/png", body=png((320, 180), "#573", "Invented picture"))
    outside.append(url)
    return route.abort()


desktop = png((640, 360), "#234")


def shot(name):
    if SHOTS:
        page.wait_for_timeout(250)
        page.screenshot(path=f"{SHOTS}/{name}.png")


def middle(name):
    b = page.locator("#yt").get_by_role("button", name=name, exact=True).first.bounding_box()
    return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2


def pinch(name, dx=0, dy=0):
    x, y = middle(name)
    page.evaluate("([x,y])=>T.tap(x,y)", [x + dx, y + dy])


def text():
    return page.locator("#yt").inner_text()


def see(what):
    try:
        page.wait_for_function("t=>document.querySelector('#yt')?.innerText.includes(t)", arg=what, timeout=6000)
    except Exception:
        raise AssertionError(f"no {what!r} in {text()!r}") from None


def open_app():
    page.locator("#apps").click()
    page.get_by_label("Videos, played on this phone").click()
    page.wait_for_selector("#yt .view")


def inner():
    return next(f for f in page.frames if f.url.startswith(there))


def stub(js):
    return inner().evaluate("()=>" + js)


def layout(name, least=80, player=None):
    """Nothing sticks out or overlaps, the targets are big, and nothing is in front of the player."""
    r = page.evaluate("""()=>{const r=n=>{const b=n.getBoundingClientRect();return[b.left,b.top,b.right,b.bottom]},V=[0,0,innerWidth,innerHeight]
     const all=[...document.querySelectorAll('#yt button,#yt .link,#yt .bar')].filter(n=>n.getBoundingClientRect().width).map(n=>({n:n.className+' '+n.textContent.slice(0,24),r:r(n),cut:n.scrollWidth>n.clientWidth+1||!n.classList.contains('card')&&n.scrollHeight>n.clientHeight+1}))
     const h=document.querySelector('#ytplay'),p=h&&!h.hidden?r(h):null,at=p&&[[.02,.03],[.5,.5],[.98,.97]].map(([x,y])=>document.elementFromPoint(p[0]+(p[2]-p[0])*x,p[1]+(p[3]-p[1])*y)?.closest('#ytplay')!==null)
     return{all,p,at,V,z:p&&[getComputedStyle(h).zIndex,getComputedStyle(document.querySelector('#hands')).zIndex]}}""")
    boxes = r["all"] + ([{"n": "player", "r": r["p"], "cut": False}] if r["p"] else [])
    for i, a in enumerate(boxes):
        x, y, X, Y = a["r"]
        assert x >= 0 and y >= 0 and X <= r["V"][2] + .5 and Y <= r["V"][3] + .5, (name, "outside", a)
        assert not a["cut"], (name, "text does not fit", a)
        for b in boxes[i + 1:]:
            u, v, U, V = b["r"]
            assert min(X, U) - max(x, u) < 1 or min(Y, V) - max(y, v) < 1, (name, "overlap", a, b)
        if a["n"] != "player" and not a["n"].startswith("bar") and "Close" not in a["n"]:
            assert X - x >= least and Y - y >= least, (name, "small", a, X - x, Y - y)
    if r["p"]:
        w, h = r["p"][2] - r["p"][0], r["p"][3] - r["p"][1]
        assert all(r["at"]) and int(r["z"][0]) > int(r["z"][1]), (name, r)
        assert w >= player[0] and h >= player[1], (name, "player", w, h)
        print(f"{name}: player {w:.0f} x {h:.0f}")


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"),
                                args=["--disable-features=LocalNetworkAccessChecks"])      # the page is changed on its way here, so Chrome does not know where it is from

    def fresh(w=852, h=393, insets=None, script=""):
        c = browser.new_context(viewport={"width": w, "height": h}, has_touch=True, service_workers="block",
                                extra_http_headers={"Tailscale-User-Login": "me@example.com"})
        new = c.new_page()
        new.on("pageerror", lambda e: errors.append(str(e)))
        new.on("console", lambda m: print("console", m.text) if os.getenv("TALK") else None)
        new.on("console", lambda m: errors.append(m.text) if "Content Security" in m.text or "Refused" in m.text else None)
        new.add_init_script(script + ";delete window.SpeechRecognition;window.webkitSpeechRecognition=class{start(){window.ear=this}abort(){}}")
        new.route("**/*", web)
        if insets:
            c.new_cdp_session(new).send("Emulation.setSafeAreaInsetsOverride", {"insets": insets})
        new.goto(srv.origin + "/")
        return new

    page = fresh(script="if(location.port==='%d')window.STRICT=true" % other.server_port)
    # Two different shortcuts. YouTube still starts on the PC.
    page.locator("#apps").click()
    page.wait_for_selector("#cards .pick")
    page.wait_for_selector("#cards .own img")
    shot("shortcuts")
    page.get_by_label("YouTube, closed, tap to open it on your PC").click()
    page.wait_for_timeout(200)
    srv.launcher.request.assert_called_once()
    assert srv.launcher.request.call_args.args[0] == "youtube"
    page.locator("#apps").click()
    # Not set up: links still play.
    page.wait_for_timeout(400)
    assert frames
    open_app()
    see("Sign-in is not set up yet")
    assert page.evaluate("T.rests()")
    page.wait_for_timeout(300)
    frames.clear()
    page.wait_for_timeout(1500)
    assert not frames, "the PC's pictures should rest"
    layout("not set up")
    shot("not-set-up")
    page.evaluate("T.hands()")
    pinch("Play a link")
    see("Play a YouTube link")
    box = page.locator("#yt input")
    box.fill("https://evil.example/watch?v=aaaaaaaaaaa")
    pinch("Play")
    see("not a link to a YouTube video")
    shot("link")
    layout("link")
    box.fill("https://youtu.be/pasted00001?t=30")
    page.wait_for_timeout(50)
    box.press("Enter")
    page.wait_for_function("document.querySelector('#yt .main')?.textContent==='Pause'", timeout=8000)
    assert embeds == [(embeds[0][0], there + "/")] and "/embed/pasted00001" in embeds[0][0], embeds     # with a Referer
    assert stub("stub.vars").items() >= {"mute": 1, "playsinline": 1, "start": 30, "origin": there}.items()
    assert stub("{try{return parent.spliceControl||'nothing'}catch(e){return e.name}}") == "SecurityError"
    layout("watch 852x393", player=(480, 270))
    shot("watch")
    # Sound: a tracked hand is told to use a finger, a real tap works, and from then on hands may do it.
    pinch("Tap once for sound")
    see("Use a finger")
    assert stub("stub.isMuted()")
    page.touchscreen.tap(*middle("Tap once for sound"))
    see("Mute")
    assert not stub("stub.isMuted()")
    page.wait_for_timeout(700)
    pinch("Mute")
    see("Unmute")
    pinch("Unmute")
    page.wait_for_function("[...document.querySelectorAll('#yt button')].some(b=>b.textContent==='Mute')")
    # Play and pause, the nearest button, and jumps.
    x, y = middle("Pause")
    page.evaluate("([x,y])=>T.step(8,[x,y])", [x, y])
    assert page.locator("#yt .aim").inner_text() == "Pause"
    pinch("Pause", dy=-45)      # just past its edge
    see("Play")
    assert stub("stub.getPlayerState()") == 2
    was = stub("stub.getCurrentTime()")
    pinch("Skip 10 s")
    page.wait_for_timeout(100)
    assert abs(stub("stub.getCurrentTime()") - was - 10) < .3
    pinch("Back 10 s")
    page.wait_for_timeout(100)
    assert abs(stub("stub.getCurrentTime()") - was) < .6
    # The timeline follows a held pinch, and jumps only once it is let go.
    t = page.locator("#yt .track").bounding_box()
    at = lambda f: t["x"] + t["width"] * f  # noqa: E731
    ty = t["y"] + 6
    jumps = stub("stub.log.filter(l=>l==='seek').length")
    page.evaluate("([a,b,c,y])=>{T.step(12,[a,y]);T.step(3,[a,y,true]);for(let i=0;i<=12;i++)T.step(1,[a+(b-a)*i/12,y,true]);T.step(8,[b,y,true])}", [at(.1), at(.75), 0, ty])
    assert stub("stub.log.filter(l=>l==='seek').length") == jumps
    shot("scrubbing")
    page.evaluate("([b,y])=>T.step(3,[b,y])", [at(.75), ty])
    page.wait_for_timeout(100)
    assert abs(stub("stub.getCurrentTime()") - 450) < 15, stub("stub.getCurrentTime()")
    # The hand is behind the player. Over it, the nearest button is lit.
    page.evaluate("T.step(12,[270,150])")
    shot("hand-over-player")
    assert page.locator("#yt .aim").count() == 1
    # A pinch that was closed before, or in one picture only, does nothing.
    log = len(stub("stub.log"))
    px, py = middle("Play")
    page.evaluate("([x,y])=>{T.step(12,[x,y]);T.step(1,[x,y,true]);T.step(3,[x,y]);T.step(1);T.t+=900;T.step(1);T.step(8,[x,y,true]);T.step(3,[x,y])}", [px, py])
    page.wait_for_timeout(100)
    assert len(stub("stub.log")) == log
    # Right after another page comes up, a pinch does not press what happens to be there.
    page.evaluate("([x,y,a,b])=>{T.tap(x,y);T.step(2,[a,b]);T.step(4,[a,b,true]);T.step(3,[a,b])}", [*middle("Videos"), 100, 60])
    see("Back to video")
    layout("browse, not set up")
    # Out of sight, nothing plays.
    pinch("Back to video")
    page.wait_for_function("document.querySelector('#yt .main')?.textContent==='Pause'")
    pinch("Videos")
    page.wait_for_timeout(200)
    assert stub("stub.getPlayerState()") == 2 and page.locator("#ytplay").is_hidden()
    # A video that YouTube does not let others show.
    pinch("Back to video")
    stub("stub.fail(150)")
    see("only be watched on YouTube itself")
    assert page.locator("#yt .trouble a").get_attribute("href") == "https://www.youtube.com/watch?v=pasted00001"
    layout("trouble", least=30, player=(480, 270))
    shot("trouble")
    # Closing with the visible button brings everything back.
    pinch("Close")
    assert not page.evaluate("T.on") and page.locator("#yt,#ytplay").count() == 0 and not page.evaluate("T.full")
    frames.clear()
    page.wait_for_timeout(700)
    assert frames, "the PC's pictures should be back"

    # Google's file, from Downloads on the PC.
    open_app()
    pinch("Set up sign-in")
    see("press the button")
    layout("file")
    shot("file")
    pinch("Use the file in Downloads")
    see("There is no Google file in Downloads")
    layout("no file")
    (home / "Downloads" / "client_secret_1.json").write_text(json.dumps({"installed": {"client_id": CLIENT, "client_secret": SECRET}}))
    page.evaluate("T.t+=400")
    pinch("Use the file in Downloads")
    see("Found. Now get a code.")
    see("Get a code")
    assert not list((home / "Downloads").iterdir()) and (home / "client_secret.json").exists()
    page.keyboard.press("Escape")
    # Signing in, by hand.
    google.poll = [(428, {"error": "authorization_pending"})] * 100000
    page.evaluate("T.solo(1)")       # from an opened screen, which should come back afterwards
    open_app()
    see("Sign in to see")
    pinch("Sign in")
    see("Never type your password here")
    layout("account")
    shot("account")
    pinch("Get a code")
    see("ABCD-EFGH")
    layout("code")
    shot("code")
    b = page.locator("#yt .link").bounding_box()
    page.evaluate("([x,y])=>{T.t+=400;T.tap(x,y)}", [b["x"] + 40, b["y"] + 40])
    see("Use a finger")         # a tracked hand cannot open a page
    assert page.locator("#yt .link").get_attribute("href") == "https://www.google.com/device"
    google.poll = []
    see("From your subscriptions")
    see("1 of 2")
    layout("browse")
    page.wait_for_timeout(300)
    shot("browse")
    # The next six, by sliding a held pinch. The card under it is not opened.
    page.evaluate("()=>{T.step(12,[600,120]);T.step(3,[600,120,true]);for(let i=0;i<12;i++)T.step(1,[600-i*14,120,true]);T.step(3,[440,120])}")
    see("2 of 2")
    pinch("Saved")
    see("Evening list")
    shot("saved")
    page.evaluate("([x,y])=>{T.t+=400;T.tap(x,y)}", list(middle("Evening list 7 videos")))
    see("Evening list")
    see("Video 0 of channel 1")
    # Searching: by voice where there is one, by keyboard, and again from the recent ones.
    pinch("Search")
    see("Pinch and speak")
    layout("search", least=70)
    pinch("Pinch and speak")
    see("Listening")
    page.evaluate("ear.onresult({results:[[{transcript:'night <b>drive</b>'}]]})")
    see("Results for \u201cnight <b>drive</b>\u201d")
    see("Tom & <b>night <b>drive</b></b> 0")
    assert page.locator("#yt b").count() == 0
    layout("results")
    shot("results")
    pinch("Search")
    see("night <b>drive</b>")
    shot("search")
    page.evaluate("T.t+=400")
    pinch("Pinch and speak")
    page.evaluate("ear.onerror({error:'not-allowed'})")
    see("Tap it with a finger")
    pinch("Keyboard")
    page.locator("#yt input").fill("slow train")
    shot("typing")
    page.locator("#yt input").press("Enter")
    see("slow train")
    assert [q["q"] for n, q in google.asked if n == "search"] == ["night <b>drive</b>", "slow train"]
    # A clap closes it, and the screen that was open is back.
    page.evaluate("()=>{T.step(4,[200,200],[650,200]);for(let i=1;i<10;i++)T.step(1,[200+i*24,200,i===4],[650-i*24,200])}")
    assert not page.evaluate("T.on") and page.evaluate("T.at") == "PC 2", page.evaluate("T.at")
    # Thumb to pinky closes it too. The sign-in has run out: say so, and offer it again.
    google.refresh = [(400, {"error": "invalid_grant"})]
    srv.youtube._access = None
    srv.youtube._kept.clear()
    page.locator("#apps").click()       # and opened by hand this time
    b = page.get_by_label("Videos, played on this phone").bounding_box()
    page.evaluate("([x,y])=>{T.t+=400;T.tap(x,y)}", [b["x"] + 20, b["y"] + 20])
    see("Google ends it after 7 days")
    see("Sign in again")
    layout("ran out")
    shot("ran-out")
    page.evaluate("()=>{T.step(8,[400,200]);T.step(8,[400,200,'little'])}")
    assert not page.evaluate("T.on")
    # Signing out takes two presses, and tells Google.
    srv.youtube._store(REFRESH, CLIENT)
    open_app()
    see("1 of 2")
    pinch("Account")
    see("You are signed in")
    shot("signed-in")
    pinch("Sign out")
    see("Press again")
    page.evaluate("T.t+=400")
    pinch("Press again to sign out")
    see("Get a code")
    assert google.asked[-1] == ("revoke", {"token": REFRESH}) and srv.youtube.state()["state"] == "out"
    page.context.close()

    # Other sizes: a notch, Safari with its bars, and upright.
    srv.youtube._store(REFRESH, CLIENT)
    notch = {"left": 59, "leftMax": 59, "right": 59, "rightMax": 59, "bottom": 21, "bottomMax": 21}
    for name, w, h, insets, size in (("notch", 852, 393, notch, (478, 268)), ("safari", 734, 331, None, (478, 268)), ("upright", 393, 852, None, (369, 200)),
                                     ("upright-safari", 393, 660, None, (369, 200))):
        page = fresh(w, h, insets)
        if name.startswith("upright"):
            page.wait_for_timeout(200)
        open_app()
        see("1 of 2")
        page.wait_for_timeout(300)
        least = 78 if name == "safari" else 80
        layout(name + " browse", least)
        shot(name + "-browse")
        page.locator("#yt .card").first.click()
        page.wait_for_function("document.querySelector('#yt .main')?.textContent==='Pause'")
        layout(name + " watch", least, size)
        shot(name + "-watch")
        for view in ("Videos", "Search"):
            page.locator("#yt").get_by_role("button", name=view, exact=True).click()
            page.wait_for_timeout(200)      # for some milliseconds Chrome still sends a click to the frame that was just hidden
        layout(name + " search", 70)
        shot(name + "-search")
        page.locator("#yt").get_by_role("button", name="Videos", exact=True).click()
        page.locator("#yt").get_by_role("button", name="Account", exact=True).click()
        see("You are signed in")
        layout(name + " account", least)
        shot(name + "-account")
        page.context.close()

    # No player address, for example when its Tailscale link did not start.
    srv.player_address = lambda: None
    page = fresh()
    open_app()
    page.locator("#yt .card").first.click()
    see("not running on the PC")
    page.keyboard.press("Escape")
    assert not page.evaluate("T.on")
    browser.close()
assert not errors, errors
assert not outside, outside
google.close()
folder.cleanup()
print("Shortcuts, links, sound, hands, timeline, sign-in, lists, search, closing and five sizes passed (simulated)")
