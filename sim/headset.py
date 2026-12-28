"""Configure an installed Splice XR debug APK from a trusted PC over authorized ADB."""
import argparse, getpass, re, subprocess
from away import key


def adb(*args, data=None):
    subprocess.run(["adb", *args], input=data, check=True,
                   stdout=subprocess.DEVNULL if data else None)


def setup(mode):
    if mode == "remote":
        host = input("Access hostname only, e.g. five.example.com: ").strip().lower()
        if not re.fullmatch(r"[a-z0-9.-]+[.][a-z]{2,}",host):
            raise ValueError("Enter a hostname only")
        client = input("Access service token client ID: ").strip()
        secret = getpass.getpass("Access service token secret: ").strip()
        if not all(v and v.isascii() and v.isprintable() and " " not in v for v in (client, secret)):
            raise ValueError("Invalid credentials")
        config = f"https://{host}\n{client}\n{secret}\n{key()}"
    else:
        config = mode.upper()
        if mode == "usb":
            adb("reverse", "tcp:8765", "tcp:8765")
    adb("shell", "am", "force-stop", "dev.five")
    adb("shell", "run-as", "dev.five", "mkdir", "-p", "files")
    adb("shell", "-T", "run-as", "dev.five", "tee", "files/relay.new", data=config.encode())
    adb("shell", "run-as", "dev.five", "mv", "files/relay.new", "files/relay")
    adb("shell", "am", "start", "-n", "dev.five/.MainActivity")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode", choices=["usb","emu","remote"])
    setup(parser.parse_args().mode)
