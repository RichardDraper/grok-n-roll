# SPDX-License-Identifier: MIT
"""SQLite relay storage, device administration and loopback echo for the desktop demo."""
import argparse
import hashlib
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

TTL = 600
DEVICE_MAX = 200
ROUTINE_HOUR, OWNER_HOUR, OWNER_MINUTE = 200, 300, 30
NAME = re.compile(r"[a-z0-9_-]{1,32}")
ROUTE = re.compile(r"/v1/(jobs|replies)/([0-9a-f]{32})")


def digest(text):
    return hashlib.sha256(text.encode()).digest()


def capabilities(value):
    if not value:
        return ()
    parts = value.split(",")
    if (len(value) > 128
            or any(not NAME.fullmatch(part) for part in parts)):
        raise ValueError("Expected comma-separated capability IDs")
    return tuple(sorted(set(parts)))


class Refused(Exception):
    """Numeric HTTP status. Never include secrets in an exception."""


@dataclass(frozen=True)
class Delivery:
    owner: str
    device: str
    routine: str
    request_id: str
    text: str
    capabilities: tuple
    reply_token: str


class Store:
    """One transaction per operation. No network I/O within a transaction."""
    def __init__(self, filename, clock=time.time):
        self.path = Path(filename)
        self.clock = clock
        if self.path.is_symlink() or (self.path.exists() and self.path.stat().st_mode & 0o077):
            raise ValueError("Use a private database file, mode 0600")
        if not self.path.exists():
            os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600))
        with self.transaction(write=False) as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS devices (
                    owner TEXT, device TEXT, routine TEXT, token BLOB UNIQUE, allowed TEXT,
                    per_minute INTEGER, per_hour INTEGER, submit INTEGER, receive INTEGER,
                    PRIMARY KEY (owner, device));
                CREATE TABLE IF NOT EXISTS jobs (
                    owner TEXT, device TEXT, id TEXT, routine TEXT, created REAL,
                    charged REAL, fingerprint BLOB, capabilities TEXT, question TEXT,
                    callback BLOB UNIQUE, reply BLOB, state TEXT,
                    PRIMARY KEY (owner, device, id));
                CREATE INDEX IF NOT EXISTS quota ON jobs(owner, charged);
                CREATE INDEX IF NOT EXISTS pending ON jobs(state, created);
            """)

    @contextmanager
    def transaction(self, write=True):
        db = sqlite3.connect(self.path, timeout=3, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            with db:
                if write:
                    db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()

    def register(self, owner, device, routine, allow="", per_minute=5, per_hour=60,
                 submit=True, receive=True):
        if not all(NAME.fullmatch(x) for x in (owner, device, routine)):
            raise ValueError("Use lowercase names with 1–32 letters, digits, hyphens or underscores")
        if not (1 <= per_minute <= OWNER_MINUTE and 1 <= per_hour <= DEVICE_MAX):
            raise ValueError("Use device limits between 1–30/minute and 1–200/hour")
        token = secrets.token_urlsafe(32)
        with self.transaction() as db:
            db.execute("INSERT INTO devices VALUES (?,?,?,?,?,?,?,?,?)",
                       (owner, device, routine, digest(token), ",".join(capabilities(allow)),
                        per_minute, per_hour, int(submit), int(receive)))
        return token

    def manage(self, owner, device, action):
        if action not in ("rotate", "revoke", "pause", "resume"):
            raise ValueError("Unknown device action")
        token = secrets.token_urlsafe(32) if action == "rotate" else None
        with self.transaction() as db:
            if action in ("pause", "resume"):
                cursor = db.execute("""UPDATE devices SET submit=?
                                     WHERE owner=? AND device=? AND token IS NOT NULL""",
                                    (int(action == "resume"), owner, device))
            else:
                cursor = db.execute("""UPDATE devices SET token=?
                                     WHERE owner=? AND device=? AND token IS NOT NULL""",
                                    (digest(token) if token else None, owner, device))
            if not cursor.rowcount:
                raise ValueError("Unknown or revoked device")
            if action == "revoke":
                db.execute("""UPDATE jobs SET state='closed', question=NULL, callback=NULL,
                              reply=NULL WHERE owner=? AND device=?""", (owner, device))
        return token

    def devices(self):
        with self.transaction(False) as db:
            return db.execute("""SELECT owner, device, routine, allowed, per_minute, per_hour,
                                 submit, receive, token IS NOT NULL AS active FROM devices
                                 ORDER BY owner,device""").fetchall()

    def _device(self, db, token, permission):
        row = db.execute("SELECT * FROM devices WHERE token=?", (digest(token),)).fetchone()
        if not row:
            raise Refused(401)
        if not row[permission]:
            raise Refused(403)
        return row

    def _callback(self, db, token, job_id):
        row = db.execute("SELECT rowid,state FROM jobs WHERE callback=? AND id=? AND created>?",
                         (digest(token), job_id, self.clock() - TTL)).fetchone()
        if not row:
            raise Refused(401)
        if row["state"] == "done":
            raise Refused(409)
        if row["state"] != "sent":
            raise Refused(401)
        return row

    def preflight(self, token, job_id, callback):
        with self.transaction(False) as db:
            if callback:
                self._callback(db, token, job_id)
            else:
                self._device(db, token, "submit")

    def submit(self, token, job_id, text, caps, routines):
        """Check scope, deduplicate and charge quota in one locked transaction."""
        with self.transaction() as db:
            device = self._device(db, token, "submit")
            owner, name, routine = device["owner"], device["device"], device["routine"]
            if (owner, routine) not in routines or not set(caps).issubset(capabilities(device["allowed"])):
                raise Refused(403)
            now = self.clock()
            signature = digest(",".join(caps) + "\0" + text)
            old = db.execute("SELECT * FROM jobs WHERE owner=? AND device=? AND id=?",
                             (owner, name, job_id)).fetchone()
            if old:
                if old["created"] <= now - TTL or old["fingerprint"] != signature:
                    raise Refused(409)
                return 202
            recent = db.execute("SELECT routine,device,charged FROM jobs WHERE owner=? AND charged>?",
                                (owner, now - 3600)).fetchall()
            mine = [row for row in recent if row["device"] == name]
            if (len(recent) >= OWNER_HOUR or len(mine) >= device["per_hour"]
                    or sum(row["routine"] == routine for row in recent) >= ROUTINE_HOUR
                    or sum(row["charged"] > now - 60 for row in recent) >= OWNER_MINUTE
                    or sum(row["charged"] > now - 60 for row in mine) >= device["per_minute"]):
                raise Refused(429)
            db.execute("""INSERT INTO jobs(owner,device,id,routine,created,charged,fingerprint,
                          capabilities,question,state) VALUES (?,?,?,?,?,?,?,?,?,'queued')""",
                       (owner, name, job_id, routine, now, now, signature, ",".join(caps), text))
            return 202

    def claim(self):
        """Commit before sending. Uncertain deliveries are never automatically replayed."""
        with self.transaction() as db:
            now = self.clock()
            # A backlog surviving a restart must not burst past the dispatch caps.
            row = db.execute("""
                SELECT q.rowid,q.* FROM jobs q
                JOIN devices d ON (d.owner,d.device)=(q.owner,q.device)
                WHERE q.state='queued' AND q.created>? AND d.token IS NOT NULL
                AND (SELECT COUNT(*) FROM jobs j WHERE j.state!='queued'
                     AND j.owner=q.owner AND j.charged>?) < ?
                AND (SELECT COUNT(*) FROM jobs j WHERE j.state!='queued'
                     AND j.owner=q.owner AND j.device=q.device AND j.charged>?) < d.per_minute
                ORDER BY q.created,q.rowid LIMIT 1""",
                (now - TTL, now - 60, OWNER_MINUTE, now - 60)).fetchone()
            if not row:
                return None
            token = secrets.token_urlsafe(32)
            db.execute("""UPDATE jobs SET state='sent', question=NULL, callback=?, charged=?
                          WHERE rowid=?""", (digest(token), now, row["rowid"]))
            return Delivery(row["owner"], row["device"], row["routine"], row["id"],
                            row["question"], capabilities(row["capabilities"]), token)

    def rejected(self, delivery):
        with self.transaction() as db:
            db.execute("UPDATE jobs SET state='failed', callback=NULL WHERE callback=? AND state='sent'",
                       (digest(delivery.reply_token),))

    def answer(self, token, job_id, body):
        with self.transaction() as db:
            row = self._callback(db, token, job_id)
            db.execute("UPDATE jobs SET state='done', reply=? WHERE rowid=?", (body, row["rowid"]))

    def get(self, token, job_id):
        with self.transaction(False) as db:
            db.execute("BEGIN")
            device = self._device(db, token, "receive")
            row = db.execute("""SELECT state,reply FROM jobs WHERE owner=? AND device=?
                                AND id=? AND created>?""",
                             (device["owner"], device["device"], job_id, self.clock() - TTL)).fetchone()
            if not row:
                raise Refused(404)
            if row["state"] == "done":
                return 200, row["reply"]
            return (502 if row["state"] == "failed" else 202), b""

    def prune(self):
        with self.transaction() as db:
            now = self.clock()
            db.execute("""UPDATE jobs SET state='closed', question=NULL, reply=NULL, callback=NULL,
                          fingerprint=NULL, capabilities=NULL WHERE created<=? AND state!='closed'""",
                       (now - TTL,))
            db.execute("DELETE FROM jobs WHERE charged<=?", (now - 3600,))


class Echo(BaseHTTPRequestHandler):
    """Local, single-use demonstration only. Live traffic uses server.py."""
    timeout = 3

    def log_message(self, *args):
        pass

    def do_GET(self):
        status, body = 401, b""
        if (self.headers.get_all("Authorization") == ["Bearer " + self.server.token]
                and ROUTE.fullmatch(self.path) and self.path.startswith("/v1/jobs/")):
            if self.command == "POST":
                size = self.headers.get("Content-Length", "")
                status = 400
                if re.fullmatch("[0-9]{1,4}", size) and 1 <= int(size) <= 1024:
                    self.server.last = (self.path, b"Echo: " + self.rfile.read(int(size)))
                    status = 202
            elif self.path == self.server.last[0]:
                status, body = 200, self.server.last[1]
            else:
                status = 404
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    do_POST = do_GET


class Relay(HTTPServer):
    def __init__(self, address, token):
        if address != ("127.0.0.1", 0):
            raise ValueError("The one-job echo requires an ephemeral loopback port")
        self.token, self.last = token, (None, None)
        super().__init__(address, Echo)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("register", "rotate", "revoke", "pause", "resume", "list"):
        cmd = commands.add_parser(action)
        if action != "list":
            cmd.add_argument("owner")
            cmd.add_argument("device")
        if action == "register":
            cmd.add_argument("--routine", required=True)
            cmd.add_argument("--allow", default="")
            cmd.add_argument("--per-minute", type=int, default=5)
            cmd.add_argument("--per-hour", type=int, default=60)
            cmd.add_argument("--submit-only", action="store_true")
    args = parser.parse_args()
    try:
        db = Store(args.db)
        if args.action == "list":
            for row in db.devices():
                print(dict(row))
            return
        if args.action == "register":
            token = db.register(args.owner, args.device, args.routine, args.allow,
                                args.per_minute, args.per_hour, receive=not args.submit_only)
        else:
            token = db.manage(args.owner, args.device, args.action)
        if token:
            print(token)
    except sqlite3.IntegrityError:
        parser.error("Device already registered. Use rotate for an active device.")
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
