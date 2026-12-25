"""Resolve local build tools independently of the directory containing the source."""
import os
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]


def external_tool(program):
    found = shutil.which(program)
    if found:
        path = Path(found)
        if (path.is_absolute() and ROOT not in path.parents and ROOT not in path.resolve().parents and
                path.suffix.lower() not in {".bat", ".cmd"}):
            return str(path)
    raise FileNotFoundError("Use an installed executable on a trusted absolute PATH outside the project")
