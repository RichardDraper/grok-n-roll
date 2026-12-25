#!/usr/bin/env python3
"""Demonstrate the device protocol locally, with a temporary echo instead of a Bot."""
import http.client
from pathlib import Path
import secrets
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "extras" / "relay"))
from relay import Relay


def main():
    token = secrets.token_hex(32)
    path = "/v1/jobs/" + secrets.token_hex(16)
    headers = {"Authorization": "Bearer " + token, "Content-Type": "text/plain; charset=utf-8"}
    message = "Is there enough wind to go foiling?"

    with Relay(("127.0.0.1", 0), token) as server:
        thread = threading.Thread(target=server.serve_forever, args=(.05,), daemon=True)
        thread.start()
        try:
            print("Local simulation. No Grok account or hardware is used.")
            for method, data, status in (("POST", message.encode(), 202), ("GET", None, 200)):
                client = http.client.HTTPConnection(*server.server_address, timeout=3)
                try:
                    client.request(method, path, data, headers)
                    result = client.getresponse()
                    body = result.read().decode()
                    if result.status != status:
                        raise SystemExit("Unexpected HTTP status " + str(result.status))
                    print(f"{method} {status}  {body or message}")
                finally:
                    client.close()
            if body != "Echo: " + message:
                raise SystemExit("Echo did not match")
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
