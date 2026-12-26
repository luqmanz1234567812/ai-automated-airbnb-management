"""SQLite storage: reservations, cleanings, guest messages, outbox, activity log."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS reservations (
    uid TEXT PRIMARY KEY, property_id TEXT, start TEXT, end TEXT,
    summary TEXT, details_url TEXT, phone_last4 TEXT,
    status TEXT DEFAULT 'active', first_seen TEXT, last_seen TEXT
);
CREATE TABLE IF NOT EXISTS cleanings (
    id INTEGER PRIMARY KEY AUTOINCREMENT, reservation_uid TEXT UNIQUE,
    property_id TEXT, date TEXT, cleaner TEXT, same_day_turnover INTEGER,
    status TEXT DEFAULT 'scheduled', notified INTEGER DEFAULT 0, reminded INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, email_id TEXT UNIQUE, thread TEXT,
    property_id TEXT, guest_name TEXT, direction TEXT, body TEXT,
    category TEXT, confidence REAL, status TEXT, note TEXT, created TEXT
);
CREATE TABLE IF NOT EXISTS outbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT, to_addr TEXT, subject TEXT, body TEXT,
    kind TEXT, sent INTEGER, created TEXT
);
CREATE TABLE IF NOT EXISTS log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, kind TEXT, text TEXT
);
"""


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class DB:
    def __init__(self, path: str | Path):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def q(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        return self.conn.execute(sql, args).fetchall()

    def x(self, sql: str, args: tuple = ()) -> int:
        cur = self.conn.execute(sql, args)
        self.conn.commit()
        return cur.lastrowid

    def log(self, kind: str, text: str) -> None:
        self.x("INSERT INTO log (ts, kind, text) VALUES (?,?,?)", (now(), kind, text))
        print(f"[{kind}] {text}")
