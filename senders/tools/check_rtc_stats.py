"""rtc-stats.js in a real Chromium: its getStats() reaches the health topic, next to what the PC measured itself.

From senders run  python tools/check_rtc_stats.py  (CHROMIUM=path). A simulation on one computer, not a phone."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_video import Rig, browser_page  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from splicesend.halo import Halo  # noqa: E402
from splicesend.store import Store  # noqa: E402

INCLUDE = """if(film)import('/halo/rtc-stats.js').then(()=>SpliceRtcStats.start(()=>film.s?.film&&{pc:film.pc,viewer:film.id,slot:film.s.pop?film.s.slot:film.s===discord?5:S.indexOf(film.s)},{told:x=>window.told=x})).catch(()=>{})"""

with sync_playwright() as pw, tempfile.TemporaryDirectory() as folder:
    rig = Rig([(1280, 720), (1280, 720)])
    rig.srv.speed.sources = [lambda: rig.streams]
    rig.srv.halo = halo = Halo(rig.srv, store=Store(Path(folder) / "halo.json"), catalog=False, media=False)
    browser, page, js = browser_page(pw, rig)
    try:
        js(INCLUDE + ";0")
        js("openOne(0)")
        page.until("!!S[0].film")
        page.until("!!window.told", 12)
        page.wait_for_timeout(5000)
        r = halo.health.read()
        s, v = r["streams"]["0"], r["viewers"][js("film.id")]
        print(json.dumps(dict(stream=s, viewer=v), indent=1))
        assert s["transport"] == v["transport"] == "webrtc" and s["encoder"] and s["hardware"] in (True, False)
        assert None not in [s[k] for k in ("capture_age_ms", "encode_ms", "queue_ms", "rtt_ms", "jitter_ms", "loss", "network_ms")]
        assert v["fps"] > 5 and v["latency_estimate_ms"] > 0
        assert r["streams"]["1"]["transport"] == "jpeg" and not page.errors, page.errors
        js("closeOne()")
        page.wait_for_timeout(1500)
        assert not halo.health.read()["video"]
        print("rtc stats checks passed")
    finally:
        browser.close()
        rig.close()
