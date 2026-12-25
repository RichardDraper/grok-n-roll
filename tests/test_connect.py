from io import BytesIO
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest
from tools.connect import frame, target, display, wait_for, trusted_root


class ConnectTests(unittest.TestCase):
    def test_frame(self):
        fields = ["my wifi", "pässword", "https://example.org/hook", "example", "-----BEGIN CERTIFICATE-----"]
        stream = BytesIO(frame("Direct", *fields))
        self.assertEqual(stream.read(4), b"BL1D")
        for field in fields:
            length = int.from_bytes(stream.read(2), "big")
            self.assertEqual(stream.read(length).decode(), field)
        self.assertEqual(stream.read(), b"")
        fields[2] = "https://example.org"
        self.assertTrue(frame("TwoWay", *fields).startswith(b"BL1R"))
        for index, value in [(0, "a"*33), (1, "a"*65), (3, "bad\r\nheader"),
                             (3, ""), (4, "PRIVATE KEY"), (2, "http://no")]:
            bad = fields.copy()
            bad[index] = value
            with self.assertRaises(ValueError):
                frame("TwoWay", *bad)

    def test_endpoint(self):
        for url in ("http://plain", "https://a@b", "https://", "https://a b",
                    "https://example.org#fragment", "https://test\n.host", "https://host?q"):
            with self.assertRaises(ValueError):
                target(url, False)
        self.assertEqual(target("https://a.b/hook?foo=1", False), ("a.b", 443))
        self.assertEqual(target("https://a.b:8443/", True), ("a.b", 8443))
        with self.assertRaises(ValueError):
            target("https://a.b/hook", True)

    def test_private_data_and_ambiguous_origins(self):
        for url in ("https://host:/", "https://example..org/", "https://host:00080/",
                    "https://host:synthetic/", "https://host:99999/", "https://host?"):
            with self.assertRaises(ValueError) as err:
                target(url, False)
            self.assertNotIn("synthetic", str(err.exception))
        with tempfile.TemporaryDirectory() as td, patch("tools.connect.socket.create_connection") as sock:
            ca = Path(td) / "root.pem"
            block = "-----BEGIN CERTIFICATE-----\nQUJD\n-----END CERTIFICATE-----\n"
            for text in ("extra " + block, block * 2, block + "extra", block + " " * 4096):
                ca.write_text(text)
                with self.assertRaises(ValueError):
                    trusted_root("example.invalid", 443, ca)
            sock.assert_not_called()

    def test_screen_and_mode(self):
        self.assertEqual(display(b"\x1b[31mHi\x07\n"), "[31mHi\n")
        class Port:
            def read_until(self, *args, **kwargs):
                return b"BotLink/1 Direct READY\r\n"
        wait_for(Port(), b"BotLink/1 Direct READY", 1)
        with self.assertRaises(ValueError):
            wait_for(Port(), b"BotLink/1 TwoWay READY", 1)

class BootTests(unittest.TestCase):
    def test_fragment_and_saved(self):
        class Port:
            lines = iter([b"ct READY\r\n", b"BotLink/1 Direct SAVED\n",
                          b"BotLink/1 Direct SAVED\n", b"BotLink/1 Direct READY\r\n"])
            sent = b""

            def write(self, payload):
                self.sent += payload

            def read_until(self, *args, **kwargs):
                return next(self.lines)
        port = Port()
        wait_for(port, b"BotLink/1 Direct READY", 1)
        self.assertEqual(port.sent, b"!")

    def test_secure_save(self):
        data = frame("TwoWay", "Network", "test-password", "https://example.org",
                     "test-token", "-----BEGIN CERTIFICATE-----", save=True)
        self.assertEqual(data[:4], b"BL2R")
