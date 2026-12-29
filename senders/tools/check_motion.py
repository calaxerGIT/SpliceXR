"""The Motion button changes the setting, and the page remembers it. Run from senders with Playwright Chromium (CHROMIUM=path)."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

html = Path("room/index.html").read_text().replace(
    "<style>", '<script>window.spliceLive=true;window.spliceApps=true;window.spliceControl="test"</script><style>', 1)
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    page = browser.new_page(viewport={"width": 852, "height": 393}, service_workers="block")
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/*", lambda r: r.fulfill(content_type="text/html", body=html) if r.request.url == "http://127.0.0.1/"
               else r.fulfill(json=[]) if r.request.url.endswith("/apps") else r.fulfill(status=404))
    page.goto("http://127.0.0.1/")
    seen = []
    for _ in range(2):
        page.locator("#apps").click()
        page.locator("#layouts").click()
        tile = page.get_by_label("Motion:", exact=False)
        seen.append(tile.get_attribute("aria-label"))
        tile.click()
        seen.append(tile.get_attribute("aria-label"))
        page.screenshot(path=os.getenv("SHOT", "/tmp/motion.png"))
        page.reload()
    print(seen, errors)
    assert [s.split(".")[0] for s in seen] == ["Motion: Balanced", "Motion: Smooth", "Motion: Smooth", "Motion: Latency"]
    assert not errors
    browser.close()
