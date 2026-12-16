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


def md_to_html(text: str) -> str:
    """Agenti ponekad pišu Markdown (**bold**, `kod`); Telegram ovdje radi u HTML načinu."""
    import re
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text, flags=re.S)
    text = re.sub(r"(?<![\w`])`([^`\n]+)`(?!`)", r"<code>\1</code>", text)
    text = re.sub(r"^#{1,3}\s+(.+)$", r"<b>\1</b>", text, flags=re.M)
    return text


def send(text: str, buttons: list[list[tuple[str, str]]] | None = None, *, silent: bool = False) -> int | None:
    """Šalje poruku; buttons = [[(natpis, callback_data), ...], ...]. silent = bez zvuka/obavijesti. Vraća message_id."""
    chat = config.env("TELEGRAM_OWNER_CHAT_ID")
    if not chat:
        return None
    parts = _split(text)
    msg_id = None
    for i, part in enumerate(parts):
        payload: dict = {"chat_id": chat, "text": part, "parse_mode": "HTML", "disable_web_page_preview": True,
                         "disable_notification": silent}
        if buttons and i == len(parts) - 1:
            payload["reply_markup"] = {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in buttons]}
        msg_id = _api("sendMessage", payload).get("message_id")
    return msg_id


def send_photos(refs: list[str], caption: str = "", *, silent: bool = True) -> None:
    """Šalje 1-10 slika (URL ili lokalna putanja u media folderu) kao album, s opisom na prvoj."""
    token, chat = config.env("TELEGRAM_BOT_TOKEN"), config.env("TELEGRAM_OWNER_CHAT_ID")
    if not (token and chat and refs):
        return
    media, files = [], {}
    for i, ref in enumerate(refs[:10]):
        item: dict = {"type": "photo"}
        if ref.startswith(("http://", "https://")):
            item["media"] = ref
        else:
            with open(ref, "rb") as f:
                files[f"f{i}"] = (f"f{i}.jpg", f.read())
            item["media"] = f"attach://f{i}"
        if i == 0 and caption:
            item["caption"] = caption[:1000]
        media.append(item)
    import json
    if len(media) == 1:  # sendMediaGroup traži 2-10 stavki
        one = media[0]
        r = httpx.post(f"https://api.telegram.org/bot{token}/sendPhoto", timeout=60,
                       data={"chat_id": chat, "caption": one.get("caption", ""),
                             "disable_notification": str(silent).lower(),
                             **({"photo": one["media"]} if not files else {})},
                       files={"photo": next(iter(files.values()))} if files else None)
        r.raise_for_status()
        return
    r = httpx.post(f"https://api.telegram.org/bot{token}/sendMediaGroup", timeout=60,
                   data={"chat_id": chat, "media": json.dumps(media), "disable_notification": str(silent).lower()}, files=files or None)
    r.raise_for_status()


def send_video(path: str, caption: str = "", *, silent: bool = True) -> None:
    token, chat = config.env("TELEGRAM_BOT_TOKEN"), config.env("TELEGRAM_OWNER_CHAT_ID")
    if not (token and chat):
        return
    with open(path, "rb") as f:
        httpx.post(f"https://api.telegram.org/bot{token}/sendVideo", timeout=300,
                   data={"chat_id": chat, "caption": caption[:1000], "supports_streaming": "true",
                         "disable_notification": str(silent).lower()},
                   files={"video": ("video.mp4", f, "video/mp4")}).raise_for_status()


def _split(text: str, limit: int = 3800) -> list[str]:
    """Telegram prima do 4096 znakova; duge poruke dijelimo po praznim redovima / redovima, bez gubitka teksta."""
    if len(text) <= limit:
        return [text]
    parts, cur = [], ""
    for line in text.split("\n"):
        while len(line) > limit:                       # pojedinačan predug red
            if cur:
                parts.append(cur); cur = ""
            parts.append(line[:limit]); line = line[limit:]
        if len(cur) + len(line) + 1 > limit:
            parts.append(cur); cur = line
        else:
            cur = f"{cur}\n{line}" if cur else line
    if cur:
        parts.append(cur)
    return parts


def esc(s: str) -> str:
    return html.escape(str(s))
