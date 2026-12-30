"""Run from repo root with python tests/halo_browser.py and Playwright Chromium."""
from pathlib import Path
from shutil import which

from playwright.sync_api import sync_playwright


def exercise(browser):
    errors = []
    page = browser.new_page(viewport={"width": 844, "height": 390}, has_touch=True)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(4000)
    source = Path("senders/room/index.html").read_text(encoding="utf8")
    page.set_content(source)
    dock = page.locator("#halo")

    def choose(*labels):
        for label in labels:
            dock.get_by_role("button", name=label, exact=True).click()

    page.tap("#apps")
    assert dock.locator("canvas").count() == 3
    choose("Wrist", "Music", "Play", "Next", "Float")
    widget = page.locator("#floatHalo")
    assert widget.is_visible() and "Tidal" in widget.inner_text()
    grip = widget.locator("strong").bounding_box()
    page.mouse.move(grip["x"] + 10, grip["y"] + 10)
    page.mouse.down()
    page.mouse.move(grip["x"] + 45, grip["y"] + 50)
    page.mouse.up()
    assert widget.locator("strong").bounding_box()["y"] > grip["y"]
    widget.get_by_text("Close").click()
    page.keyboard.press("Alt+h")
    choose("Assistant", "Select view", "Settings", "Streams", "Linux", "Linux",
           "Calibrate", "Xreal Aura, 70°")
    page.click("#apps")
    choose("Spaces", "Focus")
    page.wait_for_timeout(750)
    page.click("#apps")
    choose("PC 2 · Demo")
    assert page.locator("#solo").is_visible()

    # Simulate the host's optional app list without contacting a sender.
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(4000)
    page.set_content("""<script>
        window.spliceApps=true
        window.fetch=async()=>new Response('[{"title":"Example","id":"a"}]')
        </script>""" + source)
    dock = page.locator("#halo")
    page.click("#apps")
    choose("All windows")
    page.click("#moreApps")
    page.locator("#cards").get_by_text("Example").wait_for()
    page.keyboard.press("Escape")
    assert not page.locator("#appTree").is_visible()
    # Exercise the same recognition code with synthetic horizontal closed fingers.
    pose = source[source.index("function wristPose"):source.index("// Halo uses")]
    assert page.evaluate("""() => {
        """ + pose + """
        const hand=Array.from({length:21},()=>({x:.6,y:.5}))
        hand[0]={x:.5,y:.5}
        for(const i of [8,12,16,20])hand[i]={x:.56,y:.5}
        return [0,150,300,450].map(t=>wristTarget([hand],t,true))
    }""") == [None, None, None, 0]
    assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as playwright:
        exercise(playwright.chromium.launch(executable_path=which("chromium")))
    print("Halo browser checks passed")
