#!/usr/bin/env python3
"""Load session settings into the ESP32 over trusted USB. Keep the terminal open."""
import argparse
import getpass
from pathlib import Path
import re
import socket
import ssl
import sys
import threading
import queue
import time
from urllib.parse import urlsplit
import warnings


def target(value, relay):
    if not value.startswith("https://") or any(ord(c) <= 32 or ord(c) >= 127 for c in value):
        raise ValueError("Use an HTTPS URL without spaces")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        raise ValueError("Check the destination hostname and port") from None
    if (not parsed.hostname or any(c in value for c in "#@\\") or
            not re.fullmatch(r"[A-Za-z0-9.-]+(?::[1-9][0-9]{0,4})?", parsed.netloc)
            or any(not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", part)
                   for part in parsed.hostname.split("."))):
        raise ValueError("Use an HTTPS hostname, with no user info or fragment")
    if relay and (parsed.path not in ("", "/") or "?" in value):
        raise ValueError("Enter just the relay origin, e.g. https://relay.example.org")
    if not parsed.path and "?" in value:
        raise ValueError("Add a slash before the query string")
    return parsed.hostname, port or 443


def trusted_root(host, port, ca_path):
    # Contact the TLS endpoint only. No HTTP path, headers or body leave the machine.
    pem = None
    if ca_path:
        # Validate one public PEM block and pass exactly those bytes to TLS and USB.
        with ca_path.open("rb") as f:
            raw = f.read(4097)
        if len(raw) > 4096 or not re.fullmatch(
                rb"-----BEGIN CERTIFICATE-----\r?\n[A-Za-z0-9+/=\r\n]+\r?\n-----END CERTIFICATE-----\s*", raw):
            raise ValueError("Supply one public PEM CA certificate, up to 4096 bytes")
        pem = raw.decode("ascii")
    ctx = ssl.create_default_context(cadata=pem)
    with socket.create_connection((host, port), timeout=10) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as tls:
            if pem is not None:
                return pem
            if not hasattr(tls, "get_verified_chain"):
                raise ValueError("Use Python 3.13+ or pass --ca root.pem")
            chain = tls.get_verified_chain()
            if not chain:
                raise ValueError("No verified TLS chain. Pass --ca root.pem")
            return ssl.DER_cert_to_PEM_cert(chain[-1])


def frame(mode, name, password, url, token, root, save=False):
    if mode not in ("Direct", "TwoWay"):
        raise ValueError("Invalid sketch")
    target(url, mode == "TwoWay")
    if not token.isascii() or any(ord(c) < 33 or ord(c) > 126 for c in token):
        raise ValueError("Enter just the key, without a Bearer prefix")
    if "PRIVATE KEY" in root or "-----BEGIN CERTIFICATE-----" not in root:
        raise ValueError("Use only a public CA certificate")
    data = bytearray(b"BL1D" if mode == "Direct" else b"BL1R")
    if save:
        data[2] = ord("2")
    for field, value, limit in (("Wi-Fi name", name, 32), ("Wi-Fi password", password, 64),
                                ("URL", url, 1024), ("token", token, 512), ("CA", root, 4096)):
        raw = value.encode()
        if not 0 < len(raw) <= limit or b"\0" in raw:
            raise ValueError(f"{field} must be 1 to {limit} bytes, without NUL")
        data.extend(len(raw).to_bytes(2, "big"))
        data.extend(raw)
    return data


READY = (b"BotLink/1 Direct READY", b"BotLink/1 TwoWay READY")
SAVED = (b"BotLink/1 Direct SAVED", b"BotLink/1 TwoWay SAVED")


def wait_for(port, expected, seconds):
    deadline = time.monotonic() + seconds
    interrupted = False
    while time.monotonic() < deadline:
        line = port.read_until(b"\n", size=128).strip()
        if line == expected:
            return
        if expected in READY and line in SAVED and not interrupted:
            if SAVED.index(line) != READY.index(expected):
                raise ValueError("Wrong sketch. Check the port and the uploaded mode.")
            port.write(b"!")
            interrupted = True
        # Only a complete greeting identifies another mode. Partial startup
        # lines are normal when the host attaches mid-message.
        if line in READY and expected in READY:
            raise ValueError("Wrong sketch. Check the port and the uploaded mode.")
        if b"Storage unavailable" in line or b"Storage failed" in line:
            raise ValueError("Encrypted storage unavailable. Use RAM mode and reset.")
        if b"failed" in line or b"Bad USB" in line:
            raise ValueError("Board setup failed. Check Wi-Fi, NTP and settings, then reset.")
    raise ValueError("Board did not respond. Check port and sketch, reset and retry.")


def display(line):
    return "".join(c for c in line.decode("utf-8", errors="replace")
                   if c.isprintable() or c in "\n\t")


def console(port):
    # Keep serial reads on the main thread so a reset ends even an idle session.
    lines = queue.Queue(maxsize=4)

    def keyboard():
        try:
            while True:
                text = input()
                if text == "/forget" and input("Erase BOTH saved sessions? Type ERASE: ") != "ERASE":
                    continue
                lines.put(text)
                if text == "/quit":
                    return
        except (EOFError, KeyboardInterrupt):
            lines.put("/quit")

    worker = threading.Thread(target=keyboard, daemon=True)
    worker.start()
    print("Connected. /resume ID fetches a previous reply. /cancel stops polling. /quit exits.")
    port.timeout = .15
    while port.is_open:
        try:
            block = port.read_until(b"\n", size=2100)
            if block.strip() in READY + SAVED:
                print("Board restarted. Reconnect with this tool to resume.")
                return
            if block:
                print(display(block), end="", flush=True)
            try:
                line = lines.get_nowait()
            except queue.Empty:
                continue
            if line == "/quit":
                return
            if 0 < len(line.encode()) <= 1024 and "\0" not in line and "\r" not in line:
                port.write(line.encode() + b"\n")
            else:
                print("Use 1 to 1024 bytes on a single line.")
        except OSError:
            break
    print("USB disconnected. Check the cable and rerun the console.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    ap.add_argument("mode", choices=["Direct", "TwoWay"])
    ap.add_argument("--port", required=True, help="local USB serial port")
    ap.add_argument("--ca", type=Path, help="trusted public root CA in PEM format")
    ap.add_argument("--save", action="store_true", help="store on pre-secured boards only")
    args = ap.parse_args()
    if not sys.stdin.isatty():
        ap.error("Use an interactive local terminal. Do not pipe credentials.")
    warnings.simplefilter("error", getpass.GetPassWarning)
    try:
        import serial
    except ImportError:
        ap.error("Install pyserial as described in README.md")
    try:
        relay = args.mode == "TwoWay"
        url = getpass.getpass("Relay HTTPS origin: " if relay else "Routine HTTPS URL: ").strip()
        host, port = target(url, relay)
        print(f"Destination: {host}:{port}")
        if input("Is this your intended destination? [y/N] ").lower() != "y":
            return
        root = trusted_root(host, port, args.ca)
        token = getpass.getpass("Device token: " if relay else "Routine key (without Bearer): ").strip()
        name = input("Wi-Fi name: ")
        password = getpass.getpass("Wi-Fi password: ")
        data = frame(args.mode, name, password, url.rstrip("/") if relay else url, token, root, args.save)
        with serial.Serial(args.port, 115200, timeout=1, write_timeout=5) as device:
            print("Waiting for the board. Press RESET if necessary.")
            wait_for(device, f"BotLink/1 {args.mode} READY".encode(), 20)
            device.write(data)
            device.flush()
            wait_for(device, b"BotLink/1 OK", 55)
            console(device)
    except (EOFError, KeyboardInterrupt):
        print()
    except (OSError, ValueError, getpass.GetPassWarning) as exc:
        ap.error(str(exc))


if __name__ == "__main__":
    main()
