#!/usr/bin/env python3
"""Run from any directory. No hardware, network credentials or live service required."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

if __package__:
    from .tool_path import external_tool
else:
    from tool_path import external_tool

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def ctest(folder, name, *sources):
    exe = Path(folder) / (name + ".exe" if os.name == "nt" else name)
    run(external_tool(os.getenv("CXX", "c++")), "-std=c++11", "-Wall", "-Wextra", "-Werror",
        "-pedantic", "-Isrc", *sources, "-o", exe)
    run(exe)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        for name in ("client", "plugins"):
            ctest(tmp, name, "src/BotLink.cpp", f"tests/{name}.cpp")
        for secure in ("0", "1"):
            ctest(tmp, "secure" + secure, "-Itests/secure", "-DTEST_SECURE_BUILD=" + secure,
                  "tests/secure.cpp")
    run(sys.executable, "tests/plugins_profiles.py")
    for folder in ("tests", "extras/relay", "web"):
        run(sys.executable, "-m", "unittest", "discover", "-s", folder, "-v")
