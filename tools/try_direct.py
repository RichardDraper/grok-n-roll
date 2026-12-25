#!/usr/bin/env python3
"""A one-button Grok Bot test. Dry by default. No hardware or third-party modules."""
import argparse
import getpass
import http.client
import json
import secrets
import ssl
import sys
import warnings
from urllib.parse import urlsplit
try:
    from .connect import target
except ImportError:
    from connect import target


def payload():
    return {"text": "Give me one surprising fact about the ocean in a sentence.",
            "request_id": secrets.token_hex(16), "capabilities": ["button", "led"]}


def deliver(url, key, message, connection=http.client.HTTPSConnection):
    host, port = target(url, False)
    if not key or not key.isascii() or any(ord(c) < 33 or ord(c) > 126 for c in key):
        raise ValueError("Use only the routine key")
    parsed = urlsplit(url)
    path = (parsed.path or "/") + ("?" + parsed.query if parsed.query else "")
    conn = connection(host, port, context=ssl.create_default_context(), timeout=12)
    try:
        conn.request("POST", path, body=json.dumps(message).encode(),
                     headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
        return conn.getresponse().status
    finally:
        conn.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    ap.add_argument("--live", action="store_true", help="offer to send one real routine trigger")
    args = ap.parse_args()
    message = payload()
    print("DeskButton sample", json.dumps(message, indent=2))
    if not args.live:
        print("Preview only. No connection was made.")
        return
    if not sys.stdin.isatty():
        ap.error("Run locally in a private terminal.")
    warnings.simplefilter("error", getpass.GetPassWarning)
    try:
        url = getpass.getpass("Routine HTTPS URL (hidden): ").strip()
        host, port = target(url, False)
        print(f"Destination {host}:{port}. Your Bot may use paid usage or connected tools.")
        print("Check this is the host from your Bot's own webhook panel and a read-only routine.")
        if input("Type SEND to trigger it exactly once: ") != "SEND":
            return
        key = getpass.getpass("Raw webhook key (hidden): ").strip()
        code = deliver(url, key, message)
    except (EOFError, KeyboardInterrupt):
        print("Interrupted. Check Bot chat before retrying.")
        return
    except (OSError, ValueError, http.client.HTTPException, getpass.GetPassWarning):
        ap.error("No acknowledgement confirmed. Check the URL, terminal and Bot chat before retrying.")
    if code == 200:
        print("Webhook accepted. Check Bot chat for request", message["request_id"])
    else:
        ap.error(f"HTTP {code}. Check the trigger and run history. No automatic retry.")


if __name__ == "__main__":
    main()
