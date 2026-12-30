"""Per-user sender manager. Run with Python 3.10+ on Windows."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

REPO = "https://github.com/calaxerGIT/SpliceXR.git"
SHA = re.compile("[0-9a-f]{40}")


def run(*args, cwd=None, timeout=300):
    return subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          stdin=subprocess.DEVNULL, timeout=timeout, check=True).stdout.strip()


def python(folder):
    return folder / ".venv/Scripts/python.exe"


def stage(root, sha):
    folder = Path(tempfile.mkdtemp(dir=root, prefix="release-"))
    try:
        run("git", "init", "-q", "-b", "stage", cwd=folder)
        run("git", "fetch", "--depth=1", "--no-tags", REPO, sha, cwd=folder)
        run("git", "checkout", "--detach", sha, cwd=folder)
        if run("git", "rev-parse", "HEAD", cwd=folder).decode() != sha:
            raise ValueError
        run(sys.executable, "-m", "venv", folder / ".venv")
        sender = folder / "senders"
        run(python(folder), "-m", "pip", "install", "-r", "requirements.txt", cwd=sender)
        run(python(folder), "get_hands.py", cwd=sender)
        return folder
    except BaseException:
        discard(folder)
        raise


def discard(folder):
    def writable(func, path, exc):
        os.chmod(path, 0o700)
        func(path)
    shutil.rmtree(folder, onerror=writable)


def probe(folder):
    # Drive startup through monitor discovery, never authorize sharing.
    result = subprocess.run([python(folder), "-u", "phone.py", "--ask", "--local"],
                            cwd=folder / "senders", stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
    if (result.returncode != 1 or b"share    view only" not in result.stdout
            or b"nobody is here to confirm" not in result.stderr):
        raise RuntimeError("Startup failed")


def shortcut(remove=False):
    script = """
    $ErrorActionPreference='Stop'
    $p=Join-Path ([Environment]::GetFolderPath('Programs')) 'Splice XR.lnk'
    if ($env:SXR_REMOVE -eq '1') {
      if(Test-Path -LiteralPath $p){Remove-Item -LiteralPath $p}
    } else {
      if(Test-Path -LiteralPath $p){throw 'Shortcut exists'}
      $s=(New-Object -ComObject WScript.Shell).CreateShortcut($p)
      $s.TargetPath=$env:SXR_PY
      $s.WorkingDirectory=$env:SXR_ROOT
      $s.Arguments='windows_install.py start'
      $s.IconLocation="$env:SXR_PY,0"
      $s.Save()
    }
    """
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                   env=dict(os.environ, SXR_PY=sys.executable, SXR_ROOT=str(home()),
                            SXR_REMOVE=str(int(remove))), check=True, capture_output=True)


def home():
    return Path(os.environ["LOCALAPPDATA"]) / "SpliceXR"


def versions(state):
    rows = json.loads(state.read_text())
    if not 1 <= len(rows) <= 2:
        raise ValueError
    for sha, name in rows:
        folder = state.parent / name
        if (not SHA.fullmatch(sha) or not re.fullmatch("release-[a-z0-9_]+", name)
                or folder.resolve() != state.parent.resolve() / name):
            raise ValueError
    return rows


def switch(root, command, sha=None):
    state = root / "versions.json"
    old = [] if command == "install" else versions(state)
    if command == "undo":
        if len(old) != 2:
            raise ValueError
        sha = old[1][0]
    if not SHA.fullmatch(sha or ""):
        raise ValueError
    print("Current", old[0][0] if old else "none", "Requested", sha)
    if input("Proceed? Type yes to confirm > ").strip() != "yes":
        return
    if not old:
        root.mkdir()
    folder = None
    linked = False
    try:
        folder = root / old[1][1] if command == "undo" else stage(root, sha)
        if old:
            previous = root / old[0][1]
            # The pinned sender's only persistent local preference.
            pref = Path("senders/remembered.txt")
            if (previous / pref).exists():
                shutil.copyfile(previous / pref, folder / pref)
            else:
                (folder / pref).unlink(missing_ok=True)
        probe(folder)
        if not old:
            shutil.copyfile(__file__, root / "windows_install.py")
            shortcut()
            linked = True
        pending = root / "pending.json"
        pending.write_text(json.dumps([[sha, folder.name]] + old[:1]))
        pending.replace(state)
    except Exception:
        if linked:
            shortcut(True)
        if not old:
            discard(root)
        elif folder and command != "undo":
            discard(folder)
        raise
    if len(old) == 2 and command == "update":
        discard(root / old[1][1])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["install", "update", "undo", "start", "uninstall"])
    parser.add_argument("sha", nargs="?")
    args = parser.parse_args()
    root = home()
    state = root / "versions.json"
    if args.command == "start":
        folder = root / versions(state)[0][1]
        subprocess.run([python(folder), "phone.py"], cwd=folder / "senders", check=True)
    elif args.command == "uninstall":
        if state.is_file() and input("Remove installation and local preferences? Type yes > ") == "yes":
            versions(state)
            shortcut(True)
            discard(root)
    else:
        sha = args.sha
        if args.command == "install" and not sha:
            sha = run("git", "rev-parse", "HEAD", cwd=Path(__file__).parent).decode()
        switch(root, args.command, sha)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit("Operation failed. Close the sender and check Git, Python, network and version.")
