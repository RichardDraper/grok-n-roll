# SPDX-License-Identifier: MIT
"""ASGI relay for a controlled fleet. Run on loopback behind the supplied proxy."""
import argparse
import asyncio
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit

import httpx
import uvicorn

from relay import NAME, ROUTE, Refused, Store, capabilities

TEXT = re.compile(r'text/plain[ \t]*(?:;[ \t]*charset[ \t]*=[ \t]*(?:utf-8|"utf-8"))?', re.I | re.ASCII)
LOG = logging.getLogger("uvicorn.error")


def https(value, origin=False):
    if (not isinstance(value, str) or not value.startswith("https://") or len(value) > 4096 or
            any(ord(c) <= 32 or ord(c) >= 127 or c in "#@\\" for c in value)):
        raise ValueError
    parsed = urlsplit(value)
    if (not parsed.hostname or parsed.netloc.endswith(":") or parsed.port == 0
            or any(not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", part)
                   for part in parsed.hostname.split("."))):
        raise ValueError
    if origin and (parsed.path not in ("", "/") or "?" in value):
        raise ValueError
    return value.rstrip("/") if origin else value


def unique(items):
    if len(dict(items)) != len(items):
        raise ValueError
    return dict(items)


def load_config(path):
    if path.is_symlink() or path.stat().st_mode & 0o077:
        raise ValueError
    config = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    if set(config) != {"origin", "owners"}:
        raise ValueError
    routes, urls = {}, set()
    for owner, routines in config["owners"].items():
        for name, route in routines.items():
            if not NAME.fullmatch(owner) or not NAME.fullmatch(name) or set(route) != {"url", "key"}:
                raise ValueError
            url, key = https(route["url"]), route["key"]
            canonical = str(httpx.URL(url))
            if canonical in urls or not re.fullmatch(r"[A-Za-z0-9._~+/-]{1,4096}={0,2}", key):
                raise ValueError
            urls.add(canonical)
            routes[owner, name] = url, key
    if not routes:
        raise ValueError
    return https(config["origin"], origin=True), routes


class Application:
    def __init__(self, store, origin, routes, transport=None):
        self.store, self.origin, self.routes = store, origin, routes
        self.transport = transport  # Tests supply an in-process HTTPX mock.
        self.wakeup = asyncio.Event()

    async def deliver(self, job):
        route = self.routes.get((job.owner, job.routine))
        if not route:
            await asyncio.to_thread(self.store.rejected, job)
            return
        url, key = route
        payload = {"request_id": job.request_id, "text": job.text,
                   "device_id": job.device, "capabilities": list(job.capabilities),
                   "reply_url": self.origin + "/v1/replies/" + job.request_id,
                   "reply_token": job.reply_token}
        # Isolate cookies by delivery. Never send keys through environment proxies or redirects.
        try:
            async with asyncio.timeout(12), httpx.AsyncClient(
                    trust_env=False, follow_redirects=False, timeout=8, transport=self.transport) as client:
                async with client.stream("POST", url, json=payload,
                                         headers={"Authorization": "Bearer " + key}) as response:
                    code = response.status_code
        except (TimeoutError, httpx.HTTPError):
            LOG.warning("Webhook outcome unknown. Waiting for callback without retry.")
            return
        if 300 <= code < 500 and code not in (408, 425):
            await asyncio.to_thread(self.store.rejected, job)
            LOG.warning("Webhook declined (HTTP %d). Check the configured trigger.", code)
        elif code != 200:
            LOG.warning("Webhook outcome uncertain (HTTP %d). Waiting for callback.", code)

    async def worker(self):
        while True:
            try:
                self.wakeup.clear()
                job = await asyncio.to_thread(self.store.claim)
                if job:
                    await self.deliver(job)
                else:
                    try:
                        await asyncio.wait_for(self.wakeup.wait(), 5)
                    except TimeoutError:
                        pass
            except Exception:
                LOG.error("Dispatch failed. Check local storage and configuration.")
                await asyncio.sleep(2)

    async def cleaner(self):
        while True:
            try:
                await asyncio.to_thread(self.store.prune)
            except sqlite3.Error:
                LOG.error("Cannot clean expired jobs.")
            await asyncio.sleep(30)

    async def lifespan(self, receive, send):
        await receive()
        tasks = [asyncio.create_task(self.worker()) for _ in range(3)]
        tasks.append(asyncio.create_task(self.cleaner()))
        try:
            await send({"type": "lifespan.startup.complete"})
            await receive()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        await send({"type": "lifespan.shutdown.complete"})

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.lifespan(receive, send)
        if scope["type"] != "http":
            return
        try:
            async with asyncio.timeout(10):
                status, content = await self.request(scope, receive)
        except Refused as error:
            status, content = error.args[0], b""
        except TimeoutError:
            status, content = 408, b""
        except (sqlite3.Error, OSError):
            status, content = 503, b""
            LOG.error("Storage unavailable.")
        except Exception:
            status, content = 500, b""
            LOG.error("Request processing failed.")
        headers = [(b"cache-control", b"no-store")]
        if status != 204:
            headers.extend([(b"content-length", str(len(content)).encode()),
                            (b"content-type", b"text/plain; charset=utf-8")])
        if status == 405:
            methods = b"POST" if scope["path"].startswith("/v1/replies/") else b"GET, POST"
            headers.append((b"allow", methods))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": content})

    async def request(self, scope, receive):
        path, method = scope["path"], scope["method"]
        match = ROUTE.fullmatch(path)
        if not match or scope.get("query_string") or scope.get("raw_path", path.encode()) != path.encode():
            raise Refused(404)
        kind, job_id = match.groups()
        callback = kind == "replies"
        if method not in ("POST", "GET") or (callback and method != "POST"):
            raise Refused(405)

        def single(name, default="", code=400):
            items = [v for k, v in scope["headers"] if k.lower() == name]
            if len(items) > 1 or (items and not items[0].isascii()):
                raise Refused(code)
            return items[0].decode() if items else default

        auth = single(b"authorization", code=401)
        if not re.fullmatch(r"Bearer [a-zA-Z0-9_-]{43}", auth):
            raise Refused(401)
        token = auth[7:]
        if any(k.lower() in (b"content-encoding", b"transfer-encoding") for k, _ in scope["headers"]):
            raise Refused(400)
        if method == "GET":
            if single(b"content-length", "0") != "0":
                raise Refused(400)
            return await asyncio.to_thread(self.store.get, token, job_id)

        await asyncio.to_thread(self.store.preflight, token, job_id, callback)
        length = single(b"content-length")
        if not re.fullmatch(r"[1-9][0-9]{0,7}", length):
            raise Refused(400)
        if int(length) > (2048 if callback else 1024):
            raise Refused(413)
        if not TEXT.fullmatch(single(b"content-type", code=415)):
            raise Refused(415)
        try:
            caps = capabilities(single(b"x-botlink-capabilities"))
        except ValueError:
            raise Refused(400) from None
        body = bytearray()
        while True:
            event = await receive()
            if event["type"] != "http.request":
                raise Refused(400)
            body.extend(event.get("body", b""))
            if len(body) > int(length):
                raise Refused(400)
            if not event.get("more_body"):
                break
        if len(body) != int(length) or b"\0" in body:
            raise Refused(400)
        try:
            text = body.decode()
        except UnicodeDecodeError:
            raise Refused(400) from None
        if callback:
            await asyncio.to_thread(self.store.answer, token, job_id, bytes(body))
            return 204, b""
        status = await asyncio.to_thread(self.store.submit, token, job_id, text, caps, self.routes)
        self.wakeup.set()
        return status, b""


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or not args.db.is_file():
        parser.error("Register a device first and use a port from 1 to 65535")
    try:
        origin, routes = load_config(args.config)
        store = Store(args.db)
        if any((row["owner"], row["routine"]) not in routes
               for row in store.devices() if row["active"]):
            parser.error("An active device references an unconfigured routine")
    except (OSError, ValueError, TypeError, KeyError, AttributeError, sqlite3.Error):
        parser.error("Invalid private configuration or database. See README.md.")
    uvicorn.run(Application(store, origin, routes), host="127.0.0.1", port=args.port, workers=1,
                http="h11", ws="none", lifespan="on", proxy_headers=False, access_log=False,
                server_header=False, limit_concurrency=64, timeout_keep_alive=3,
                timeout_graceful_shutdown=15, h11_max_incomplete_event_size=8192)


if __name__ == "__main__":
    main()
