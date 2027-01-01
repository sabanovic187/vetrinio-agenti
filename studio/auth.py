"""Lozinke (scrypt) i potpisani kolačić sesije. Tajna: STUDIO_SECRET u okruženju."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time

from . import config, db

COOKIE = "studio"
SESSION_DAYS = 30


def hash_pw(pw: str) -> str:
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(h).decode()


def check_pw(pw: str, stored: str | None) -> bool:
    if not stored or not stored.startswith("scrypt$"):
        return False
    _, s, h = stored.split("$")
    calc = hashlib.scrypt(pw.encode(), salt=base64.b64decode(s), n=2 ** 14, r=8, p=1)
    return hmac.compare_digest(calc, base64.b64decode(h))


def _secret() -> bytes:
    s = config.env("STUDIO_SECRET")
    if not s or len(s) < 24:
        raise RuntimeError("STUDIO_SECRET nije postavljen (min. 24 znaka) u studio/.env")
    return s.encode()


def make_session(user_id: int) -> str:
    exp = int(time.time()) + SESSION_DAYS * 86400
    msg = f"{user_id}.{exp}"
    sig = hmac.new(_secret(), msg.encode(), hashlib.sha256).hexdigest()
    return f"{msg}.{sig}"


def user_from_session(token: str | None) -> dict | None:
    if not token or token.count(".") != 2:
        return None
    uid, exp, sig = token.split(".")
    good = hmac.new(_secret(), f"{uid}.{exp}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, good) or int(exp) < time.time():
        return None
    return db.one("SELECT id, username, office_id, is_admin FROM users WHERE id = ? AND pass_hash IS NOT NULL", (int(uid),))


def new_invite(user_id: int, days: int = 3) -> str:
    tok = secrets.token_urlsafe(24)
    db.ex("UPDATE users SET invite_token = ?, invite_expires = datetime('now', ?) WHERE id = ?",
          (tok, f"+{days} days", user_id))
    return f"{config.settings()['public_url']}/pozivnica/{tok}"


_fails: dict[str, list[float]] = {}


def too_many(ip: str) -> bool:
    now = time.time()
    arr = [t for t in _fails.get(ip, []) if now - t < 900]
    _fails[ip] = arr
    return len(arr) >= 8


def failed(ip: str) -> None:
    _fails.setdefault(ip, []).append(time.time())
