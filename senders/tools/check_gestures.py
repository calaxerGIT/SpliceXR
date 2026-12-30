"""The switches for newer gestures. Run from senders with Playwright Chromium (CHROMIUM=path)."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

html = Path("room/index.html").read_text()
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    page = browser.new_context(viewport={"width": 393, "height": 740}).new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/*", lambda r: r.fulfill(content_type="text/html", body=html) if r.request.url == "http://127.0.0.1/" else r.fulfill(status=404))

    def fresh():
        page.goto("http://127.0.0.1/")
        page.evaluate("gesture('testing','Testing','Only for this check');gesture('testing2','Off at first','Only for this check',false)")
        return page.locator("#gestures label", has_text="Testing").locator("input"), page.evaluate("[can('testing'),can('testing2'),can('unknown')]")
    box, now = fresh()
    assert now == [True, False, False], now
    if os.getenv("SHOT"):
        page.locator("#gestureBox").screenshot(path=os.environ["SHOT"])
    box.click()
    assert page.evaluate("can('testing')") is False
    box, now = fresh()
    assert now == [False, False, False] and not box.is_checked(), "not remembered"
    page.evaluate("localStorage.setItem('splice-gestures','{broken')")
    assert fresh()[1] == [True, False, False]
    page.evaluate("localStorage.setItem('splice-gestures','{\"testing\":\"yes\"}')")
    assert fresh()[1] == [True, False, False]
    assert not errors, errors
    browser.close()
print("Gesture switches passed")
