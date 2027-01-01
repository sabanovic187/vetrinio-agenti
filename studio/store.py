"""Podešavanja koja admin upisuje u kancelariji (ključevi, modeli) i tajne koje se same generišu.
Sve se čuva u /data (SQLite), pa na serveru ne treba ručno praviti .env."""
from __future__ import annotations

import secrets

from . import config, db

EDITABLE = {
    "openai_key": "", "telegram_token": "",
    "text_model": "gpt-5-mini", "image_model": "gpt-image-1-mini", "image_quality": "medium",
    "max_openai_images_per_day": 60, "public_url": "https://studio.vetrinio.com",
}
SECRET_KEYS = ("openai_key", "telegram_token")


def get(name: str):
    env_name = {"openai_key": "STUDIO_OPENAI_API_KEY", "telegram_token": "STUDIO_TELEGRAM_BOT_TOKEN",
                "text_model": "STUDIO_TEXT_MODEL", "image_model": "STUDIO_IMAGE_MODEL",
                "image_quality": "STUDIO_IMAGE_QUALITY", "max_openai_images_per_day": "STUDIO_MAX_OPENAI_IMAGES_PER_DAY",
                "public_url": "STUDIO_PUBLIC_URL"}.get(name)
    saved = (db.kv_get("settings", {}) or {}).get(name)
    if saved not in (None, ""):
        return saved
    if env_name and config.env(env_name):
        v = config.env(env_name)
        return int(v) if isinstance(EDITABLE.get(name), int) else v
    return EDITABLE.get(name)


def update(values: dict) -> None:
    cur = db.kv_get("settings", {}) or {}
    for k, v in values.items():
        if k not in EDITABLE:
            continue
        if k in SECRET_KEYS and not v:      # prazno polje = ne mijenjaj postojeći ključ
            continue
        if isinstance(EDITABLE[k], int):
            v = max(0, min(int(v), 500))
        cur[k] = v.strip() if isinstance(v, str) else v
    db.kv_set("settings", cur)


def public_view() -> dict:
    """Za prikaz u kancelariji: ključevi se nikad ne vraćaju, samo da li su postavljeni."""
    out = {k: get(k) for k in EDITABLE if k not in SECRET_KEYS}
    out.update({f"{k}_set": bool(get(k)) for k in SECRET_KEYS})
    out["worker_token"] = worker_token()
    return out


def session_secret() -> str:
    s = config.env("STUDIO_SECRET") or db.kv_get("session_secret")
    if not s:
        s = secrets.token_hex(32)
        db.kv_set("session_secret", s)
    return s


def worker_token(regenerate: bool = False) -> str:
    t = config.env("STUDIO_WORKER_TOKEN") or (None if regenerate else db.kv_get("worker_token"))
    if not t:
        t = secrets.token_hex(24)
        db.kv_set("worker_token", t)
    return t
