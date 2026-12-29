"""Check phone settings navigation with synthetic screens."""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

markup = (Path(__file__).resolve().parents[1] / "room/index.html").read_text(encoding="utf-8")
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    for width, height in [(390, 844), (844, 390), (320, 568), (667, 375)]:
        page = browser.new_page(viewport={"width": width, "height": height}, has_touch=True)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_content(markup)
        assert page.locator("#settingsNav button:visible").count() == 3
        for control in ("gestureBox", "wristEnable"):
            assert page.locator("#prefs-controls #" + control).count() == 1
        for key in ("controls", "view", "screens"):
            button = page.locator(f'[aria-controls="prefs-{key}"]')
            button.tap(timeout=3000)
            page.wait_for_selector("#settingsNav [aria-current][aria-controls=prefs-" + key + "]", timeout=2000)
            nav = page.locator("#settingsNav").bounding_box()
            target = page.locator("#prefs-" + key).bounding_box()
            assert nav["y"] + nav["height"] <= target["y"] < height, (nav, target)
            assert page.evaluate("document.querySelector('main').scrollWidth <= innerWidth")
        assert not errors, errors
        print(width, height, "OK")
        page.close()
    browser.close()
