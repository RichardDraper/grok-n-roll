"""Hardware-free checks. All build and upload subprocesses are mocked."""
import http.client
import json
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

import installer


class InstallerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = installer.Local()
        cls.worker = threading.Thread(target=cls.app.serve_forever, args=(0.02,), daemon=True)
        cls.worker.start()

    @classmethod
    def tearDownClass(cls):
        cls.app.shutdown()
        cls.worker.join()
        cls.app.server_close()

    def exchange(self, method, path, data=None, **extra):
        conn = http.client.HTTPConnection(*self.app.server_address, timeout=2)
        headers = {"Origin": self.app.origin, "X-Local-Session": self.app.csrf,
                   "Content-Type": "application/json", **extra}
        try:
            conn.request(method, path, json.dumps(data) if data is not None else None, headers)
            reply = conn.getresponse()
            raw = reply.read()
            return reply.status, raw if method == "GET" else json.loads(raw)
        finally:
            conn.close()

    def test_loopback(self):
        self.assertEqual(self.app.server_address[0], "127.0.0.1")
        for name in ("/", "/app.js", "/style.css"):
            status, raw = self.exchange("GET", name)
            self.assertEqual(status, 200)
            if name == "/":
                self.assertIn(self.app.csrf.encode(), raw)
        self.assertEqual(self.exchange("GET", "/installer.py")[0], 404)
        self.assertEqual(self.exchange("GET", "/", Host="example.invalid")[0], 403)
        for override in [{"Origin": "null"}, {"Origin": "http://example.invalid"},
                         {"X-Local-Session": "expired"}, {"Host": "localhost"}]:
            self.assertEqual(self.exchange("POST", "/api/status", {}, **override)[0], 403)

    @patch("installer.ports", return_value={"/dev/ttyUSB0": ("serial", "1", "board")})
    @patch("installer.build")
    def test_selections_and_confirmation(self, build, ports):
        named = {"board": "esp32s3", "sketch": "TwoWay"}
        upload = dict(named, port="/dev/ttyUSB0")
        for change in [{"board": "other"}, {"sketch": "other"}, {"flags": ""}, {"arg": 1}]:
            self.assertEqual(self.exchange("POST", "/api/build", {**named, **change})[0], 400)
        self.assertEqual(self.exchange("POST", "/api/prepare", dict(upload, port="COM1"))[0], 400)
        self.assertEqual(self.exchange("POST", "/api/upload", upload)[0], 400)
        self.assertEqual(self.exchange("POST", "/api/build", {"board": "X" * 530})[0], 400)
        build.assert_not_called()
        for change, status in [({"sketch": "Direct"}, 400), ({}, 200)]:
            code, approval = self.exchange("POST", "/api/prepare", upload)
            self.assertEqual(code, 200)
            payload = {**upload, **approval, **change}
            self.assertEqual(self.exchange("POST", "/api/upload", payload)[0], status)
            self.assertEqual(self.exchange("POST", "/api/upload", payload)[0], 400)
        build.assert_called_once_with("esp32s3", "TwoWay", "/dev/ttyUSB0", ports.return_value["/dev/ttyUSB0"])

    @patch("installer.cli", return_value="arduino-cli")
    @patch("installer.ports", return_value={"COM9": ("local", "2", "test")})
    def test_temporary_build_and_port_recheck(self, ports, cli):
        paths = []

        def check(tool, args, directory, timeout):
            self.assertEqual(tool, "arduino-cli")
            self.assertEqual(args[0], "compile")
            self.assertIn("esp32:esp32:esp32s3:CDCOnBoot=cdc", args)
            self.assertTrue((Path(args[-1]) / "Offline.ino").is_file())
            self.assertNotIn("--upload", args)
            paths.append(directory)

        with patch("installer.run", side_effect=check):
            with self.assertRaises(installer.Problem):
                installer.build("esp32s3-cdc", "Offline", "COM9", ("different",))
        self.assertEqual(len(paths), 1)
        self.assertFalse(paths[0].exists())
