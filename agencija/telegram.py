"""Slanje poruka vlasniku preko Telegram Bot API-ja (bez čekanja na odgovor)."""
from __future__ import annotations

import html

import httpx

from . import config


def _api(method: str, payload: dict) -> dict:
    token = config.env("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN nije postavljen")
    r = httpx.post(f"https://api.telegram.org/bot{token}/{method}", json=payload, timeout=30)
    r.raise_for_status()
    return r.json()["result"]


def send(text: str, buttons: list[list[tuple[str, str]]] | None = None) -> int | None:
    """Šalje poruku; buttons = [[(natpis, callback_data), ...], ...]. Vraća message_id."""
    chat = config.env("TELEGRAM_OWNER_CHAT_ID")
    if not chat:
        return None
    payload: dict = {"chat_id": chat, "text": text[:4000], "parse_mode": "HTML", "disable_web_page_preview": True}
    if buttons:
        payload["reply_markup"] = {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in buttons]}
    return _api("sendMessage", payload).get("message_id")


def esc(s: str) -> str:
    return html.escape(str(s))
