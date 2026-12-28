import os, threading, unittest, time, http.client
from away import gateway
from server import Desk, render
from playwright.sync_api import sync_playwright, expect


class Away(unittest.TestCase):
    def setUp(self):
        self.d = Desk()
        self.s = gateway(self.d,"test-only",0)
        threading.Thread(target=self.s.serve_forever,daemon=True).start()
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)
        self.port = self.s.server_port

    def test_access_and_sender_isolation(self):
        def request(headers,path="/frame/1",method="GET"):
            c=http.client.HTTPConnection("127.0.0.1",self.port)
            c.request(method,path,headers=headers)
            r=c.getresponse()
            data=r.read()
            c.close()
            return r.status,data
        # The edge assertion is a test stub. No Cloudflare service is contacted.
        edge={"Cf-Access-Jwt-Assertion":"stub"}
        key={"X-Five-Key":"test-only"}
        both={**edge,**key}
        for bad in ({},edge,key,{**edge,"X-Five-Key":"incorrect"}):
            self.assertEqual(request(bad)[0],403)
        self.assertEqual(request(both,"/share/0","POST")[0],403)
        self.assertEqual(request(both,"/sender")[0],404)
        self.assertEqual(request(both)[0],200)
        self.d.publish(1,render(2,self.d.snapshot(2)))
        self.assertEqual(request(both)[0],200)
        time.sleep(1.6)
        self.assertEqual(request(both)[0],503)

    def test_mobile(self):
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROME'))
            page=browser.new_page(viewport={"width":390,"height":844},
                extra_http_headers={"Cf-Access-Jwt-Assertion":"stub"})
            page.goto("http://127.0.0.1:%d/"%self.port)
            page.fill('input','test-only')
            page.click('form button')
            page.wait_for_function('panels[0].live',timeout=6000)
            expect(page.locator('article:visible')).to_have_count(1)
            page.select_option('select','3')
            page.wait_for_function('panels[3].live',timeout=6000)
            page.locator('img').nth(3).click()
            page.keyboard.type("xyz")
            page.evaluate("queue")
            self.assertEqual([s["text"] for s in self.d.screens],["","","","xyz",""])
            page.locator("article button").nth(3).click()
            expect(page.locator(".down")).to_have_count(1)
            page.wait_for_function('panels[3].live',timeout=8000)
            page.click('#lock')
            expect(page.locator('form')).to_be_visible()
            browser.close()

    def test_network_loss_and_return(self):
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv("CHROME"))
            ctx=browser.new_context(extra_http_headers={"Cf-Access-Jwt-Assertion":"stub"})
            page=ctx.new_page()
            page.goto("http://127.0.0.1:%d/"%self.port)
            page.fill('input','test-only')
            page.click('form button')
            page.wait_for_function('panels.every(p=>p.live)',timeout=8000)
            page.locator("img").first.click()
            page.keyboard.type("a")
            page.evaluate("queue")
            ctx.set_offline(True)
            page.wait_for_function("offline && !selected && panels.every(p=>!p.live)",timeout=4000)
            page.keyboard.type("lost")
            ctx.set_offline(False)
            page.wait_for_function("panels.every(p=>p.live)",timeout=8000)
            page.keyboard.type("unfocused")
            page.locator("img").nth(3).click()
            page.keyboard.type("b")
            page.evaluate("queue")
            self.assertEqual([s["text"] for s in self.d.screens],["a","","","b",""])
            browser.close()

    def test_prioritize_real_source_without_input(self):
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv("CHROME"))
            page=browser.new_page(extra_http_headers={"Cf-Access-Jwt-Assertion":"stub"})
            page.goto("http://127.0.0.1:%d/"%self.port)
            page.fill("input","test-only")
            page.click("form button")
            page.wait_for_function("panels.every(p=>p.live)",timeout=8000)
            self.assertEqual(page.locator("img").nth(2).evaluate("e=>e.naturalWidth"),400)
            data=render(2,self.d.snapshot(2))
            stop=threading.Event()
            def source():
                while not stop.is_set():
                    self.d.publish(2,data)
                    stop.wait(.25)
            t=threading.Thread(target=source,daemon=True)
            t.start()
            try:
                page.wait_for_function("!panels[2].live && panels[2].el.innerText.includes('VIEW')")
                page.locator("img").nth(2).click()
                page.keyboard.type("ignore")
                page.wait_for_function("document.images[2].naturalWidth>400 && document.images[0].naturalWidth===400",timeout=6000)
                self.assertEqual([s["count"] for s in self.d.screens],[0]*5)
                page.evaluate("sample(panels[2],700)")
                self.assertEqual(page.evaluate("plan(panels[2])[0]"),"economy")
            finally:
                stop.set()
                browser.close()

    def test_saver_pause_and_reconnect(self):
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv("CHROME"))
            ctx=browser.new_context(extra_http_headers={"Cf-Access-Jwt-Assertion":"stub"})
            page=ctx.new_page()
            frames=[]
            page.on("request",lambda req: frames.append(req.url) if "/frame/" in req.url else None)
            page.goto("http://127.0.0.1:%d/"%self.port)
            expect(page.locator(".controls")).to_be_hidden()
            page.fill("input","test-only")
            page.click("form button")
            page.wait_for_function("panels.every(p=>p.live)")
            page.click("#saver")
            page.wait_for_function("document.images[0].naturalWidth===512")
            self.assertEqual(page.evaluate("plan(panels[1])"),["preview",1500])
            page.locator("img").first.click()
            page.keyboard.type("x")
            page.evaluate("queue")
            page.wait_for_function("!document.querySelector('#rate').textContent.startsWith('0 kbps')")
            page.click("#pause")
            page.wait_for_function("paused && !selected && panels.every(p=>!p.live)")
            ctx.set_offline(True)
            ctx.set_offline(False)
            page.wait_for_timeout(300)
            n=len(frames)
            page.keyboard.type("lost")
            page.wait_for_timeout(1700)
            self.assertEqual(len(frames),n)
            page.click("#pause")
            page.wait_for_function("panels.every(p=>p.live)")
            page.keyboard.type("unfocused")
            page.evaluate("queue")
            self.assertEqual(self.d.snapshot(0)["text"],"x")
            self.assertEqual(page.evaluate("plan(panels[0])"),["economy",400])
            page.click("#saver")
            page.wait_for_function("document.images[0].naturalWidth>512")
            browser.close()
