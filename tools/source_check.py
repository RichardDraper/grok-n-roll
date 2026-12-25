#!/usr/bin/env python3
"""Small offline guard for source releases. Never print matched contents."""
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import struct
import zlib

if __package__:
    from .tool_path import external_tool
else:
    from tool_path import external_tool

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = {".env", "secrets.h", "relay.json", ".netrc", "id_rsa", "id_ed25519", "credentials.json",
             "manifest.dat", ".ds_store", "id_ecdsa", "id_dsa", "known_hosts"}
EXTENSIONS = {".db", ".key", ".sqlite", ".sqlite3", ".p12", ".pem", ".der", ".pfx",
              ".bin", ".uf2", ".gnr", ".zip", ".elf", ".pyc", ".log", ".crt", ".secrets", ".map", ".hex",
              ".pyo", ".o", ".a", ".so", ".exe", ".dll", ".tar", ".gz"}
TOKENS = [
    rb"-----BEGIN (?:EC |OPENSSH |RSA |ENCRYPTED )?PRIVATE KEY-----",
    rb"(?:gh[pousr]_|github_pat_|xai-|sk-proj-|xox[baprs]-)[A-Za-z0-9_-]{18,}",
    rb"(?i)bearer[ \t]+[a-z0-9.+_~/-]{24,}",
    rb'''(?i)["']?(?:password|wifi_password|token|api_key|webhook_key|key)["']?\s*[:=]\s*["'][A-Za-z0-9~.+_/-]{24,}["']''',
    rb"(?i)https?://[^\s/]+:[^\s/]+@",
    rb"(?i)https://(?:[a-z0-9-]+\.)*(?:grok\.com|x\.ai)/[^\s]*webhooks?/[^\s]{10,}",
]


def clean_png(data):
    # The approved artwork uses a provenance chunk. Flag text, EXIF,
    # unrecognised chunks and trailing data for review on artwork changes.
    pos = 8
    while pos + 12 <= len(data):
        size, kind = struct.unpack_from(">I4s", data, pos)
        end = pos + 8 + size
        if end + 4 > len(data) or kind not in {b"IHDR", b"caBX", b"IDAT", b"IEND", b"PLTE", b"tRNS"}:
            return False
        if zlib.crc32(data[pos+4:end]) != struct.unpack_from(">I", data, end)[0]:
            return False
        pos = end + 4
        if kind == b"IEND":
            return not size and pos == len(data)
    return False


def findings(name, data):
    path = PurePosixPath(name)
    if (path.is_absolute() or ".." in path.parts or "\\" in name or
            path.name.lower() in FORBIDDEN or path.name.lower().startswith(".env.") or
            path.name.lower().endswith(".secrets.json") or
            any(part.lower() in {".git", ".ssh", ".venv", "__pycache__", ".aws"} for part in path.parts)
            or any(ord(c) < 32 or c == ":" for c in name) or
            path.suffix.lower() in EXTENSIONS or re.search(r"\.(sqlite3?|db)-", path.name.lower())):
        yield "private or build file"
    if data.startswith(b"\x89PNG\r\n\x1a\n") and path.suffix == ".png":
        if not clean_png(data):
            yield "inspect artwork metadata"
        return
    if b"\x00" in data:
        yield "unexpected binary"
    for pattern in TOKENS:
        if re.search(pattern, data):
            yield "possible credential"


def check(items):
    bad = False
    n = 0
    for name, data in items:
        n += 1
        for reason in set(findings(name, data)):
            print(name, reason, file=sys.stderr)
            bad = True
    if bad or not n:
        raise SystemExit("Stop and review before publishing")
    print(f"Source check passed on {n} files. Review the staged diff as well.")


def local():
    if (ROOT / ".git").exists():
        names = subprocess.check_output([external_tool("git"), "ls-files", "-z"], cwd=ROOT).decode().split("\0")
        paths = [ROOT / name for name in names if name]
    else:
        paths = [p for p in ROOT.rglob("*") if p.is_file() and not
                 {".venv", "__pycache__", ".git"}.intersection(p.relative_to(ROOT).parts)]
    for p in paths:
        if p.is_symlink() or ROOT not in p.resolve().parents:
            raise SystemExit("Inspect symlinks before packaging")
        yield p.relative_to(ROOT).as_posix(), p.read_bytes()


if __name__ == "__main__":
    check(local())
