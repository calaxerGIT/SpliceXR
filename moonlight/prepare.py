"""Pin matching upstream Java and JNI. No installation or execution of the downloaded APK."""

import hashlib
import ipaddress
import pathlib
import shutil
import subprocess
import sys
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
VENDOR = HERE / "vendor"
SHA = "b48494cb96bff23d8886c4775cc4f39a1075495d"


def fetch(name, url, digest):
    target = VENDOR / name
    if not target.exists():
        subprocess.run(
            ["curl", "-fLsS", "--proto", "=https", url, "-o", str(target)], check=True
        )
    if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
        target.unlink()
        raise ValueError("Incorrect checksum for " + name)
    return zipfile.ZipFile(target)


def prepare(host):
    addr = ipaddress.IPv4Address(host)
    if not any(
        addr in ipaddress.ip_network(n)
        for n in ("10.0.0.0/8", "192.168.0.0/16", "172.16.0.0/12", "100.64.0.0/10")
    ):
        raise ValueError("Use your PC's private LAN or Tailscale IPv4 address")
    VENDOR.mkdir(exist_ok=True)
    with fetch(
        "source.zip",
        "https://codeload.github.com/moonlight-stream/moonlight-android/zip/" + SHA,
        "1e79b4bf448d01dde9e78933bddc4d6ec2dc913c61055eb8df7d08ff7311f450",
    ) as source:
        prefix = "moonlight-android-" + SHA + "/app/src/main/java/com/limelight/"
        out = HERE / "src/main/java/com/limelight"
        if out.exists():
            shutil.rmtree(out)
        for path in source.namelist():
            part = path.removeprefix(prefix)
            if part.startswith("nvstream/mdns/"):
                continue
            if (
                path.startswith(prefix)
                and part.startswith(("nvstream/", "binding/crypto/", "LimeLog.java"))
                and part.endswith(".java")
            ):
                file = out / part
                file.parent.mkdir(parents=True, exist_ok=True)
                text = source.read(path).decode()
                # No verbose request logs. Never quit an unrelated active game to launch Desktop.
                text = text.replace("BuildConfig.DEBUG", "false")
                if part == "nvstream/NvConnection.java":
                    assert text.count("return quitAndLaunch(h, context);") == 1
                    text = text.replace(
                        "return quitAndLaunch(h, context);", "return false;"
                    )
                file.write_text(text, encoding="utf-8")
    with fetch(
        "release.apk",
        "https://github.com/moonlight-stream/moonlight-android/releases/download/v12.2/app-nonRoot-release.apk",
        "a871f6190365386ef3ac5722a016d4da015ee1555631ec257f6e5dc3f4a45fe0",
    ) as apk:
        for abi in ["arm64-v8a", "x86_64"]:
            dest = HERE / "src/main/jniLibs" / abi
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "libmoonlight-core.so").write_bytes(
                apk.read(f"lib/{abi}/libmoonlight-core.so")
            )
    xml = HERE / "src/main/res/xml/moon_network.xml"
    xml.parent.mkdir(parents=True, exist_ok=True)
    base = (HERE.parent / "app/src/main/res/xml/network.xml").read_text()
    if f"<domain>{addr}</domain>" not in base:
        base = base.replace(
            "</domain-config>", f"<domain>{addr}</domain>\n    </domain-config>"
        )
    xml.write_text(base)
    (VENDOR / "host").write_text(str(addr))


if __name__ == "__main__":
    prepare(sys.argv[1])
