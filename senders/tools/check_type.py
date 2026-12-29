"""From senders run CHROMIUM=/path/to/chromium python tools/check_type.py."""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

SCRIPT = Path(__file__).resolve().parents[1] / "room" / "type.js"


def check(page):
    errors, requests = [], []
    page.on("pageerror", lambda error: errors.append(error))
    page.on("request", lambda request: requests.append(request))
    page.set_default_timeout(3000)
    page.set_content('<main></main>')
    page.evaluate("""() => {
      window.SpeechRecognition = window.webkitSpeechRecognition = undefined;
      window.fake = class {
        start() { window.current = this; }
        abort() { this.aborted = true; this.onend(); }
        words(...parts) { this.onresult({results:parts.map(transcript => [{transcript}])}); }
      };
      window.sent = [];
      window.accept = true;
      window.store = [];
      Storage.prototype.setItem = () => store.push(1);
    }""")
    page.add_script_tag(path=SCRIPT)
    page.evaluate("""() => {
      window.panel = spliceTyping(document.querySelector('main'), async (action, signal) => {
        window.signal = signal;
        sent.push(action);
        if (accept === 'reject') throw Error('failed');
        if (accept === 'wait') return new Promise(resolve => window.finish = resolve);
        return accept;
      });
    }""")
    box, status = page.locator("textarea"), page.get_by_role("status")

    def tap(label):
        page.get_by_role("button", name=label, exact=True).click()

    assert page.get_by_text("such as Apple", exact=False).is_visible()
    assert page.locator("button").evaluate_all("""buttons => buttons.length === 12 &&
      buttons.every(b => b.offsetHeight >= 44 && b.offsetWidth >= 44 &&
        (b.getAttribute('aria-label') || b.textContent))""")
    tap("Microphone")
    assert "unavailable" in status.inner_text()
    box.fill("Draft")
    box.press("End")
    box.press("Enter")
    assert box.input_value() == "Draft\n" and not page.evaluate("sent.length")
    page.evaluate("() => { window.webkitSpeechRecognition = fake; }")
    tap("Microphone")
    page.evaluate("current.words('one')")
    assert box.input_value() == "Draft\none"
    page.evaluate("current.words('once', 'more'); current.onend()")
    assert box.input_value() == "Draft\nonce more"
    assert not page.evaluate("sent.length")
    box.fill("Edited 😀")
    for outcome in ("reject", False):
        page.evaluate("value => window.accept = value", outcome)
        tap("Send")
        assert "already" in status.inner_text()
        assert "failed" in status.inner_text() and box.input_value() == "Edited 😀"
    page.evaluate("window.accept = true")
    tap("Send")
    assert not box.input_value() and page.evaluate("sent.at(-1)") == {"text": "Edited 😀"}
    box.fill("keep")
    for key in ("Enter", "Tab", "Backspace", "Escape", "Arrow Left", "Arrow Right", "Arrow Up", "Arrow Down"):
        tap(key)
        assert page.evaluate("sent.at(-1)") == {"key": key.replace(" ", "")}
        assert box.input_value() == "keep"
    page.evaluate("window.SpeechRecognition = fake; window.webkitSpeechRecognition = undefined")
    for error, message in (("not-allowed", "denied"), ("no-speech", "No speech")):
        tap("Microphone")
        page.evaluate("error => current.onerror({error})", error)
        assert message in status.inner_text() and box.input_value() == "keep"
    tap("Microphone")
    page.evaluate("current.onend()")
    assert "No speech" in status.inner_text()
    tap("Microphone")
    box.fill("manual edit")
    page.evaluate("current.words('late')")
    assert page.evaluate("current.aborted") and box.input_value() == "manual edit"
    tap("Microphone")
    tap("Close typing")
    assert page.evaluate("current.aborted") and not box.is_visible()
    page.evaluate("panel.open()")
    tap("Microphone")
    page.evaluate("""() => {
      Object.defineProperty(document, 'hidden', {value:true});
      document.dispatchEvent(new Event('visibilitychange'));
    }""")
    assert page.evaluate("current.aborted") and page.evaluate("sent.length") == 11
    tap("Clear")
    assert not box.input_value()
    box.fill("x" * 2001)
    tap("Send")
    assert "2,000" in status.inner_text() and page.evaluate("sent.length") == 11
    box.fill("first")
    page.evaluate("window.accept = 'wait'")
    tap("Send")
    box.fill("second")
    page.evaluate("finish(true)")
    assert box.input_value() == "second"
    page.evaluate("""() => {
      window.leaks = 0;
      for (const type of ['keydown','input','paste','touchstart','pointerdown','click']) {
        document.addEventListener(type, () => leaks++);
        const box = document.querySelector('main div').shadowRoot.querySelector('textarea');
        if (!box.dispatchEvent(new Event(type, {bubbles:true, composed:true, cancelable:true}))) leaks++;
      }
    }""")
    assert not page.evaluate("leaks")
    tap("Send")
    page.wait_for_function("signal.aborted", timeout=6000)
    assert "already" in status.inner_text() and page.locator("#send").is_enabled()
    page.evaluate("finish(true)")
    assert box.input_value() == "second" and page.evaluate("sent.length") == 13
    tap("Send")
    page.evaluate("panel.destroy()")
    assert page.evaluate("signal.aborted")
    assert not page.evaluate("store.length") and not requests and not errors
    print("Typing panel checks passed")


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        try:
            check(browser.new_page(viewport={"width": 375, "height": 667}))
        finally:
            browser.close()
