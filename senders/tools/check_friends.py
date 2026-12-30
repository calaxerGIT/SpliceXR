"""The Show friends button. Run from senders with Playwright Chromium (CHROMIUM=path)."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright


def tray(page):
    """The chevron opens or closes Halo. Its Shortcuts button leads on to the row of programs."""
    page.locator("#apps").click()
    if page.locator("#halo").is_visible():
        page.locator("#halo").get_by_role("button", name="Shortcuts", exact=True).click()


html = Path("room/index.html").read_text().replace("<style>", "<script>window.spliceApps=window.spliceFriends=true;window.spliceControl='t'</script><style>", 1)
asked, answer = [], [200, {"new": True}]


def reply(r):
    url = r.request.url
    if url == "http://127.0.0.1/":
        return r.fulfill(content_type="text/html", body=html)
    if url.endswith("/friends"):
        asked.append((r.request.post_data_json, r.request.headers.get("x-splice-control")))
        return r.fulfill(status=answer[0], json=answer[1])
    return r.fulfill(json=[]) if url.endswith(("/apps", "/popouts")) else r.fulfill(status=404)


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    page = browser.new_context(viewport={"width": 393, "height": 740}, has_touch=True).new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/*", reply)
    page.goto("http://127.0.0.1/")
    for status, body, want in ((200, {"new": True}, "Open on your PC."), (200, {"new": False}, "Already open"), (409, {"why": "No luck."}, "No luck.")):
        answer[:] = status, body
        if page.locator("#appTree").is_hidden():
            tray(page)
        page.wait_for_timeout(500)
        if page.locator("#layouts").is_visible():
            page.locator("#layouts").tap()
        page.locator(".pick", has_text="Show friends").tap()
        page.wait_for_timeout(500)
        said = page.evaluate("[tip.textContent,appNote.textContent]")
        assert any(want in t for t in said), (want, said)
    assert asked == [({"open": True}, "t")] * 3 and not errors, (asked, errors)
    browser.close()
print("Show friends passed")
