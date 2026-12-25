#!/usr/bin/env python3
"""Create and verify a separate ZIP from a clean, reviewed local commit. Never publish."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
import sys
import zipfile

from source_check import check
if __package__:
    from .tool_path import external_tool
else:
    from tool_path import external_tool

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output([external_tool("git"), *args], cwd=ROOT).decode().strip()


def main():
    if ROOT != Path(git("rev-parse", "--show-toplevel")).resolve() or git("status", "--porcelain"):
        raise SystemExit("Use a clean repository with README.md at its root")
    rev = git("rev-parse", "HEAD")
    if any(line.startswith(("120000 ", "160000 ")) for line in git("ls-tree", "-r", rev).splitlines()):
        raise SystemExit("Review symlinks and submodules separately")
    subprocess.run([sys.executable, "tools/export_demo.py", "--check"], cwd=ROOT, check=True)
    folder = Path(tempfile.mkdtemp(prefix="gnr-release-"))
    out = folder / "GrokNRoll-0.2.0-alpha.1.zip"
    git("archive", "--format=zip", "--prefix=GrokNRoll/", "--output=" + str(out), rev)
    try:
        with zipfile.ZipFile(out) as archive:
            if archive.testzip() or "GrokNRoll/START_HERE.md" not in archive.namelist():
                raise SystemExit("Archive validation failed")
            check((name, archive.read(name)) for name in archive.namelist() if not name.endswith("/"))
    except BaseException:
        out.unlink(missing_ok=True)
        raise
    print("Commit", rev)
    print("SHA-256", hashlib.sha256(out.read_bytes()).hexdigest())
    print("Local release file", out)


if __name__ == "__main__":
    main()
