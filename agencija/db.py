"""Tanki sloj nad Postgresom. Svaki poziv otvara kratku konekciju (dovoljno za ovaj obim)."""
from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


def _url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL nije postavljen")
    return url


@contextmanager
def conn():
    with psycopg.connect(_url(), row_factory=dict_row, autocommit=True) as c:
        yield c


def _adapt(params):
    if params is None:
        return None
    return tuple(Jsonb(p) if isinstance(p, (dict, list)) else p for p in params)


def query(sql: str, params: tuple | None = None) -> list[dict]:
    with conn() as c:
        cur = c.execute(sql, _adapt(params))
        return cur.fetchall() if cur.description else []


def one(sql: str, params: tuple | None = None) -> dict | None:
    rows = query(sql, params)
    return rows[0] if rows else None


def execute(sql: str, params: tuple | None = None) -> None:
    with conn() as c:
        c.execute(sql, _adapt(params))


# --- prekidač za hitno gašenje -------------------------------------------

def is_paused() -> bool:
    row = one("SELECT value FROM settings WHERE key = 'paused'")
    return bool(row and row["value"] is True)


def set_paused(paused: bool) -> None:
    execute(
        "INSERT INTO settings (key, value, updated_at) VALUES ('paused', %s, now()) "
        "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()",
        (Jsonb(paused),),
    )


def ensure_brands(brands: dict[str, dict[str, Any]]) -> None:
    for slug, b in brands.items():
        execute(
            "INSERT INTO brands (slug, name, shop_domain, currency) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name, shop_domain = EXCLUDED.shop_domain, "
            "currency = EXCLUDED.currency",
            (slug, b["name"], b.get("shop_domain"), b.get("currency", "EUR")),
        )
