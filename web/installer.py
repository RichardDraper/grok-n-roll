#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Local Grok ’n’ Roll workbench. Run from a trusted source checkout."""
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
FILES = {"/": ("index.html", "text/html; charset=utf-8"),
         "/app.js": ("app.js", "text/javascript; charset=utf-8"),
         "/style.css": ("style.css", "text/css; charset=utf-8")}
BOARDS = {"esp32": "esp32:esp32:esp32", "esp32s3": "esp32:esp32:esp32s3",
          "esp32s3-cdc": "esp32:esp32:esp32s3:CDCOnBoot=cdc"}
EXAMPLES = ("Offline", "Direct", "TwoWay", "DeskButton", "StatusPanel", "Workshop")
PORT = re.compile(r"(?:COM[1-9][0-9]{0,3}|/dev/(?:tty|cu\.)[A-Za-z0-9_.-]{1,90})")
try:
    from serial.tools.list_ports import comports
except ImportError:
    comports = None


def ports():
    """Allow only serial devices the local OS reports. Never accept user paths."""
    if comports is None:
        return {}
    try:
        return {p.device: (p.hwid, p.location, p.serial_number) for p in comports()
                if PORT.fullmatch(p.device) and "Bluetooth" not in p.device}
    except OSError:
        return {}


def cli():
    found = shutil.which(os.environ.get("ARDUINO_CLI", "arduino-cli"))
    if found:
        path = Path(found)
        if (path.is_absolute() and ROOT not in path.parents and ROOT not in path.resolve().parents and
                path.suffix.lower() not in {".bat", ".cmd"}):
            return str(path)
    return None


class Problem(Exception):
    pass


def run(tool, args, directory, timeout):
    # Fixed arguments and no shell. Never pipe CLI output or environment to the UI.
    try:
        subprocess.run([tool, *args], cwd=directory, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       check=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as error:
        if args[0] == "compile":
            raise Problem("Build failed. Check Arduino CLI and the Espressif core. "
                          "Run the build in CONTRIBUTING.md for diagnostics.") from error
        raise Problem("Upload did not complete. Check the board, data cable and port. "
                      "Close other serial monitors. No automatic retry.") from error


def build(board, sketch, port=None, identity=None):
    tool = cli()
    if not tool:
        raise Problem("Install Arduino CLI, then restart this server.")
    if board not in BOARDS or sketch not in EXAMPLES:
        raise Problem("Unknown board or example.")
    fqbn = BOARDS[board]
    with tempfile.TemporaryDirectory(prefix="grok-n-roll-") as td:
        work = Path(td)
        # Stage just the reviewed library and one sketch, never sketch-local build
        # settings, user-provided paths, precompiled objects or existing binaries.
        lib = work / "GrokNRoll"
        source = work / sketch
        source.mkdir()
        lib.mkdir()
        for path in (ROOT / "src").rglob("*"):
            if path.is_file() and path.suffix in {".cpp", ".h", ".hpp", ".c"}:
                target = lib / path.relative_to(ROOT)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
        shutil.copyfile(ROOT / "library.properties", lib / "library.properties")
        shutil.copyfile(ROOT / "examples" / sketch / (sketch + ".ino"), source / (sketch + ".ino"))
        common = ["--fqbn", fqbn, "--build-path", str(work / "build")]
        run(tool, ["compile", *common, "--library", str(lib), str(source)], work, 600)
        if port is not None:
            if not identity or ports().get(port) != identity:
                raise Problem("Port changed while building. Check the board and scan again.")
            run(tool, ["upload", *common, "--port", port, "--protocol", "serial",
                       str(source)], work, 180)


class Local(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        self.csrf = secrets.token_hex(32)
        self.busy = threading.Lock()
        self.slots = threading.BoundedSemaphore(8)
        self.pending = None
        super().__init__(("127.0.0.1", 0), Handler)
        self.host = "127.0.0.1:" + str(self.server_port)
        self.origin = "http://" + self.host

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def action(self, path, fields):
        if path == "/api/status" and not fields:
            return {"cli": bool(cli()), "serial": comports is not None, "ports": sorted(ports())}
        required = {"/api/build": {"board", "sketch"},
                    "/api/prepare": {"board", "sketch", "port"},
                    "/api/upload": {"board", "sketch", "port", "confirmation"}}
        if required.get(path) != set(fields):
            raise Problem("Unexpected selection.")
        board, sketch = fields["board"], fields["sketch"]
        if board not in BOARDS or sketch not in EXAMPLES:
            raise Problem("Unsupported target.")
        pending, self.pending = self.pending, None
        if path == "/api/build":
            build(board, sketch)
            return {"ok": True}
        port = fields["port"]
        identity = ports().get(port)
        if not identity:
            raise Problem("Select a connected serial port.")
        target = (board, sketch, port, identity)
        if path == "/api/prepare":
            code = secrets.token_hex(24)
            self.pending = (target, code, time.monotonic() + 90)
            return {"confirmation": code}
        if (not pending or target != pending[0] or time.monotonic() >= pending[2]
                or not hmac.compare_digest(fields["confirmation"].encode(), pending[1].encode())):
            raise Problem("Upload confirmation expired or changed. Select the board again.")
        build(board, sketch, port, identity)
        return {"ok": True}


class Handler(BaseHTTPRequestHandler):
    timeout = 8

    def log_message(self, *args):
        pass

    def reply(self, status, data, mime="application/json"):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Permissions-Policy", "serial=(self), camera=(), microphone=()")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; "
                         "style-src 'self'; img-src 'self'; connect-src 'self'; "
                         "base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        return (self.headers.get_all("Host") == [self.server.host] and
                self.headers.get_all("Origin") in (None, [self.server.origin]) and
                self.headers.get("Sec-Fetch-Site", "none") in ("same-origin", "none"))

    def do_GET(self):
        if not self.local():
            return self.reply(403, {})
        if self.path not in FILES:
            return self.reply(404, {})
        name, mime = FILES[self.path]
        data = (WEB / name).read_bytes()
        if self.path == "/":
            data = data.replace(b"__LOCAL_SESSION__", self.server.csrf.encode())
        self.reply(200, data, mime)

    def do_POST(self):
        if (not self.local() or self.headers.get_all("Origin") != [self.server.origin]
                or len(self.headers.get_all("X-Local-Session", [])) != 1
                or not hmac.compare_digest(self.headers["X-Local-Session"].encode(),
                                           self.server.csrf.encode())):
            return self.reply(403, {})
        sizes = self.headers.get_all("Content-Length", [])
        if ("Transfer-Encoding" in self.headers or len(sizes) != 1
                or not re.fullmatch(r"[0-9]{1,4}", sizes[0]) or int(sizes[0]) > 512
                or self.headers.get_all("Content-Type") != ["application/json"]):
            return self.reply(400, {})
        try:
            fields = json.loads(self.rfile.read(int(sizes[0])).decode())
            if not isinstance(fields, dict) or any(type(v) is not str for v in fields.values()):
                return self.reply(400, {})
        except (ValueError, UnicodeError):
            return self.reply(400, {})
        if not self.server.busy.acquire(blocking=False):
            return self.reply(409, {"error": "Another task is running. Wait for it to finish."})
        try:
            result = self.server.action(self.path, fields)
        except Problem as error:
            return self.reply(400, {"error": str(error)})
        except (OSError, ValueError):
            return self.reply(400, {"error": "Check the project files and local toolchain."})
        finally:
            self.server.busy.release()
        self.reply(200, result)


if __name__ == "__main__":
    with Local() as app:
        print("Grok ’n’ Roll   " + app.origin + "/   •   Ctrl+C to stop", flush=True)
        try:
            app.serve_forever()
        except KeyboardInterrupt:
            pass
