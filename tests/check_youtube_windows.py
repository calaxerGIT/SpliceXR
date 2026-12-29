"""Real Windows only: the sign-in is encrypted for this user, and the client file comes from Downloads. Invented values."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "senders"))
from splicesend.youtube import YouTube, downloads, protector  # noqa: E402

FILE = '{"installed":{"client_id":"123-abc.apps.googleusercontent.com","client_secret":"made-up-secret"}}'
place, guard = downloads(), protector()
print("Downloads:", place, " encryption:", bool(guard))
assert place and place.is_dir() and guard
sealed = guard.seal(b"hello" * 100)
assert guard.open(sealed) == b"hello" * 100 and b"hello" not in sealed
try:
    guard.open(sealed[:-3] + b"xyz")
    raise SystemExit("a changed file was accepted")
except OSError:
    pass
with tempfile.TemporaryDirectory() as folder:
    made = YouTube(folder, guard, downloads=downloads)
    assert made.answer({"do": "claim"}) == {"found": False}
    saved = place / "client_secret_123-abc.apps.googleusercontent.com.json"
    saved.write_text(FILE)
    assert made.answer({"do": "state"})["state"] == "unset"
    assert made.answer({"do": "claim"}) == {"found": True} and not saved.exists()
    assert made.answer({"do": "state"})["state"] == "out"
    made._store("made-up-token", made._client()[0])
    assert made.answer({"do": "state"})["state"] == "in"
    assert YouTube(folder, guard)._stored() == "made-up-token"          # after a restart
    assert b"made-up-token" not in (Path(folder) / "youtube-signin.bin").read_bytes()
print("Encryption, Downloads, moving the file and a restart passed")
