"""SQLite baza studija (jedan fajl u /data). Odvojena od Vetrinio baze i ključeva."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager

from . import config

_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS offices (
    id INTEGER PRIMARY KEY,
    slug TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    profile TEXT NOT NULL,              -- JSON profila kanala
    videos_per_day INTEGER NOT NULL DEFAULT 1,
    telegram_chat_id TEXT,
    telegram_code TEXT,                 -- kod za povezivanje (/start KOD)
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    pass_hash TEXT,                     -- NULL dok korisnik ne postavi lozinku preko pozivnice
    office_id INTEGER REFERENCES offices(id),
    is_admin INTEGER NOT NULL DEFAULT 0,
    invite_token TEXT,
    invite_expires TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY,
    office_id INTEGER NOT NULL REFERENCES offices(id),
    status TEXT NOT NULL DEFAULT 'queued',  -- queued, working, review, approved, rejected, failed
    step TEXT,                              -- script, images, voice, render
    topic TEXT,                             -- prijedlog teme (opcionalno)
    script TEXT,                            -- JSON scenarija
    title TEXT,
    video TEXT,                             -- putanja do mp4
    thumb TEXT,
    error TEXT,
    image_source TEXT,                      -- 'pc' ili 'openai'
    openai_images INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS image_tasks (        -- slike koje čeka radnik na tvom računaru
    id INTEGER PRIMARY KEY,
    job_id INTEGER NOT NULL REFERENCES jobs(id),
    idx INTEGER NOT NULL,
    prompt TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',  -- pending, taken, done, failed
    taken_at TEXT,
    path TEXT
);
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT, updated_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE INDEX IF NOT EXISTS jobs_status ON jobs(status);
"""


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(config.DB_PATH, timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    return con


_con: sqlite3.Connection | None = None


def con() -> sqlite3.Connection:
    global _con
    if _con is None:
        _con = connect()
        _con.executescript(SCHEMA)
        have = {r["name"] for r in _con.execute("PRAGMA table_info(jobs)")}
        for col in ("origin", "planned"):       # origin 'racunar' = video napravljen van studija; planned = planirana objava
            if col not in have:
                _con.execute(f"ALTER TABLE jobs ADD COLUMN {col} TEXT")
        _con.commit()
    return _con


@contextmanager
def tx():
    with _lock:
        c = con()
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise


def q(sql: str, params: tuple = ()) -> list[dict]:
    with _lock:
        return [dict(r) for r in con().execute(sql, params).fetchall()]


def one(sql: str, params: tuple = ()) -> dict | None:
    rows = q(sql, params)
    return rows[0] if rows else None


def ex(sql: str, params: tuple = ()) -> int:
    with tx() as c:
        cur = c.execute(sql, params)
        return cur.lastrowid


def kv_get(key: str, default=None):
    r = one("SELECT value FROM kv WHERE key = ?", (key,))
    return json.loads(r["value"]) if r else default


def kv_set(key: str, value) -> None:
    ex("INSERT INTO kv(key, value, updated_at) VALUES (?, ?, datetime('now')) "
       "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at", (key, json.dumps(value)))


def office(office_id: int) -> dict | None:
    o = one("SELECT * FROM offices WHERE id = ?", (office_id,))
    if o:
        o["profile"] = json.loads(o["profile"])
    return o


def set_job(job_id: int, **fields) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k} = ?" for k in fields) + ", updated_at = datetime('now')"
    ex(f"UPDATE jobs SET {cols} WHERE id = ?", (*fields.values(), job_id))
