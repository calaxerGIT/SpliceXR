"""Exercise the injected owner page with a synthetic target and no real input."""
import os
from pathlib import Path
import sys
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import phone
from server import Desk
from playwright.sync_api import sync_playwright
from splicesend.typing_link import Typing
import threading


with phone.phone_server(Desk(), "owner", 0, Mock(admin=False)) as srv, sync_playwright() as pw:
    srv.origin = "http://%s:%d" % srv.server_address
    srv.apps = Mock()
    srv.apps.resolve.return_value = (42, {"title": "Editor"})
    srv.apps.listing.return_value = []
    target = Mock()
    target.send.return_value = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    page = browser.new_page(extra_http_headers={"Tailscale-User-Login": srv.login})
    page.set_default_timeout(8000)
    page.goto(srv.origin)
    assert not page.locator("#pcType").count()
    srv.typing = Typing(target)
    page.reload()
    for action in ("lock", "shade", "target", "permission"):
        page.locator("#pcType").evaluate("b=>b.click()")
        page.get_by_text("Window · Editor").wait_for()
        page.get_by_text("Type here", exact=True).click()
        box = page.locator("dialog textarea")
        box.fill("test")
        page.locator("dialog #send").click()
        page.locator("dialog #status").get_by_text("Sent.").wait_for()
        target.send.assert_called_with(42, [116, 101, 115, 116], 0)
        if action == "lock":
            page.evaluate("lock(true)")
        elif action == "shade":
            page.evaluate("setShade(true); setShade(false)")
        elif action == "target":
            target.valid.return_value = False
        else:
            srv.typing = None
        box.wait_for(state="detached")
        target.valid.return_value = True
    assert not page.locator("#pcType").count()
    browser.close()
    srv.shutdown()
    print("Typing link passed")
