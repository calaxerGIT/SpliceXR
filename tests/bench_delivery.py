"""Time publish -> HTTP body delivery over loopback using the view-only mirror."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
import statistics
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "senders"))
import phone
from server import Desk
from splicesend.popout import Feed


def run(rate=30, seconds=4):
    feed = Feed()

    class Popouts:
        calls = 0

        def feed(self, slot):
            self.calls += 1
            return feed

    out = Popouts()
    srv = phone.watch_server(Desk(), None, None, port=0, popouts=out)
    server = threading.Thread(target=srv.serve_forever, daemon=True)
    server.start()
    feed.publish(6, b"0")
    stop = threading.Event()
    sent, received = {}, {}
    clock = time.perf_counter

    def viewer():
        while not stop.is_set():
            c = HTTPConnection(*srv.server_address, timeout=3)
            try:
                c.request("GET", "/frame/6", headers={"X-Splice-Viewer": "bench123",
                                                     "X-Five-Quality": "full"})
                response = c.getresponse()
                data = response.read()
                now = clock()
                if response.status == 200:
                    n = int(data[:8])
                    if n:
                        assert n not in received
                        received[n] = now
                else:
                    assert response.status == 304
            finally:
                c.close()

    try:
        with ThreadPoolExecutor(3) as pool:
            viewers = [pool.submit(viewer) for _ in range(3)]
            start = clock()
            try:
                for n in range(1, seconds*rate+1):
                    payload = (b"%08d" % n) + bytes(100_000)
                    time.sleep(max(0, start+n/rate-clock()))
                    sent[n] = clock()
                    feed.publish(6, payload)
                time.sleep(.08)
            finally:
                stop.set()
            for v in viewers:
                v.result()
    finally:
        srv.shutdown()
        srv.server_close()
        server.join()
    ms = [(at-sent[n])*1000 for n, at in received.items()]
    print(f"{len(ms)}/{len(sent)} received, median {statistics.median(ms):.2f} ms, "
          f"p95 {statistics.quantiles(ms,n=20)[18]:.2f} ms, feed lookups {out.calls}")


if __name__ == "__main__":
    run(int(sys.argv[1]) if len(sys.argv) > 1 else 30)
