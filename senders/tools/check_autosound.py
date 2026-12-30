"""PC sound on by default: it starts at the first real tap, and only the owner's own off is remembered. The real page in
Chromium with sound allowed only from a gesture, and a made-up /sound. From senders, with Playwright (CHROMIUM=path)."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

# /sound is answered in the page: a request that stays open until the page drops it, or a refusal.
FAKE = """window.ASKED=0;window.OPEN=0;window.MOST=0;window.REFUSE=false;window.STUCK=false;window.BROKEN=false
Object.defineProperty(navigator,'audioSession',{value:{type:'auto'}})
const A=AudioContext;window.AudioContext=class extends A{constructor(...a){super(...a);window.EARS=this}
 get state(){return STUCK?'suspended':super.state} resume(){return STUCK?new Promise(()=>{}):super.resume()}}
const add=AudioWorklet.prototype.addModule;AudioWorklet.prototype.addModule=function(...a){return BROKEN?Promise.reject(Error('no')):add.apply(this,a)}
const real=fetch;window.fetch=(url,o)=>{if(url!=='/sound')return real(url,o)
 ASKED++;if(REFUSE)return Promise.resolve(new Response('{"why":"This PC has no sound device."}',{status:409}))
 MOST=Math.max(MOST,++OPEN);let beat
 return Promise.resolve(new Response(new ReadableStream({start(c){beat=setInterval(()=>c.enqueue(new Uint8Array(8)),100)
  o.signal.addEventListener('abort',()=>{clearInterval(beat);OPEN--;c.error(Error('gone'))})}})))}"""
STATE = """()=>({on:[soundb,listen].map(b=>b.getAttribute('aria-pressed')==='true'),asked:ASKED,open:OPEN,most:MOST,
 type:navigator.audioSession.type,kept:localStorage.getItem('splice-sound'),tip:!tip.hidden&&/sound/i.test(tip.textContent),note:soundNote.textContent})"""
source = Path("room/index.html").read_text(encoding="utf-8")


def made(extra):
    return source.replace("<style>", f"<script>window.spliceControl='s';{extra}</script><style>", 1)


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"), args=["--autoplay-policy=user-gesture-required"])

    def phone(extra="window.spliceSound=true;window.spliceApps=true"):
        page = browser.new_context(viewport={"width": 852, "height": 393}, has_touch=True, service_workers="block").new_page()
        page.errors, html = [], made(extra)
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.add_init_script(FAKE)
        page.route("**/*", lambda r: r.fulfill(content_type="text/html", body=html) if r.request.url == "http://127.0.0.1/"
                   else r.fulfill(json={}) if r.request.url.endswith("/mouse") else r.fulfill(status=404))
        page.goto("http://127.0.0.1/")
        page.wait_for_timeout(300)
        return page

    def tap(page, what=None, ms=400):
        if what in ("#soundb", "#hideall") and not page.locator(what).is_visible():
            page.evaluate("apps.click()")  # opens the shortcuts row without a tap, as a pinch does
            if page.locator("#halo").is_visible():
                page.locator("#halo").get_by_role("button", name="Shortcuts", exact=True).evaluate("b => b.click()")  # not a tap either
            page.wait_for_timeout(300)
        page.locator(what).tap() if what else page.touchscreen.tap(150, 20)
        page.wait_for_timeout(ms)

    def see(page, name, **want):
        got = page.evaluate(STATE)
        print(name, {k: got[k] for k in want})
        assert all(got[k] == v for k, v in want.items()), (name, got, want)
        assert not page.errors, page.errors
        return got

    on = dict(on=[True, True], open=1, most=1, type="playback", tip=False)
    off = dict(on=[False, False], open=0, tip=False)

    g = phone()
    see(g, "before any tap", **off, asked=0, kept=None)
    g.evaluate("STUCK=true;soundb.click()")  # a pinch: an untrusted click, which an iPhone gives no sound
    g.wait_for_timeout(1800)
    see(g, "a pinch before any tap says nothing", **off, asked=0)
    assert "real tap" not in g.evaluate("soundNote.textContent")
    g.evaluate("STUCK=false;localStorage.removeItem('splice-sound')")
    tap(g)
    see(g, "first tap anywhere", **on, asked=1, kept=None)
    for _ in range(3):
        tap(g, ms=60)
    see(g, "more taps", **on, asked=1)
    g.evaluate("EARS.suspend()")  # as a call does
    tap(g)
    see(g, "after an interruption", **on, asked=1)
    assert g.evaluate("EARS.state") == "running"
    # Hide everything is not a choice
    tap(g, "#hideall")
    see(g, "hidden", **off, asked=1, kept=None)
    tap(g, "#unshade")
    see(g, "shown again", **on, asked=2, kept=None)
    g.evaluate("setShade(true)")
    g.reload()
    g.wait_for_timeout(300)
    see(g, "reloaded while hidden", **off, asked=0)
    tap(g, "#unshade")
    see(g, "shown after the reload", **on, asked=1)

    for button in ("#soundb", "#listen"):
        g = phone()
        tap(g, button)
        see(g, f"first tap on {button}", **on, asked=1, kept="on")
        tap(g, button)
        see(g, f"off with {button}", **off, asked=1, kept="off")
        g.reload()
        g.wait_for_timeout(300)
        tap(g)
        tap(g)
        see(g, "stays off after a reload", **off, asked=0, kept="off")
        tap(g, button)
        see(g, "on again", **on, asked=1, kept="on")
        g.reload()
        g.wait_for_timeout(300)
        tap(g)
        see(g, "and after a reload", **on, asked=1)

    g = phone()
    g.evaluate("REFUSE=true")
    for _ in range(8):
        tap(g, ms=30)
    g.wait_for_timeout(200)
    got = see(g, "refused by the PC", tip=False, kept=None, note="This PC has no sound device.")
    assert got["asked"] <= 2, got  # the one request and its own slow retry, not one a tap

    g = phone()
    g.evaluate("STUCK=true")
    for _ in range(5):
        tap(g, ms=50)
    see(g, "while a start waits", **off, asked=0)
    g.wait_for_timeout(1800)
    see(g, "failed start is quiet", **off, asked=0, type="ambient", kept=None)
    g.evaluate("STUCK=false")
    tap(g)
    see(g, "a later tap succeeds", **on, asked=1)
    g = phone()
    g.evaluate("BROKEN=true")  # the sound code does not load
    tap(g)
    see(g, "failed to load", **off, asked=0, type="ambient", kept=None)
    g.evaluate("BROKEN=false")
    tap(g)
    see(g, "and then loads", **on, asked=1)

    g = phone()
    g.evaluate("STUCK=true")
    tap(g, ms=50)
    g.evaluate("STUCK=false")
    tap(g, "#listen", 1800)
    see(g, "the button while a start waits means on", **on, asked=1, kept="on")

    g = phone("window.spliceSound=false;window.spliceApps=true")
    tap(g)
    tap(g)
    see(g, "no spliceSound", asked=0, on=[False, False])
    g = phone("window.spliceSound=true;window.spliceWatch=true")
    tap(g)
    tap(g)
    see(g, "friends view", asked=0, on=[False, False])
    browser.close()
print("PC sound by default passed")
