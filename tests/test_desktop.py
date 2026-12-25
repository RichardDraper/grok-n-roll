from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile
import unittest

from tools.try_direct import deliver, payload
from tools.update import ROOT as UPDATE_ROOT, build_firmware, sign, parse


class LaptopTests(unittest.TestCase):
    def test_one_post_no_redirects(self):
        requests = []
        class Fake:
            def __init__(self, host, port, context, timeout):
                self.host = host
                assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED

            def request(self, method, path, body, headers):
                requests.append((self.host, method, path, body, headers))

            def getresponse(self):
                return type("Response", (), {"status": 302})

            def close(self):
                pass
        self.assertEqual(deliver("https://test.invalid/post?abc", "dummy", payload(), Fake), 302)
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0][:3], ("test.invalid", "POST", "/post?abc"))
        self.assertIn(b"request_id", requests[0][3])
        self.assertEqual(requests[0][4]["Authorization"], "Bearer dummy")
        with self.assertRaises(ValueError):
            deliver("http://test.invalid", "dummy", payload(), Fake)
        self.assertEqual(len(requests), 1)


@unittest.skipUnless(shutil.which("openssl"), "Requires OpenSSL CLI")
class PackageTests(unittest.TestCase):
    def test_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            private, public = Path(tmp) / "test.pem", Path(tmp) / "test.pub"
            subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt",
                            "ec_paramgen_curve:P-256", "-out", private], check=True)
            subprocess.run(["openssl", "pkey", "-in", private, "-pubout", "-out", public], check=True)
            sample = bytes([0xe9]) + b"example binary" * 100
            data = sign(sample, "esp32s3", "DeskButton", 7, private, public)
            self.assertEqual(parse(data, public), ("esp32s3", "DeskButton", 7, sample))
            for pos in [47, 95, len(data) - 1]:
                changed = bytearray(data)
                changed[pos] ^= 1
                with self.assertRaises(ValueError):
                    parse(bytes(changed), public)
            with self.assertRaises(ValueError):
                parse(data[:-1], public)

    def test_different_signer_and_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for tag in ("first", "second"):
                subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt",
                                "ec_paramgen_curve:P-256", "-out", root / tag], check=True)
                subprocess.run(["openssl", "pkey", "-in", root / tag, "-pubout",
                                "-out", root / (tag + ".pub")], check=True)
            sample = bytes([0xe9]) + b"sample data"
            data = sign(sample, "esp32", "Direct", 1, root / "first", root / "first.pub")
            with self.assertRaises(ValueError):
                parse(data, root / "second.pub")
            for bad in (data + b"extra", data[:4], data.replace(b"Direct", b"TwoWay", 1)):
                with self.assertRaises(ValueError):
                    parse(bad, root / "first.pub")

    def test_build_rejects_in_tree_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            private, public = Path(tmp) / "test.pem", Path(tmp) / "test.pub"
            subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt",
                            "ec_paramgen_curve:P-256", "-out", private], check=True)
            subprocess.run(["openssl", "pkey", "-in", private, "-pubout", "-out", public], check=True)
            args = type("Args", (), {
                "build": 1, "public": public, "out": UPDATE_ROOT / "should-not-exist",
                "app": "Direct", "board": "esp32", "cdc": False
            })()
            with self.assertRaises(ValueError):
                build_firmware(args)
