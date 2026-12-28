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
boosted = []
minimized = False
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
        # First and third applications alternate colors, all other cards stay still.
        change = i in (0, 2) and counts[i] % 2 == 0
        tag = "red" if change else "blue"
        if req.get("tag") == tag:
            return route.fulfill(status=204)
        return route.fulfill(
            headers={"ETag": tag},
            content_type="image/jpeg",
            body=(red if change else preview).getvalue(),
        )
    if key in ("0", "1", "2"):
        if "x-splice-pin" in route.request.headers:
            boosted.append(int(key))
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
                dict(
                    id=str(i),
                    title="Editor <b>1",
                    slot=2,
                    group=group,
                    browser=group in ("youtube", "browser"),
                    minimized=i == 1,
                    bounds=[0.2, 0.2, 0.8, 0.8],
                )
                for i, group in enumerate(
                    ("youtube", "discord", "ableton", "browser", "explorer", None)
                )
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
    page.tap("#apps")
    page.wait_for_selector("#cards .pick")
    assert page.locator("#cards span").all_text_contents() == [
        "YouTube",
        "Discord",
        "Ableton",
        "Browser",
        "File Explorer",
    ]
    assert page.locator("#cards canvas").count() == 0
    page.tap("#moreApps")
    page.locator(".pin").last.tap()
    page.tap("#moreApps")
    assert page.locator("#cards span").last.text_content() == "Editor <b>1"
    page.locator(".pin").first.tap()
    page.tap("#apps")
    page.wait_for_timeout(650)
    assert boosted and set(boosted) == {2}
    page.tap("#apps")
    page.locator(".pick").nth(1).tap()
    page.wait_for_selector("#appTree", state="hidden")
    assert page.locator("#now").text_content() == "PC 3"
    page.wait_for_timeout(500)
    page.touchscreen.tap(400, 190)
    page.wait_for_timeout(500)
    assert page.locator("#appTree").is_hidden()
    page.touchscreen.tap(400, 190)
    page.wait_for_timeout(450)
    page.tap("#lock")
    page.tap("#apps")
    page.wait_for_selector("#cards .pick")
    baseline = desktops[2]
    page.wait_for_timeout(500)
    assert desktops[2] > baseline
    page.tap("#apps")
    assert events == [("focus", {"id": "1"})], events
    page.touchscreen.tap(400, 200)
    page.wait_for_timeout(400)
    assert events[-1][0] == "mouse" and events[-1][1]["slot"] == 2
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(500)
    page.tap("#apps")
    page.wait_for_selector("#cards .pick")
    page.locator(".pick").last.tap()
    page.wait_for_selector("#appTree", state="hidden")
    assert events[-1] == ("focus", {"id": "5"})
    assert not any(counts) and not errors, (counts, errors)
    print(
        "Shortcuts, live desktop, pins, locked mouse, rotation and zero preview requests passed"
    )
    b.close()
