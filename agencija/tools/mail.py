"""Inbox podrške: čitanje mailova kupaca (IMAP) i slanje odgovora (SMTP) preko Gmaila.

Podešavanje (.env, vlasnik upisuje sam):
    SUPPORT_MAIL_USER=vetrinio.shop@gmail.com      # poseban sandučić prodavnice, NE lični mail
    SUPPORT_MAIL_APP_PASSWORD=xxxx xxxx xxxx xxxx  # Google "App password" (traži 2-Step Verification)
    SUPPORT_MAIL_FROM=Vetrinio Support <support@vetrinio.com>   # opcionalno, prikaz pošiljaoca

Mail se ne označava kao pročitan; obrađene poruke pamte se po Message-ID u tabeli integrations.
"""
from __future__ import annotations

import email
import imaplib
import re
import smtplib
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import formataddr, make_msgid, parseaddr

from .. import config
from . import social

SEEN_KEY = "support_mail_seen"

# Automatske poruke na koje se nikad ne odgovara
SKIP_SENDERS = re.compile(
    r"(no-?reply|do-?not-?reply|mailer-daemon|postmaster|notifications?@|bounce|newsletter|"
    r"@shopify\.com|@google\.com|@accounts\.google|@facebookmail|@meta\.com|@tiktok|@pinterest|@paypal|"
    r"@(?:[\w.-]+\.)?(?:aliexpress|alibaba|temu|shein|dsers|klaviyomail|mailchimp|sendgrid)\.|@deals\.|@promo|@marketing|"
    r"@vibiz|@hetzner|@telegram|@github|@stripe|@anthropic|@fal\.ai|@linkedin|@amazon)", re.I)


def configured() -> bool:
    return bool(config.env("SUPPORT_MAIL_USER") and config.env("SUPPORT_MAIL_APP_PASSWORD"))


def _h(v) -> str:
    try:
        return str(make_header(decode_header(v or "")))
    except Exception:  # noqa: BLE001
        return str(v or "")


def _body(msg: email.message.Message) -> str:
    part = None
    if msg.is_multipart():
        for p in msg.walk():
            if p.get_content_type() == "text/plain" and "attachment" not in str(p.get("Content-Disposition") or ""):
                part = p
                break
        if part is None:
            for p in msg.walk():
                if p.get_content_type() == "text/html":
                    part = p
                    break
    else:
        part = msg
    if part is None:
        return ""
    raw = part.get_payload(decode=True) or b""
    text = raw.decode(part.get_content_charset() or "utf-8", errors="replace")
    if part.get_content_type() == "text/html":
        text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.S | re.I)
        text = re.sub(r"<br\s*/?>|</p>", "\n", text, flags=re.I)
        text = re.sub(r"<[^>]+>", " ", text)
    # odsijeci citirani stari razgovor
    text = re.split(r"\n\s*On .{5,120}wrote:|\n-{2,}\s*Original Message|\n>", text)[0]
    return re.sub(r"[ \t]+", " ", text).strip()[:4000]


def is_automated(msg: email.message.Message, sender: str) -> bool:
    if SKIP_SENDERS.search(sender or ""):
        return True
    if msg.get("List-Unsubscribe") or msg.get("List-Id"):
        return True
    if str(msg.get("Precedence") or "").lower() in ("bulk", "list", "junk"):
        return True
    if str(msg.get("Auto-Submitted") or "no").lower() != "no":
        return True
    return False


def fetch_new(limit: int = 20, days: int = 3) -> list[dict]:
    """Nove poruke kupaca iz INBOX-a (zadnjih `days` dana) koje još nismo obradili."""
    seen = set((social.get_integration(SEEN_KEY) or {}).get("ids", []))
    user, pw = config.env("SUPPORT_MAIL_USER"), config.env("SUPPORT_MAIL_APP_PASSWORD")
    import datetime as dt
    since = (dt.date.today() - dt.timedelta(days=days)).strftime("%d-%b-%Y")
    out = []
    with imaplib.IMAP4_SSL("imap.gmail.com") as im:
        im.login(user, pw)
        im.select("INBOX", readonly=True)        # readonly: mail ostaje nepročitan za vlasnika
        _, data = im.search(None, f'(SINCE "{since}")')
        for num in reversed(data[0].split()[-200:]):
            _, msg_data = im.fetch(num, "(BODY.PEEK[])")
            msg = email.message_from_bytes(msg_data[0][1])
            mid = (msg.get("Message-ID") or "").strip()
            if not mid or mid in seen:
                continue
            reply_to = parseaddr(msg.get("Reply-To") or "")[1]
            sender = reply_to or parseaddr(msg.get("From") or "")[1]
            item = {"message_id": mid, "from": sender, "from_name": parseaddr(msg.get("From") or "")[0],
                    "subject": _h(msg.get("Subject")), "references": (msg.get("References") or "").strip(),
                    "date": msg.get("Date"), "body": _body(msg),
                    "automated": is_automated(msg, parseaddr(msg.get("From") or "")[1]) or sender.lower() == user.lower()}
            out.append(item)
            if len(out) >= limit:
                break
    return out


def mark_seen(message_ids: list[str]) -> None:
    st = social.get_integration(SEEN_KEY) or {"ids": []}
    ids = st.get("ids", []) + [m for m in message_ids if m not in st.get("ids", [])]
    social.save_integration(SEEN_KEY, {"ids": ids[-2000:]})


def send_reply(to: str, subject: str, text: str, *, in_reply_to: str = "", references: str = "") -> dict:
    user, pw = config.env("SUPPORT_MAIL_USER"), config.env("SUPPORT_MAIL_APP_PASSWORD")
    sender = config.env("SUPPORT_MAIL_FROM") or formataddr(("Vetrinio Support", user))
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to
    msg["Subject"] = subject if subject.lower().startswith("re:") else f"Re: {subject or 'Your message'}"
    msg["Message-ID"] = make_msgid(domain="vetrinio.com")
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = (references + " " + in_reply_to).strip()
    msg.set_content(text)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
        s.login(user, pw)
        s.send_message(msg)
    return {"sent_to": to, "message_id": msg["Message-ID"]}
