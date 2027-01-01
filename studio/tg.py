"""Telegram bot studija (poseban bot, STUDIO_TELEGRAM_BOT_TOKEN). Svaka kancelarija ima svoj chat."""
from __future__ import annotations

import httpx

from . import config


def _url(method: str) -> str | None:
    from . import store
    tok = store.get("telegram_token")
    return f"https://api.telegram.org/bot{tok}/{method}" if tok else None


def api(method: str, payload: dict | None = None, files: dict | None = None, timeout: float = 60) -> dict:
    u = _url(method)
    if not u:
        return {}
    try:
        if files:
            r = httpx.post(u, data=payload or {}, files=files, timeout=timeout)
        else:
            r = httpx.post(u, json=payload or {}, timeout=timeout)
        return r.json().get("result") or {}
    except Exception:  # noqa: BLE001  Telegram ne smije srušiti proizvodnju
        return {}


def send(chat_id: str | None, text: str, buttons: list[list[tuple[str, str]]] | None = None) -> None:
    if not chat_id:
        return
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
    if buttons:
        payload["reply_markup"] = {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in buttons]}
    api("sendMessage", payload)


def send_video(chat_id: str | None, path: str, caption: str, buttons=None) -> None:
    if not chat_id:
        return
    import json
    import os
    if os.path.getsize(path) > 49_000_000:  # Telegram bot limit je 50 MB: šaljemo samo poruku
        send(chat_id, caption, buttons)
        return
    data = {"chat_id": chat_id, "caption": caption[:1000], "parse_mode": "HTML", "supports_streaming": "true"}
    if buttons:
        data["reply_markup"] = json.dumps({"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in buttons]})
    with open(path, "rb") as f:
        api("sendVideo", data, files={"video": ("short.mp4", f, "video/mp4")}, timeout=300)


def esc(s: str) -> str:
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
