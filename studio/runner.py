"""Pozadinski radnik servera: dnevni raspored po kancelariji, red čekanja (pravedno, jedan po jedan),
i Telegram (povezivanje /start KOD, dugmad Odobri/Odbij)."""
from __future__ import annotations

import datetime as dt
import threading
import time

from . import db, pipeline, tg

START_HOUR = 6      # od kada se prave dnevni videi (Europe/Sarajevo, vrijeme kontejnera)


def schedule_daily() -> None:
    """Svaka aktivna kancelarija dobije videos_per_day poslova dnevno (jednom dnevno, ujutro)."""
    today = dt.date.today().isoformat()
    if dt.datetime.now().hour < START_HOUR or db.kv_get("scheduled_day") == today:
        return
    for o in db.q("SELECT id, videos_per_day FROM offices WHERE active = 1"):
        have = db.one("SELECT count(*) AS n FROM jobs WHERE office_id = ? AND origin IS NULL AND date(created_at) = date('now')", (o["id"],))["n"]
        for _ in range(max(0, o["videos_per_day"] - have)):
            db.ex("INSERT INTO jobs(office_id) VALUES (?)", (o["id"],))
    db.kv_set("scheduled_day", today)


def next_job() -> dict | None:
    """Pravedno: uzmi najstariji posao iz kancelarije koja je najdavnije dobila gotov posao."""
    return db.one("""
        SELECT j.* FROM jobs j
        WHERE j.status = 'queued'
        ORDER BY (SELECT max(updated_at) FROM jobs x WHERE x.office_id = j.office_id AND x.status != 'queued') NULLS FIRST,
                 j.id
        LIMIT 1""")


def handle_updates() -> None:
    offset = db.kv_get("tg_offset", 0)
    res = tg.api("getUpdates", {"offset": offset, "timeout": 0, "allowed_updates": ["message", "callback_query"]})
    if not isinstance(res, list):
        return
    for u in res:
        offset = max(offset, u["update_id"] + 1)
        msg = u.get("message") or {}
        text = (msg.get("text") or "").strip()
        chat = str((msg.get("chat") or {}).get("id", ""))
        if text.startswith("/start"):
            code = text.split(maxsplit=1)[1] if " " in text else ""
            o = db.one("SELECT id, name FROM offices WHERE telegram_code = ?", (code,)) if code else None
            if o:
                db.ex("UPDATE offices SET telegram_chat_id = ?, telegram_code = NULL WHERE id = ?", (chat, o["id"]))
                tg.send(chat, f"✅ Povezano s kancelarijom <b>{tg.esc(o['name'])}</b>. Ovdje stižu gotovi videi.")
            else:
                tg.send(chat, "Kod nije ispravan. Otvori svoju kancelariju i klikni 'Poveži Telegram'.")
        cb = u.get("callback_query")
        if cb:
            data, chat = cb.get("data", ""), str(cb["message"]["chat"]["id"])
            tg.api("answerCallbackQuery", {"callback_query_id": cb["id"]})
            if ":" in data:
                kind, jid = data.split(":", 1)
                job = db.one("SELECT j.id, o.telegram_chat_id FROM jobs j JOIN offices o ON o.id = j.office_id "
                             "WHERE j.id = ?", (int(jid),))
                if job and job["telegram_chat_id"] == chat:  # samo vlasnik te kancelarije
                    db.set_job(job["id"], status="approved" if kind == "ok" else "rejected")
                    tg.send(chat, f"{'✅ Odobreno' if kind == 'ok' else '❌ Odbijeno'} (#{job['id']}).")
    db.kv_set("tg_offset", offset)


def loop(stop: threading.Event) -> None:
    # posao koji je bio u toku kad je server restartovan vraćamo u red
    db.ex("UPDATE jobs SET status = 'failed', error = 'Prenos videa je prekinut' WHERE status = 'working' AND origin IS NOT NULL")
    db.ex("UPDATE jobs SET status = 'queued', step = NULL WHERE status = 'working'")
    while not stop.is_set():
        try:
            schedule_daily()
            job = next_job()
            if job:
                pipeline.run(job["id"])
                continue
        except Exception as e:  # noqa: BLE001
            print("runner:", e, flush=True)
        stop.wait(5)


def start() -> threading.Event:
    stop = threading.Event()
    threading.Thread(target=loop, args=(stop,), daemon=True, name="studio-runner").start()
    # Telegram i u toku dugog posla (da dugmad rade i dok se video pravi)
    def tg_loop():
        while not stop.is_set():
            try:
                handle_updates()
            except Exception:  # noqa: BLE001
                pass
            stop.wait(6)
    threading.Thread(target=tg_loop, daemon=True, name="studio-tg").start()
    return stop
