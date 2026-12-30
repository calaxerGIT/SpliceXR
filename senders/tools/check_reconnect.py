"""Simulate a lost mouse response, stale queue and offline/online cycle."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

driver = """
window.sendTest=kind=>tell(kind,{x:.5,y:.5})
window.readyTest=()=>!recovering&&!sending
"""
html = Path('room/index.html').read_text().replace('function watch(now){', driver+'function watch(now){')
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv('CHROMIUM'))
    page = browser.new_page()
    sent = []

    def answer(route):
        if route.request.url.endswith('/mouse'):
            sent.append(route.request.post_data_json['kind'])
            return route.abort() if len(sent) == 1 else route.fulfill(json={})
        if route.request.url.endswith('/'):
            return route.fulfill(content_type='text/html', body=html)
        route.fulfill(status=404)

    page.route('**/*', answer)
    page.goto('http://127.0.0.1/')
    page.evaluate("window.spliceControl='test';sendTest('down');sendTest('click')")
    note = page.get_by_text('Reconnecting', exact=True)
    note.wait_for(timeout=3000)
    page.wait_for_timeout(2200)
    page.evaluate("sendTest('right')")
    assert sent == ['down'] and note.is_visible()
    page.wait_for_function('readyTest()', timeout=5000)
    page.evaluate("dispatchEvent(new Event('offline'));sendTest('down');dispatchEvent(new Event('online'))")
    page.wait_for_function('readyTest()', timeout=5000)
    page.evaluate("sendTest('click')")
    page.wait_for_function('readyTest()')
    assert sent == ['down', 'click'] and not note.is_visible(), sent
    print('lost response, silence, offline and fresh input passed')
    browser.close()
