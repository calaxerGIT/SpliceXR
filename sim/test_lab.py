import os
import threading, unittest, time
from server import server


class Lab(unittest.TestCase):
    def setUp(self):
        self.srv = server(0)
        threading.Thread(target=self.srv.serve_forever,daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.d = self.srv.desk

    def test_all_pairs(self):
        for i in range(5):
            token = self.d.event(i,"focus")["token"]
            for kind,value in [("click","0.25,0.75"),("type","abc"),("scroll",3),("backspace","")]:
                before = [self.d.snapshot(j) for j in range(5)]
                for j in range(5):
                    response = self.d.event(j,kind,value,token)
                    if j != i:
                        self.assertIsNone(response)
                        self.assertEqual(self.d.snapshot(j),before[j])
                    else:
                        self.assertIsNotNone(response)
            self.assertEqual(self.d.snapshot(i)["text"],"ab")
            self.assertEqual(self.d.snapshot(i)["scroll"],3)
            self.assertEqual(self.d.snapshot(i)["point"],(.25,.75))

    def test_stale(self):
        a = self.d.event(0,"focus")["token"]
        self.d.event(1,"focus")
        self.d.event(0,"focus")
        self.assertIsNone(self.d.event(0,"type","wrong",a))
        self.assertEqual(self.d.snapshot(0)["text"],"")

    def test_browser(self):
        from playwright.sync_api import sync_playwright, expect
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROME"))
            page = browser.new_page(viewport={"width":1440,"height":960})
            errors = []
            page.on("pageerror",lambda error:errors.append(str(error)))
            page.goto("http://127.0.0.1:%d" % self.srv.server_port)
            page.wait_for_function("panels.length===5 && panels.every(p=>p.live)")
            for i in range(5):
                page.locator("img").nth(i).click()
                page.keyboard.type(str(i))
                page.mouse.wheel(0,120)
                page.wait_for_timeout(180)
                page.evaluate("queue")
                for j in range(5):
                    s = self.d.snapshot(j)
                    self.assertEqual(s["text"],str(j) if j<=i else "")
                    self.assertEqual(s["scroll"],int(j<=i))
                    self.assertEqual(s["count"],4 if j<=i else 0)
            page.locator("button").last.click()
            expect(page.locator(".down")).to_have_count(1)
            page.keyboard.type("lost")
            page.wait_for_function("panels.every(p=>p.live)",timeout=5500)
            page.locator("img").last.click()
            page.keyboard.type("R")
            page.evaluate("queue")
            self.assertEqual(self.d.snapshot(4)["text"],"4R")
            self.assertEqual([s["count"] for s in self.d.screens],[4,4,4,4,7])
            # A click outside the image content must release the old target.
            page.locator("img").first.click(position={"x":2,"y":2})
            page.keyboard.type("lost")
            page.evaluate("queue")
            self.assertEqual(self.d.snapshot(4)["text"],"4R")
            self.assertFalse(errors)
            browser.close()

    def test_optional_sender(self):
        from playwright.sync_api import sync_playwright, expect
        self.srv.share = True
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROME"))
            page = browser.new_page()
            page.goto("http://127.0.0.1:%d/sender" % self.srv.server_port)
            page.evaluate("""() => {
                const c=document.createElement('canvas')
                c.width=640;c.height=360
                setInterval(()=>{c.getContext('2d').fillRect(0,0,100,100)},50)
                navigator.mediaDevices.getDisplayMedia=async()=>c.captureStream(10)
            }""")
            page.locator("select").select_option(index=3)
            page.locator("#capture").click()
            expect(page.locator("#statusLine")).to_have_text("Sharing Linux")
            self.assertIsNotNone(self.d.snapshot(3)["live"])
            self.assertIsNone(self.d.event(3,"focus"))
            self.assertEqual([i for i in range(5) if self.d.snapshot(i)["live"]],[3])
            page.locator("#stopBtn").click()
            time.sleep(1.9)
            self.assertIsNone(self.d.snapshot(3)["live"])
            browser.close()
