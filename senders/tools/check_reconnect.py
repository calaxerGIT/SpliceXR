"""Simulate a lost mouse response, stale queue and offline/online cycle."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

driver = """
window.sendTest=kind=>tell(kind,{x:.5,y:.5})
window.readyTest=()=>!recovering&&!sending
window.dragTest=()=>{const h={x:9,y:9,at:performance.now(),pin:true,mouse:{kind:'drag',at:{x:.5,y:.5},slot:2}};seen=[h];tell('down',h.mouse.at,null,2)}
window.stallTest=async()=>{let starts=0;camOn=async()=>{starts++};let t=5
 Object.defineProperty($('cam'),'currentTime',{get:()=>t,configurable:true})
 const cam=()=>({getTracks:()=>[],getVideoTracks:()=>[{readyState:'live',muted:false,stop(){}}]}),rest=ms=>new Promise(f=>setTimeout(f,ms))
 wanted=true;stream=cam();const until=performance.now()+3900;let fresh=0
 while(performance.now()<until){t+=.01;await rest(50)}
 stream=cam();await new Promise(f=>{const old=cameraTime;t+=1;const i=setInterval(()=>{if(cameraTime!==old){clearInterval(i);f()}},5)});fresh=starts
 // a new camera whose clock reads the same as the last look at the old one
 stream=cam();await rest(2100);fresh=starts;await rest(2100);stream=null;wanted=false
 return{fresh,stalled:starts}}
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
        if route.request.url.endswith(('/', '/check')):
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
    # A drag when the page goes: the PC hears one release, on the screen that holds it.
    before = len(sent)
    page.evaluate("dragTest();dispatchEvent(new Event('offline'))")
    page.wait_for_timeout(300)
    assert sent[before:] == ['down', 'up'], sent
    page.evaluate("dispatchEvent(new Event('online'))")
    page.wait_for_function('readyTest()', timeout=5000)
    got = page.evaluate('stallTest()')
    assert got == {'fresh': 0, 'stalled': 1}, got
    page.close()

    # The PC says no: the reason and the reload button show. Nothing is sent until the watchdog has passed.
    page = browser.new_page()
    page.route('**/*', lambda r: r.fulfill(status=403, json={'why': 'the page is from before the last restart, so reload it'})
               if r.request.url.endswith('/mouse') else r.fulfill(content_type='text/html', body=html)
               if r.request.is_navigation_request() else r.fulfill(json={}))
    page.goto('http://127.0.0.1/')
    page.evaluate("window.spliceControl='test';sendTest('click')")
    page.get_by_text('so reload it').first.wait_for(timeout=2000)
    assert page.evaluate("!document.querySelector('#fresh').hidden")
    page.close()

    # Without a PC (the demo) a hidden page comes back by itself.
    page = browser.new_page()
    page.route('**/*', lambda r: r.fulfill(content_type='text/html', body=html)
               if r.request.is_navigation_request() else r.abort())
    page.goto('http://127.0.0.1/')
    page.evaluate("dispatchEvent(new Event('offline'))")
    page.wait_for_function('readyTest()', timeout=3000)
    print('drag release, camera stall, refusal and demo passed')
    browser.close()
