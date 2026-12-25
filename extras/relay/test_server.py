# SPDX-License-Identifier: MIT
"""In-process HTTPS mocks. Optional dependencies live in requirements.txt."""
import asyncio
import importlib.util
import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest

from relay import Store

LIVE = (sys.version_info >= (3, 11) and importlib.util.find_spec("httpx") is not None
        and importlib.util.find_spec("uvicorn") is not None)
if LIVE:
    import httpx
    import uvicorn
    from server import Application, load_config

ID = "01" * 16
JOB = "/v1/jobs/" + ID
REPLY = "/v1/replies/" + ID
ORIGIN = "https://relay.example.org"


@unittest.skipUnless(LIVE, "Install the optional Python 3.11+ relay requirements for ASGI tests")
class ServerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = Store(self.root / "private.sqlite3")
        self.key = self.db.register("alice", "panel", "brief", "button,led,display")
        self.headers = {"authorization": "Bearer " + self.key, "content-type": "text/plain; charset=utf-8"}
        self.codes, self.requests = [200], []
        routes = {("alice", "brief"): ("https://bot.example.org/trigger", "test-key")}
        self.app = Application(self.db, ORIGIN, routes, httpx.MockTransport(self.fake))
        self.client = httpx.AsyncClient(base_url=ORIGIN, transport=httpx.ASGITransport(app=self.app),
                                        trust_env=False)
        self.addAsyncCleanup(self.client.aclose)

    async def fake(self, request):
        self.requests.append(request)
        code = self.codes.pop()
        if code == "timeout":
            raise httpx.ReadTimeout("Simulated uncertainty")
        return httpx.Response(code, headers={"Location": "https://unexpected.example.org/"})

    async def send(self, path=JOB, data=b"Hello", headers=None):
        response = await self.client.post(path, content=data, headers=headers or self.headers)
        return response.status_code

    async def get(self):
        return await self.client.get(JOB, headers=self.headers)

    async def test_real_worker_contract(self):
        incoming, outgoing = asyncio.Queue(), asyncio.Queue()
        await incoming.put({"type": "lifespan.startup"})
        task = asyncio.create_task(self.app({"type": "lifespan"}, incoming.get, outgoing.put))
        try:
            self.assertEqual((await asyncio.wait_for(outgoing.get(), 2))["type"], "lifespan.startup.complete")
            headers = {**self.headers, "X-BotLink-Capabilities": "button,led,display"}
            self.assertEqual(await self.send(headers=headers), 202)
            self.assertEqual(await self.send(headers=headers), 202)
            self.assertEqual((await self.get()).status_code, 202)
            for _ in range(200):
                if self.requests:
                    break
                await asyncio.sleep(.01)
            request, = self.requests
            self.assertEqual(request.headers["authorization"], "Bearer test-key")
            payload = json.loads(request.content)
            self.assertEqual(payload["text"], "Hello")
            self.assertEqual(payload["device_id"], "panel")
            self.assertEqual(payload["capabilities"], ["button", "display", "led"])
            self.assertEqual(payload["request_id"], ID)
            self.assertEqual(payload["reply_url"], ORIGIN + REPLY)
            self.assertNotIn(self.key, str(payload))
            self.assertEqual(await self.send(REPLY), 401)
            auth = {**self.headers, "authorization": "Bearer " + payload["reply_token"]}
            self.assertEqual(await self.send(REPLY, b"z"*2049, auth), 413)
            message = "Olá!".encode()
            done = await self.client.post(REPLY, headers=auth, content=message)
            self.assertEqual(done.status_code, 204)
            self.assertNotIn("content-length", done.headers)
            self.assertEqual(done.content, b"")
            self.assertEqual(await self.send(REPLY, b"again", auth), 409)
            result = await self.get()
            self.assertEqual((result.status_code, result.content), (200, message))
            self.assertEqual(int(result.headers["content-length"]), len(message))
            self.assertEqual(result.headers["content-type"], "text/plain; charset=utf-8")
        finally:
            await incoming.put({"type": "lifespan.shutdown"})
            await asyncio.wait_for(task, 2)

    async def test_loopback_uvicorn_wire(self):
        config = uvicorn.Config(self.app, http="h11", ws="none", access_log=False,
                                log_config=None, proxy_headers=False, lifespan="on")
        service = uvicorn.Server(config)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            url = "http://127.0.0.1:%d" % sock.getsockname()[1]
            task = asyncio.create_task(service.serve(sockets=[sock]))
            try:
                for _ in range(200):
                    if service.started:
                        break
                    await asyncio.sleep(.01)
                self.assertTrue(service.started)
                async with httpx.AsyncClient(base_url=url, timeout=3, trust_env=False) as client:
                    accepted = await client.post(JOB, headers=self.headers, content=b"wire check")
                    self.assertEqual(accepted.status_code, 202)
                    for _ in range(200):
                        if self.requests:
                            break
                        await asyncio.sleep(.01)
                    request, = self.requests
                    token = json.loads(request.content)["reply_token"]
                    callback = {**self.headers, "authorization": "Bearer " + token}
                    done = await client.post(REPLY, headers=callback, content=b"wire reply")
                    self.assertEqual(done.status_code, 204)
                    self.assertNotIn("content-length", done.headers)
                    response = await client.get(JOB, headers=self.headers)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.headers["content-length"], "10")
                    self.assertEqual(response.content, b"wire reply")
            finally:
                service.should_exit = True
                await asyncio.wait_for(task, timeout=3)

    async def test_uncertain_then_late_callback(self):
        self.codes = ["timeout"]
        self.assertEqual(await self.send(), 202)
        job = self.db.claim()
        await self.app.deliver(job)
        self.assertEqual((await self.get()).status_code, 202)
        self.assertEqual(await self.send(), 202)
        self.assertIsNone(self.db.claim())
        self.db.answer(job.reply_token, ID, b"late")
        self.assertEqual((await self.get()).content, b"late")

    async def test_redirect_not_followed(self):
        self.codes = [302]
        self.assertEqual(await self.send(), 202)
        await self.app.deliver(self.db.claim())
        self.assertEqual(len(self.requests), 1)
        self.assertEqual((await self.get()).status_code, 502)

    async def test_headers_methods_and_sizes(self):
        auth = self.headers["authorization"]
        headers = list(self.headers.items()) + [("content-length", "5")]
        self.assertEqual(await self.send(headers={"authorization": auth}), 415)
        self.assertEqual(await self.send(headers={"content-type": "text/plain"}), 401)
        for k, value, status in (("authorization", auth, 401), ("content-type", "text/plain", 415),
                                 ("content-length", "5", 400), ("transfer-encoding", "chunked", 400)):
            self.assertEqual(await self.send(headers=headers + [(k, value)]), status)
        for value in ("text/plain; charset=ascii", "text/plain; charset=utf-8; charset=utf-8",
                      "text/plain,text/plain", "text/html"):
            self.assertEqual(await self.send(headers={**self.headers, "content-type": value}), 415)
        for caps, code in (("other", 403), ("foo,,bar", 400), ("Display", 400)):
            self.assertEqual(await self.send(headers={**self.headers, "X-BotLink-Capabilities": caps}), code)
        self.assertEqual((await self.client.get(REPLY)).status_code, 405)
        self.assertEqual((await self.client.delete(JOB)).status_code, 405)
        self.assertEqual(await self.send(JOB + "?query=1"), 404)
        self.assertEqual(await self.send(data=b"\0"), 400)
        self.assertEqual(await self.send(data=b"\xff"), 400)
        self.assertEqual(await self.send(data=b"x" * 1025), 413)
        self.assertEqual(await self.send(data=b"x" * 1024), 202)

    async def test_revoke_during_callback_body(self):
        self.assertEqual(await self.send(), 202)
        job = self.db.claim()
        auth = {**self.headers, "authorization": "Bearer " + job.reply_token}
        async def body():
            self.db.manage("alice", "panel", "revoke")
            yield b"ok"
        self.assertEqual(await self.send(REPLY, body(), {**auth, "content-length": "2"}), 401)
        self.assertEqual((await self.get()).status_code, 401)

    async def test_private_configuration(self):
        path = self.root / "relay.json"
        route = {"url": "https://bot.example.org/trigger", "key": "test-key"}
        config = {"origin": ORIGIN, "owners": {"alice": {"brief": route}}}
        path.write_text(json.dumps(config))
        path.chmod(0o600)
        self.assertEqual(load_config(path)[0], ORIGIN)
        for field, value in (("url", "http://plain.example.org"), ("key", "Bearer key"),
                             ("url", "https://user@bot.example.org"), ("key", "line\nbreak")):
            config["owners"]["alice"]["brief"] = {**route, field: value}
            path.write_text(json.dumps(config))
            with self.assertRaises(ValueError):
                load_config(path)
        config["owners"] = {"alice": {"brief": route}, "bob": {"other": route}}
        path.write_text(json.dumps(config))
        with self.assertRaises(ValueError):
            load_config(path)


if __name__ == "__main__":
    unittest.main()
