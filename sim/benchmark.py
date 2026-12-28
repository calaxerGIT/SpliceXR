"""Compare JPEG response bodies using identical synthetic frames and request counts."""
from server import server, render
import http.client
import threading


def measure():
    with server(0) as srv:
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        try:
            for i in range(5):
                srv.desk.publish(i,render(i,srv.desk.snapshot(i)))
            def size(i,mode):
                conn=http.client.HTTPConnection(*srv.server_address, timeout=3)
                try:
                    conn.request("GET",f"/frame/{i}",headers={"X-Five-Quality":mode})
                    res=conn.getresponse()
                    assert res.status==200
                    return len(res.read())
                finally:
                    conn.close()
            full=sum(size(i,"full") for i in range(5))
            adaptive=sum(size(i,"preview" if i else "full") for i in range(5))
            print(f"Five full frames {full:,} bytes")
            print(f"One full plus four previews {adaptive:,} bytes")
            print(f"JPEG body reduction {100*(1-adaptive/full):.1f}%")
        finally:
            srv.shutdown()


if __name__=="__main__":
    measure()
