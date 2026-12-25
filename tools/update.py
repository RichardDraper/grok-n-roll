#!/usr/bin/env python3
"""Build, sign, verify and transfer firmware with standard OpenSSL and ESP-IDF APIs."""
from pathlib import Path
import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import tempfile
import time

if __package__:
    from .tool_path import external_tool
else:
    from tool_path import external_tool

ROOT = Path(__file__).resolve().parents[1]
HEADER = struct.Struct(">4s16s24sII32s")
BOARDS = ("esp32", "esp32s3")
APPS = ("Direct", "TwoWay", "DeskButton", "StatusPanel")
MAX_IMAGE = 16 * 1024 * 1024


def public_pem(key):
    raw = key.read_bytes()
    if b"PRIVATE KEY" in raw:
        raise ValueError("A public PEM, not a signing key, is required")
    result = subprocess.check_output([external_tool("openssl"), "pkey", "-pubin", "-text", "-noout"], input=raw)
    if b"prime256v1" not in result:
        raise ValueError("Use a P-256 public key")
    return subprocess.check_output([external_tool("openssl"), "pkey", "-pubin", "-pubout"], input=raw).decode()


def header(image, board, app, build):
    if not 0 < len(image) <= MAX_IMAGE or image[0] != 0xe9:
        raise ValueError("Expected an ESP application image")
    if board not in BOARDS or app not in APPS or not 0 < build < 2**32:
        raise ValueError("Unexpected board, app or build")
    return HEADER.pack(b"GNR1", board.encode(), app.encode(), build, len(image),
                       hashlib.sha256(image).digest())


def parse(package, public_key):
    if len(package) < 86 or len(package) > MAX_IMAGE + 165:
        raise ValueError("Invalid package length")
    manifest = package[:84]
    magic, board, app, build, size, digest = HEADER.unpack(manifest)
    n = package[84]
    if not 8 <= n <= 80 or len(package) != 85 + n + size:
        raise ValueError("Invalid signature or image length")
    board, app = board.rstrip(b"\0").decode(), app.rstrip(b"\0").decode()
    image = package[85+n:]
    if manifest != header(image, board, app, build):
        raise ValueError("Header or image mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        pub = Path(tmp) / "public.pem"
        pub.write_text(public_pem(public_key))
        sig = Path(tmp) / "signature.der"
        sig.write_bytes(package[85:85+n])
        check = subprocess.run([external_tool("openssl"), "dgst", "-sha256", "-verify", pub,
                                "-signature", sig], input=manifest, capture_output=True)
        if check.returncode:
            raise ValueError("Signature verification failed")
    return board, app, build, image


def sign(image, board, app, build, private, public):
    manifest = header(image, board, app, build)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "manifest"
        path.write_bytes(manifest)
        sig = subprocess.check_output([external_tool("openssl"), "dgst", "-sha256", "-sign", private, path])
    package = manifest + bytes([len(sig)]) + sig + image
    parse(package, public)
    return package


def build_firmware(args):
    if not 0 < args.build < 2**32:
        raise ValueError("Build number out of range")
    pem = public_pem(args.public)
    resolved_out = args.out.resolve()
    if resolved_out == ROOT or ROOT in resolved_out.parents:
        raise ValueError("Keep build outputs outside the source tree")
    if args.out.exists():
        raise ValueError("Choose a fresh build directory")
    args.out.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / args.app
        shutil.copytree(ROOT / "examples" / args.app, folder)
        sketch = folder / (args.app + ".ino")
        # The PEM is normalised by OpenSSL. Only public material enters the build.
        import json
        definitions = (f'#define GNR_SIGNED_UPDATES 1\n#define GNR_BUILD {args.build}u\n'
                       f'#define GNR_APP_ID "{args.app}"\n#define GNR_PUBLIC_KEY {json.dumps(pem)}\n')
        sketch.write_text(definitions + sketch.read_text())
        fqbn = "esp32:esp32:" + args.board
        if args.cdc:
            if args.board != "esp32s3":
                raise ValueError("Use --cdc only with esp32s3")
            fqbn += ":CDCOnBoot=cdc"
        subprocess.run([external_tool(os.environ.get("ARDUINO_CLI", "arduino-cli")), "compile",
                        "-j", "5", "--fqbn", fqbn, "--library", ROOT, "--output-dir",
                        args.out.resolve(), folder], check=True)
    image = (args.out / (args.app + ".ino.bin")).read_bytes()
    stamp = header(image, args.board, args.app, args.build)
    (args.out / "manifest.dat").write_bytes(stamp)
    print("Build complete. Keep the manifest alongside the application image.")


def send(port_name, package, app, image):
    import serial
    from connect import READY, wait_for
    expected = READY[0 if app in ("Direct", "DeskButton") else 1]
    with serial.Serial(port_name, 115200, timeout=1, write_timeout=5) as port:
        print("Waiting for a reset. Press RESET now if needed.")
        wait_for(port, expected, 20)
        port.write(b"GNUP" + package[:-len(image)])
        offset = 0
        deadline = time.monotonic() + 35
        while time.monotonic() < deadline:
            reply = port.read_until(size=128).strip()
            if reply == b"GNR block" and offset < len(image):
                chunk = image[offset:offset+1024]
                port.write(chunk)
                offset += len(chunk)
                deadline = time.monotonic() + 10
            elif reply == b"GNR update OK" and offset == len(image):
                print("Board accepted the update. Check startup after restart.")
                return
            elif b"rejected" in reply or b"Bad USB" in reply:
                raise ValueError("Board rejected the update")
        raise ValueError("No confirmation from the board. Check it before retrying.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    subs = parser.add_subparsers(dest="operation", required=True)
    for name in ("build", "sign", "verify", "push"):
        sub = subs.add_parser(name, allow_abbrev=False)
        sub.add_argument("--public", type=Path, required=True)
        if name == "build":
            sub.add_argument("--app", choices=APPS, required=True)
            sub.add_argument("--board", choices=BOARDS, required=True)
            sub.add_argument("--build", type=int, required=True)
            sub.add_argument("--cdc", action="store_true")
            sub.add_argument("--out", type=Path, required=True)
        if name == "sign":
            sub.add_argument("--private", type=Path, required=True)
            sub.add_argument("--dir", type=Path, required=True)
        if name != "build":
            sub.add_argument("package", type=Path)
        if name == "push":
            sub.add_argument("--port", required=True)
            sub.add_argument("--confirm", action="store_true", required=True)
    args = parser.parse_args()
    try:
        if args.operation == "build":
            build_firmware(args)
            return
        if args.operation == "sign":
            if ROOT in args.private.resolve().parents:
                raise ValueError("Keep signing keys outside the source tree")
            manifest = (args.dir / "manifest.dat").read_bytes()
            _, board, app, build, _, _ = HEADER.unpack(manifest)
            board, app = board.rstrip(b"\0").decode(), app.rstrip(b"\0").decode()
            if app not in APPS or board not in BOARDS:
                raise ValueError("Unexpected target")
            image = (args.dir / (app + ".ino.bin")).read_bytes()
            if manifest != header(image, board, app, build):
                raise ValueError("Application no longer matches the build")
            package = sign(image, board, app, build, args.private, args.public)
            with args.package.open("xb") as f:
                f.write(package)
        with args.package.open("rb") as f:
            package = f.read(MAX_IMAGE + 166)
        board, app, build, image = parse(package, args.public)
        print(f"Verified {board} / {app} / build {build}, {len(image)} bytes")
        if args.operation == "push":
            send(args.port, package, app, image)
    except (ValueError, OSError, subprocess.CalledProcessError, struct.error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
