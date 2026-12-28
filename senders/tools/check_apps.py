"""Optional browser smoke test. From senders run python tools/check_apps.py with Playwright Chromium installed."""

import os
from playwright.sync_api import sync_playwright
from PIL import Image
import io

preview = io.BytesIO()
Image.new("RGB", (500, 270), "blue").save(preview, "JPEG")
events = []
errors = []
counts = [0] * 7
desktops = [0] * 3
playing = False
red = io.BytesIO()
Image.new("RGB", (500, 270), "red").save(red, "JPEG")


def intercept(route):
    key = route.request.url.split("/")[-1]
    if not key:
        return route.fulfill(
            content_type="text/html",
            body=open("room/index.html")
            .read()
            .replace(
                "<style>",
                '<script>window.spliceLive=true;window.spliceApps=true;window.spliceControl="test"</script><style>',
                1,
            ),
        )
    if key == "preview":
        req = route.request.post_data_json
        i = int(req["id"])
        counts[i] += 1
        # Third application alternates colors, all other cards stay still.
        change = i == 2 and counts[i] % 2 == 0
        tag = "red" if change else "blue"
        if req.get("tag") == tag:
            return route.fulfill(status=204)
        return route.fulfill(
            headers={"ETag": tag},
            content_type="image/jpeg",
            body=(red if change else preview).getvalue(),
        )
    if key in ("0", "1", "2"):
        desktops[int(key)] += 1
        if not playing and "if-none-match" in route.request.headers:
            return route.fulfill(status=304)
        return route.fulfill(
            headers={"Mode": "VIEW", "ETag": '"desktop"'},
            content_type="image/jpeg",
            body=preview.getvalue(),
        )
    if key == "apps":
        return route.fulfill(
            json=[
                dict(title=f"Editor <b>{i}", id=str(i), slot=2, minimized=i == 6)
                for i in range(7)
            ]
        )
    if key in ("focus", "mouse"):
        events.append((key, route.request.post_data_json))
        return route.fulfill(json={"slot": 2})
    route.fulfill(status=404)


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    page = b.new_page(viewport={"width": 844, "height": 390}, has_touch=True)
    page.on("pageerror", lambda e: errors.append(e))
    page.route("**/*", intercept)
    page.set_default_timeout(3500)
    page.add_init_script(
        "document.documentElement; Element.prototype.requestFullscreen=undefined"
    )
    page.goto("http://localhost/")
    page.wait_for_timeout(600)
    page.locator("#go button").nth(1).tap()
    page.wait_for_timeout(600)
    page.touchscreen.tap(425, 185)
    page.wait_for_selector("#cards .pick")
    assert page.locator("#cards .pick").count() == 6
    page.wait_for_timeout(500)
    assert (
        page.locator("#cards canvas").first.evaluate(
            "c=>c.getContext('2d').getImageData(200,120,1,1).data[2]"
        )
        > 200
    )
    page.locator("#cards .pin").first.tap()
    page.wait_for_timeout(3700)
    print("Polls per card", counts)
    assert counts[0] > counts[1] * 2 and counts[2] > counts[1] * 2, counts
    assert min(counts[3:6]) >= 3 and counts[6] == 0, counts
    page.tap("#nextApps")
    page.tap("#cards .pick")
    page.wait_for_selector("#appTree", state="hidden")
    assert page.locator("#now").text_content() == "PC 3"
    page.tap("#lock")
    page.tap("#apps")
    page.wait_for_selector("#cards .pick")
    page.tap("#desktop")
    assert events == [("focus", {"id": "6"})], events
    page.touchscreen.tap(400, 200)
    page.wait_for_timeout(400)
    assert not errors, errors
    assert events[-1][0] == "mouse" and events[-1][1]["slot"] == 2
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(500)
    page.tap("#apps")
    page.wait_for_selector("#cards .pick")
    page.tap("#monitors")
    page.wait_for_timeout(1500)
    before = counts.copy()
    baseline = desktops.copy()
    page.wait_for_timeout(1600)
    idle = [n - k for n, k in zip(desktops, baseline)]
    assert counts == before and all(n > 0 for n in idle), (before, counts, idle)
    playing = True
    baseline = desktops.copy()
    page.wait_for_timeout(1600)
    active = [n - k for n, k in zip(desktops, baseline)]
    print("Desktop polls over 1.6s idle vs changing", idle, active)
    assert max(active) > max(idle) * 2 and counts == before
    assert len(events) == 2 and not errors, (events, errors)
    b.close()
    print("Window picker passed in landscape and portrait")
