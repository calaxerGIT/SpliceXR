"""Stop two senders on one computer from fighting over the same slot."""
import os
import tempfile
from pathlib import Path


class SlotBusy(Exception):
    pass


def acquire(slot, port, folder=None):
    """Return an open file holding the lock. The OS frees it if the process dies."""
    f = open(Path(folder or tempfile.gettempdir()) / f"splice-sender-{port}-{slot}.lock", "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise SlotBusy(slot) from None
    return f
