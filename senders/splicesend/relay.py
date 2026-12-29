"""Client for POST /share/N on the local relay (v0.4 and v0.5). Loopback only."""
import http.client


class RelayError(Exception):
    """The relay could not be reached. Retry later."""


class RelayRejected(RelayError):
    """The relay answered, but refused the frame."""


class Relay:
    def __init__(self, port=8765, timeout=1.2):
        # No host option on purpose: frames may never be sent off this computer directly.
        self.port, self.timeout = port, timeout

    def publish(self, slot, jpeg):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=self.timeout)
        try:
            taken = getattr(jpeg, "taken", None)
            c.request("POST", f"/share/{slot}", jpeg, {
                "Content-Type": "image/jpeg", "Origin": f"http://127.0.0.1:{self.port}",
                **({"X-Splice-Taken": repr(taken)} if taken else {})})
            status = c.getresponse().status
        except (OSError, http.client.HTTPException) as e:
            raise RelayError(f"relay unreachable ({type(e).__name__})") from e
        finally:
            c.close()
        if status != 200:
            raise RelayRejected(f"relay refused the frame (HTTP {status}); was it started with --share?")
