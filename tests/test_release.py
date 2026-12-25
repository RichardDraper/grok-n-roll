from pathlib import Path
import unittest
from unittest.mock import patch

from tools.source_check import findings, ROOT
from tools.tool_path import external_tool


class DistributionTests(unittest.TestCase):
    def test_private_paths(self):
        for name in ("nested/.env.local", ".ENV", "lab/private.p12", "../outside", "home/.ssh/config",
                     "state/jobs.sqlite3-wal", "service/relay.json", "info.log", "build/app.bin",
                     "notes.secrets.json", "bad\\name", "dir/test.gnr", "credentials.json"):
            self.assertTrue(list(findings(name, b"synthetic")), name)
        self.assertFalse(list(findings("examples/DeskButton/DeskButton.ino", b"// demo")))

    def test_secret_markers(self):
        for sample in (b"-----BEGIN " + b"PRIVATE KEY-----", b"ghp_" + b"x"*34,
                       b"Bearer " + b"z"*25, b"api_key = '" + b"q"*35 + b"'"):
            self.assertIn("possible credential", findings("sample.txt", sample))

    def test_artwork(self):
        png = (ROOT / "docs/grok-n-roll.png").read_bytes()
        self.assertFalse(list(findings("art.png", png)))
        self.assertTrue(list(findings("art.png", png + b"appended data")))
        self.assertTrue(list(findings("art.png", png[:-10])))

    def test_external_tools(self):
        for fake in ("./tool", str(ROOT / "compiler"), "/opt/bin/command.cmd", None):
            with patch("tools.tool_path.shutil.which", return_value=fake):
                with self.assertRaises(FileNotFoundError):
                    external_tool("tool")
