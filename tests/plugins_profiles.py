"""Check the reference board manifest against the compiled pin definitions."""
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BoardProfiles(unittest.TestCase):
    def test_board_pins(self):
        manifest = json.loads((ROOT / "profiles/boards.json").read_text())
        source = (ROOT / "src/botlink/plugins/Boards.h").read_text()
        self.assertEqual(manifest["schema"], 1)
        labels = ("button", "led", "sensor", "sda", "scl", "buzzer", "servo")
        declarations = dict(re.findall(r'constexpr Board \w+ = \{"([^"]+)", ([0-9, ]+)\};', source))
        self.assertTrue({"esp32-devkitc-v4", "esp32-s3-devkitc-1"} <= declarations.keys())
        self.assertEqual(set(declarations), {board["id"] for board in manifest["boards"]})
        for board in manifest["boards"]:
            with self.subTest(board=board["id"]):
                pins = board["pins"]
                self.assertEqual(set(pins), set(labels))
                self.assertEqual(len(set(pins.values())), len(labels))
                self.assertEqual([pins[k] for k in labels],
                                 [int(v) for v in declarations[board["id"]].split(",")])
                self.assertRegex(board["fqbn"], r"^esp32:esp32:")
                self.assertTrue(board["source"].startswith("https://"))


if __name__ == "__main__":
    unittest.main()
