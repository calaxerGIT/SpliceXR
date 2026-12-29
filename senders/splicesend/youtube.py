"""What the phone's video page needs from YouTube: sign-in, new videos, playlists and search. Read only.

The owner signs in on Google's own page with a short code (OAuth 2.0 for TV and limited-input devices).
This PC asks Google whether he approved, and keeps the result here, encrypted for this Windows user.
Nothing here decides who may ask. phone.py does that.

- Only the fixed Google addresses below are ever contacted, and redirects are not followed.
- The client secret and the tokens never leave this file: not in answers, errors or logs. Every error
  that reaches the phone is one of our own sentences.
- What YouTube answers is kept in memory only, and forgotten at sign-out.
"""
import html
import json
import os
import re
import stat
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from pathlib import Path

API = "https://www.googleapis.com/youtube/v3/"
ADDRESS = {"code": "https://oauth2.googleapis.com/device/code", "token": "https://oauth2.googleapis.com/token",
           "revoke": "https://oauth2.googleapis.com/revoke",
           **{n: API + n for n in ("subscriptions", "channels", "playlistItems", "playlists", "search")}}
SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
PAGES = ("https://www.google.com/device", "https://google.com/device")      # where the code is typed in

BIGGEST = 2_000_000       # bytes of one answer
SLOWEST = 20.0            # seconds for one answer in all
LEAST_WAIT = 5.0          # seconds between questions while the owner approves. Google may ask for more
CHANNELS = 100            # the most active subscriptions that are looked at
EACH, SHOWN = 5, 60       # videos per channel, and in the whole list
FRESH = {"new": 1800, "saved": 600, "list": 600, "search": 3600}    # seconds an answer is used again
LARGEST_CLIENT = 10_000   # bytes of Google's client file
LONGEST = 80              # characters of a search
VIDEO, LIST = re.compile(r"[A-Za-z0-9_-]{11}"), re.compile(r"[A-Za-z0-9_-]{2,64}")
PICTURE = re.compile(r"https://i\d?\.ytimg\.com/[A-Za-z0-9_./-]{1,200}(\?[A-Za-z0-9_=&%.;-]{0,300})?")

AGAIN = "Your sign-in has run out. Google ends it after 7 days while your project is in testing."
AWAY = "The PC could not reach Google. Try again."


class VideoError(Exception):
    """Its text is always one of ours, so it may be shown."""


class Dpapi:
    """Windows' own encryption for the signed-in user. Another account or another PC cannot read it."""

    def __init__(self):
        if not sys.platform.startswith("win"):
            raise OSError("Windows only")
        import ctypes
        from ctypes import wintypes as w

        class Blob(ctypes.Structure):
            _fields_ = [("size", w.DWORD), ("data", ctypes.c_void_p)]
        self._c, self._blob = ctypes, Blob
        lib, self._free = ctypes.WinDLL("crypt32", use_last_error=True), ctypes.WinDLL("kernel32").LocalFree
        self._free.argtypes, self._free.restype = [ctypes.c_void_p], ctypes.c_void_p
        p = ctypes.c_void_p
        self._seal, self._open = lib.CryptProtectData, lib.CryptUnprotectData
        for call in (self._seal, self._open):
            call.restype, call.argtypes = w.BOOL, [ctypes.POINTER(Blob), p, p, p, p, w.DWORD, ctypes.POINTER(Blob)]

    def _run(self, call, data):
        c, out = self._c, self._blob()
        held = c.create_string_buffer(data, len(data))
        given = self._blob(len(data), c.cast(held, c.c_void_p))
        if not call(c.byref(given), None, None, None, None, 1, c.byref(out)):       # 1: never show a window
            raise OSError("Windows could not do it")
        try:
            return c.string_at(out.data, out.size)
        finally:
            self._free(out.data)

    def seal(self, data):
        return self._run(self._seal, data)

    def open(self, data):
        return self._run(self._open, data)


def downloads():
    """The Downloads folder of the user this runs as, asked from Windows, because it can be anywhere. Or None."""
    if not sys.platform.startswith("win"):
        return None
    import ctypes
    import uuid
    shell, ole, path = ctypes.WinDLL("shell32"), ctypes.WinDLL("ole32"), ctypes.c_void_p()
    ask, p = shell.SHGetKnownFolderPath, ctypes.c_void_p
    ask.argtypes, ask.restype = [p, ctypes.c_uint32, p, ctypes.POINTER(p)], ctypes.c_long
    ole.CoTaskMemFree.argtypes, ole.CoTaskMemFree.restype = [p], None
    which = ctypes.create_string_buffer(uuid.UUID("374DE290-123F-4565-9164-39C4925E467B").bytes_le, 16)
    try:
        return Path(ctypes.wstring_at(path.value)) if ask(which, 0, None, ctypes.byref(path)) == 0 and path.value else None
    finally:
        ole.CoTaskMemFree(path)


def _own(about):
    """False for a link or a junction, which could lead anywhere."""
    return not stat.S_ISLNK(about.st_mode) and getattr(about, "st_reparse_tag", 0) not in (0xA000000C, 0xA0000003)


def _same(a, b):       # Windows does not always number a file the same way by name and when open
    return (a.st_size, a.st_mtime_ns) == (b.st_size, b.st_mtime_ns)


def read_client(data):
    """(id, secret) from the bytes of Google's client file, or None if it is anything else."""
    try:
        data = json.loads(data.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        return None
    for kind in ("installed", "web"):
        who, secret = _dig(data, kind, "client_id"), _dig(data, kind, "client_secret")
        if isinstance(who, str) and isinstance(secret, str) and re.fullmatch(
                r"[\w-]{5,150}\.apps\.googleusercontent\.com", who, re.A) and re.fullmatch(r"[!-~]{8,200}", secret):
            return who, secret
    return None


def protector():
    try:
        return Dpapi()
    except OSError:
        return None


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_web = urllib.request.build_opener(_Stay)


def fetch(name, params, token=None):
    """(status, answer) from one of the fixed addresses. The sign-in ones are sent, the others are read."""
    said = urllib.parse.urlencode(params)
    if name in ("code", "token", "revoke"):
        ask = urllib.request.Request(ADDRESS[name], said.encode(), method="POST")
    else:
        ask = urllib.request.Request(ADDRESS[name] + "?" + said, headers={"Authorization": "Bearer " + token})
    until, data = time.monotonic() + SLOWEST, b""
    try:
        try:
            answer = _web.open(ask, timeout=8)
        except urllib.error.HTTPError as e:
            answer = e
        with answer:
            while part := answer.read1(65536):
                data += part
                if len(data) > BIGGEST or time.monotonic() > until:
                    raise VideoError(AWAY)
            status = answer.status
    except (OSError, HTTPException, ValueError):
        raise VideoError(AWAY) from None       # the original may hold the request
    try:
        found = json.loads(data) if data else {}
    except (ValueError, RecursionError):
        found = {}
    return status, found if isinstance(found, dict) else {}


def clean(text, most=200):
    text = text if isinstance(text, str) else ""
    return "".join(c for c in text if c.isprintable() or c == "\u200d")[:most].strip()


def _dig(item, *path):
    for key in path:
        item = item.get(key) if isinstance(item, dict) else None
    return item


def _picture(snippet):
    for size in ("medium", "high", "default"):
        url = _dig(snippet, "thumbnails", size, "url")
        if isinstance(url, str) and PICTURE.fullmatch(url):
            return url
    return None


def _video(key, snippet, who, escaped=False):
    if not isinstance(key, str) or not VIDEO.fullmatch(key):
        return None
    title, who = (_dig(snippet, "title"), who) if not escaped else (
        html.unescape(str(_dig(snippet, "title") or "")), html.unescape(str(who or "")))     # only search escapes them
    return {"id": key, "title": clean(title) or "Untitled", "from": clean(who, 80), "pic": _picture(snippet)}


class YouTube:
    def __init__(self, folder, protect=None, clock=time.monotonic, downloads=lambda: None):
        """folder: where Google's client file belongs, and where the sign-in is kept.
        downloads: gives the folder where the owner may have saved that file."""
        self._folder, self._protect, self._clock = Path(folder), protect, clock
        self._downloads = downloads
        self._file = self._folder / "youtube-signin.bin"
        self._lock, self._work, self._renew = threading.RLock(), threading.Lock(), threading.Lock()
        self._turn = 0             # goes up whenever a sign-in starts, ends or is given up
        self._pending, self._why = None, None
        self._access = None        # (token, until), in memory only
        self._kept = OrderedDict()

    # The owner's own Google client, from the file he downloads.
    def _client(self):
        try:
            found = sorted(self._folder.glob("client_secret*.json"), key=lambda p: p.stat().st_mtime)
            return read_client(found[-1].read_bytes()) if found and found[-1].stat().st_size <= LARGEST_CLIENT else None
        except OSError:
            return None

    def claim(self):
        """Only when the owner presses the button for it: move Google's client file from his Downloads to here.
        The page names nothing and learns only whether there was one."""
        with self._lock:
            if any(self._folder.glob("client_secret*.json")):
                raise VideoError("There already is a Google file on the PC.")
            try:
                place = self._downloads()
                if not place or not _own(os.lstat(place)):
                    return {"found": False}
                with os.scandir(place) as all_:
                    seen = [(e.stat(follow_symlinks=False).st_mtime_ns, e.path) for e in all_
                            if re.fullmatch(r"client_secret.*\.json", e.name, re.I)]
            except OSError:
                return {"found": False}
            for _, path in sorted(seen, reverse=True)[:20]:
                try:
                    before = os.lstat(path)
                    if not stat.S_ISREG(before.st_mode) or not _own(before) or before.st_size > LARGEST_CLIENT:
                        continue
                    with open(os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)), "rb") as file:
                        if not _same(os.fstat(file.fileno()), before):
                            continue
                        data = file.read(LARGEST_CLIENT + 1)
                except OSError:
                    continue
                if len(data) > LARGEST_CLIENT or not read_client(data):
                    continue
                self._settle(data)
                try:
                    if _same(os.lstat(path), before):
                        os.unlink(path)
                except OSError:
                    print("Google's file is in the senders folder now. The one in Downloads could not be removed.", flush=True)
                return {"found": True}
            return {"found": False}

    def _settle(self, data):
        """Write exactly what was checked, and never over a file that is there."""
        target = self._folder / "client_secret.json"
        try:
            with open(target, "xb") as file:
                try:
                    file.write(data)
                    file.flush()
                    os.fsync(file.fileno())
                except OSError:
                    file.close()
                    target.unlink(missing_ok=True)
                    raise
        except OSError:
            raise VideoError("The Google file could not be moved on the PC.") from None

    def _stored(self):
        client = self._client()
        if not client or not self._protect:
            return None
        try:
            data = json.loads(self._protect.open(self._file.read_bytes()))
        except (OSError, ValueError):
            return None
        token = _dig(data, "refresh")
        return token if isinstance(token, str) and token and _dig(data, "client") == client[0] else None

    def _store(self, token, client):
        part = self._file.with_suffix(".part")
        try:
            sealed = self._protect.seal(json.dumps({"refresh": token, "client": client}).encode())
            part.write_bytes(sealed)
            os.replace(part, self._file)
        except OSError:
            part.unlink(missing_ok=True)
            raise VideoError("Windows could not store the sign-in safely, so it was dropped.") from None

    def _forget(self):
        self._turn += 1
        self._pending = self._access = None
        self._kept.clear()
        try:
            self._file.unlink(missing_ok=True)
        except OSError:
            raise VideoError("The sign-in file on the PC could not be deleted.") from None

    def state(self):
        """What the phone may know: never a token, a device code or anything from the client file."""
        with self._lock:
            if self._pending:
                p = self._pending
                return {"state": "pending", "code": p["code"], "url": p["url"],
                        "left": max(0, round(p["until"] - self._clock()))}
            now = "unset" if not self._protect or not self._client() else "in" if self._stored() else "out"
            why = None if now == "in" else self._why
            if now == "unset" and self._protect:
                if any(self._folder.glob("client_secret*.json")):
                    why = "The Google file in the senders folder on the PC cannot be used."
                else:
                    return {"state": now, "why": why, "claim": True}       # the button for Downloads makes sense
            return {"state": now, "why": why}

    def sign_in(self):
        client = self._client()
        if not self._protect:
            raise VideoError("Signing in works on Windows only.")
        if not client:
            raise VideoError("The Google file is not on the PC yet.")
        with self._lock:
            if self._pending or self._stored():
                return self.state()
            self._turn += 1
            turn, self._why = self._turn, None
        status, got = fetch("code", {"client_id": client[0], "scope": SCOPE})
        device, code = got.get("device_code"), got.get("user_code")
        if status != 200 or not isinstance(device, str) or not isinstance(code, str) or not re.fullmatch(r"[\w-]{4,40}", code, re.A):
            raise VideoError(self._refusal(got, "Google did not give a code. Try again later."))
        url = got.get("verification_url")
        life, wait = (n if type(n) in (int, float) and 0 < n < 1e5 else d for n, d in
                      ((got.get("expires_in"), 900), (got.get("interval"), 5)))
        with self._lock:
            if turn != self._turn:
                return self.state()
            self._pending = dict(code=code, url=url if url in PAGES else PAGES[0], until=self._clock() + min(life, 3600))
            threading.Thread(target=self._poll, args=(turn, client, device, max(LEAST_WAIT, wait)), daemon=True).start()
            return self.state()

    @staticmethod
    def _refusal(got, otherwise):
        error = got.get("error")
        if error in ("invalid_client", "unauthorized_client", "deleted_client"):
            return "Google does not accept the file on the PC. Its type must be TVs and Limited Input devices."
        if error in ("access_denied", "org_internal", "admin_policy_enforced"):
            return "Google said no, or you did."
        return otherwise

    def _poll(self, turn, client, device, wait):
        def end(why):
            with self._lock:
                if turn == self._turn:
                    self._pending, self._why = None, why
                    self._turn += 1
        while True:
            time.sleep(wait)
            with self._lock:
                if turn != self._turn:
                    return
                if self._clock() >= self._pending["until"]:
                    return end("The code ran out. Get a new one.")
            try:
                status, got = fetch("token", {"client_id": client[0], "client_secret": client[1], "device_code": device,
                                              "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
            except VideoError:
                wait = min(60, wait * 2)       # as the standard asks after a lost connection
                continue
            error = got.get("error")
            if error == "authorization_pending" or status >= 500:
                continue
            if error == "slow_down":
                wait += LEAST_WAIT
                continue
            if error == "expired_token":
                return end("The code ran out. Get a new one.")
            fresh, access = got.get("refresh_token"), got.get("access_token")
            if status != 200 or not isinstance(fresh, str) or not isinstance(access, str) or not fresh or not access:
                return end(self._refusal(got, "Google did not finish the sign-in. Try again."))
            why = None if SCOPE in str(got.get("scope", "")).split() else "Google did not allow reading YouTube, so you are not signed in."
            with self._lock:
                wanted = turn == self._turn
                if wanted and not why:
                    try:
                        self._store(fresh, client[0])
                        self._keep_access(got)
                    except VideoError as e:
                        why = str(e)
                if wanted:
                    end(why)
            if why or not wanted:      # given up meanwhile, or of no use: hand it back
                self._revoke(fresh)
            return

    def cancel(self):
        with self._lock:
            self._turn += 1
            self._pending = self._why = None
            return self.state()

    @staticmethod
    def _revoke(token):
        try:
            return fetch("revoke", {"token": token})[0] == 200
        except VideoError:
            return False

    def sign_out(self):
        with self._lock:
            token = self._stored()
            self._forget()
            self._why = None
        if token and not self._revoke(token):
            self._why = "Signed out here, but Google did not confirm. You can also remove it at myaccount.google.com/connections"
        return self.state()

    def _keep_access(self, got):
        life = got.get("expires_in")
        self._access = got["access_token"], self._clock() + (life if type(life) in (int, float) else 600) - 60

    def _token(self, old=None):
        """An access token that still works. old: one that Google has just refused."""
        with self._renew:
            with self._lock:
                if self._access and self._access[0] != old and self._clock() < self._access[1]:
                    return self._access[0]
                turn, client, fresh = self._turn, self._client(), self._stored()
            if not fresh:
                raise VideoError("Sign in first.")
            status, got = fetch("token", {"client_id": client[0], "client_secret": client[1], "refresh_token": fresh,
                                          "grant_type": "refresh_token"})
            with self._lock:
                if turn != self._turn:
                    raise VideoError("Sign in first.")
                if status == 200 and isinstance(got.get("access_token"), str):
                    self._keep_access(got)
                    return self._access[0]
                if got.get("error") == "invalid_grant":     # taken back, or older than Google allows
                    self._forget()
                    self._why = AGAIN
                    raise VideoError(AGAIN)
            raise VideoError(self._refusal(got, AWAY))

    def _get(self, name, **params):
        token = self._token()
        status, got = fetch(name, params, token)
        if status == 401:
            status, got = fetch(name, params, self._token(token))
        if status == 200:
            return got
        first = _dig(got, "error", "errors")
        reason = _dig(first[0], "reason") if isinstance(first, list) and first else None
        if reason in ("rateLimitExceeded", "userRateLimitExceeded"):
            raise VideoError("YouTube asks to wait a moment. Try again.")
        if reason in ("quotaExceeded", "dailyLimitExceeded") or status == 429:
            raise VideoError("Today's limit for searches is used up. Google starts again at midnight in California." if name == "search"
                             else "YouTube's limit is used up for now. Google starts again at midnight in California.")
        if reason in ("accessNotConfigured", "SERVICE_DISABLED"):
            raise VideoError("Turn on YouTube Data API v3 in your Google project, then wait a few minutes.")
        raise VideoError("Not found on YouTube." if status == 404 else "YouTube did not answer that. Try again.")

    @staticmethod
    def _items(got):
        found = got.get("items")
        return [i for i in found if isinstance(i, dict)] if isinstance(found, list) else []

    def _cached(self, kind, what, make):
        """One question at a time, and an answer that is still fresh is given again."""
        with self._work:
            with self._lock:
                turn, had = self._turn, self._kept.get((kind, what))
                if not self._stored():
                    raise VideoError(self._why or "Sign in first.")
                if had and self._clock() < had[0]:
                    return had[1]
            made = make()
            with self._lock:
                if turn != self._turn:
                    raise VideoError("Sign in first.")
                self._kept[kind, what] = self._clock() + FRESH[kind], made
                while len(self._kept) > 60:
                    self._kept.popitem(last=False)
            return made

    def new(self):
        """The newest videos of the subscriptions, from each channel's own list of uploads."""
        def make():
            channels, page = [], {}
            while len(channels) < CHANNELS:
                got = self._get("subscriptions", part="snippet", mine="true", order="unread", maxResults=50, **page)
                found = [_dig(i, "snippet", "resourceId", "channelId") for i in self._items(got)]
                channels += [c for c in found if isinstance(c, str) and LIST.fullmatch(c)]
                page = {"pageToken": got.get("nextPageToken")}
                if not found or not isinstance(page["pageToken"], str):
                    break
            uploads = []
            for i in range(0, len(channels[:CHANNELS]), 50):
                got = self._get("channels", part="contentDetails", id=",".join(channels[i:i + 50]), maxResults=50)
                uploads += [_dig(c, "contentDetails", "relatedPlaylists", "uploads") for c in self._items(got)]
            uploads = [u for u in uploads if isinstance(u, str) and LIST.fullmatch(u)]
            failed = []

            def latest(uploaded):
                try:
                    return self._get("playlistItems", part="snippet,contentDetails", playlistId=uploaded, maxResults=EACH)
                except VideoError as e:       # a channel without videos has no list
                    failed.append(e)
                    return {}
            with ThreadPoolExecutor(8) as several:
                answers = list(several.map(latest, uploads))
            if failed and len(failed) == len(uploads):
                raise failed[0]
            videos = {}
            for item in (i for a in answers for i in self._items(a)):
                when = _dig(item, "contentDetails", "videoPublishedAt")       # missing when it is private or deleted
                one = _video(_dig(item, "contentDetails", "videoId"), item.get("snippet"), _dig(item, "snippet", "videoOwnerChannelTitle"))
                if one and isinstance(when, str):
                    videos[one["id"]] = when, one
            return {"items": [v for _, v in sorted(videos.values(), key=lambda t: t[0], reverse=True)[:SHOWN]]}
        return self._cached("new", None, make)

    def saved(self):
        def make():
            lists = []
            for item in self._items(self._get("playlists", part="snippet,contentDetails", mine="true", maxResults=50)):
                key, count = item.get("id"), _dig(item, "contentDetails", "itemCount")
                if isinstance(key, str) and LIST.fullmatch(key):
                    count = count if type(count) is int else 0
                    lists.append({"list": key, "title": clean(_dig(item, "snippet", "title")) or "Untitled",
                                  "from": f"{count} video" + "s" * (count != 1), "pic": _picture(item.get("snippet"))})
            return {"items": lists}
        return self._cached("saved", None, make)

    def playlist(self, key):
        if not isinstance(key, str) or not LIST.fullmatch(key):
            raise ValueError

        def make():
            got = self._get("playlistItems", part="snippet,contentDetails", playlistId=key, maxResults=50)
            videos = [_video(_dig(i, "contentDetails", "videoId"), i.get("snippet"), _dig(i, "snippet", "videoOwnerChannelTitle"))
                      for i in self._items(got) if _dig(i, "contentDetails", "videoPublishedAt")]
            return {"items": [v for v in videos if v]}
        return self._cached("list", key, make)

    def search(self, text):
        if not isinstance(text, str) or not 0 < len(text) <= LONGEST or not text.isprintable() or not text.strip():
            raise ValueError
        text = " ".join(text.split())

        def make():
            got = self._get("search", part="snippet", type="video", videoEmbeddable="true", maxResults=24, q=text)
            videos = [_video(_dig(i, "id", "videoId"), i.get("snippet"), _dig(i, "snippet", "channelTitle"), True)
                      for i in self._items(got)]
            return {"items": [v for v in videos if v]}
        return self._cached("search", text.casefold(), make)

    def answer(self, e):
        """One request from the page. Anything but these exact shapes is a ValueError."""
        plain = {"state": self.state, "signin": self.sign_in, "cancel": self.cancel, "signout": self.sign_out, "claim": self.claim,
                 "new": self.new, "saved": self.saved}
        if not isinstance(e, dict) or not isinstance(e.get("do"), str):
            raise ValueError
        if set(e) == {"do"} and e["do"] in plain:
            return plain[e["do"]]()
        if set(e) == {"do", "id"} and e["do"] == "list":
            return self.playlist(e["id"])
        if set(e) == {"do", "text"} and e["do"] == "search":
            return self.search(e["text"])
        raise ValueError
