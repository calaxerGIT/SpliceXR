"""Measure browser JPEG response bodies on a local five-source relay."""
import os
import threading

from playwright.sync_api import sync_playwright

from away import gateway
from server import Desk


def measure():
    with gateway(Desk(), "test-only", 0) as relay:
        thread = threading.Thread(target=relay.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv("CHROME"))
                page = browser.new_page(extra_http_headers={"Cf-Access-Jwt-Assertion": "stub"})
                page.goto(f"http://127.0.0.1:{relay.server_port}")
                page.fill("input", "test-only")
                page.click("form button")
                page.wait_for_function("panels.every(p=>p.live)")
                for mode, seconds in [("normal", 10), ("saver", 10), ("pause", 3)]:
                    if mode != "normal":
                        page.click("#" + mode)
                    page.wait_for_timeout(2000)
                    start = page.evaluate("total")
                    page.wait_for_timeout(seconds * 1000)
                    received = page.evaluate("total") - start
                    print(f"{mode}: {received:,} JPEG bytes over {seconds} seconds", flush=True)
                browser.close()
        finally:
            relay.shutdown()


if __name__ == "__main__":
    measure()
