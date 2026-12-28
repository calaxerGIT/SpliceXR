import unittest,threading,http.client,json
from server import server,render

class Protocol(unittest.TestCase):
    def setUp(self):
        self.s=server(0,True)
        threading.Thread(target=self.s.serve_forever,daemon=True).start()
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)

    def req(self,path,headers=None,method="GET",body=None):
        c=http.client.HTTPConnection(*self.s.server_address,timeout=3)
        try:
            c.request(method,path,body=body,headers=headers or {})
            r=c.getresponse()
            return r.status,r.read(),r.getheader("ETag")
        finally:
            c.close()

    def test_host(self):
        headers={"Host":"unexpected.invalid","Origin":"http://unexpected.invalid","Content-Type":"application/json"}
        for p in ["/share/1","/input"]:
            self.assertEqual(self.req(p,headers,"POST",b"{}")[0],403)
        self.assertEqual(self.req("/priority",headers)[0],403)

    def test_priority(self):
        self.assertEqual(json.loads(self.req("/priority")[1]),{"slot":None})
        self.req("/frame/3",{"X-Five-Quality":"mobile"})
        self.req("/frame/1",{"X-Five-Quality":"preview"})
        self.assertEqual(json.loads(self.req("/priority")[1]),{"slot":3})

    def test_static(self):
        desk=self.s.desk
        a=render(0,desk.snapshot(0))
        desk.publish(0,a)
        status,body,tag=self.req("/frame/0")
        self.assertTrue(tag)
        self.assertEqual(body,a)
        desk.publish(0,a)
        h={"If-None-Match":tag}
        self.assertEqual(self.req("/frame/0",h),(304,b"",tag))
        self.assertEqual(self.req("/frame/0",dict(h,**{"X-Five-Quality":"preview"}))[0],200)
        desk.publish(0,render(1,desk.snapshot(1)))
        self.assertEqual(self.req("/frame/0",h)[0],200)
        with desk.lock:
            desk.screens[0]["live"]=None
        self.assertEqual(self.req("/frame/0",h)[0],503)
        self.assertIsNone(desk.event(0,"focus"))
