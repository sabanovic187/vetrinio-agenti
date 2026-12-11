"""Telegram bot: tvoj kontrolni panel.

Komande:
  /status   stanje sistema, radnje na čekanju, današnji rad
  /cekanje  ponovo pošalji sve radnje koje čekaju odobrenje
  /stop     HITNO: pauzira sve agente i izvršavanje
  /nastavi  ukida pauzu i izvršava odobrene radnje koje su čekale
Dugmad ✅/❌ ispod poruka odobravaju ili odbijaju radnju.

Bot odgovara SAMO na chat ID iz TELEGRAM_OWNER_CHAT_ID.
"""
from __future__ import annotations

import asyncio
import json
import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, filters

from . import actions, config, db

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("bot")


def _owner_filter():
    return filters.Chat(chat_id=int(config.env("TELEGRAM_OWNER_CHAT_ID")))


async def status(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    def _q():
        return {
            "paused": db.is_paused(),
            "pending": db.one("SELECT count(*) AS n FROM actions WHERE status = 'awaiting_approval'")["n"],
            "today": db.query("SELECT status, count(*) AS n FROM actions WHERE created_at >= current_date GROUP BY status"),
            "runs": db.one("SELECT count(*) AS n, coalesce(sum(input_tokens),0) AS i, coalesce(sum(output_tokens),0) AS o "
                           "FROM agent_runs WHERE started_at >= current_date"),
            "tasks": db.one("SELECT count(*) FILTER (WHERE status='open') AS open, "
                            "count(*) FILTER (WHERE status='done' AND updated_at >= current_date) AS done FROM tasks"),
        }
    s = await asyncio.to_thread(_q)
    today = ", ".join(f"{r['status']}: {r['n']}" for r in s["today"]) or "nema"
    await update.message.reply_text(
        f"{'⏸ PAUZIRANO' if s['paused'] else '▶️ Radi'}\n"
        f"Čeka odobrenje: {s['pending']}\n"
        f"Radnje danas: {today}\n"
        f"Zadaci: otvoreni {s['tasks']['open']}, završeni danas {s['tasks']['done']}\n"
        f"Pokretanja agenata danas: {s['runs']['n']} (tokeni {s['runs']['i']} ulaz / {s['runs']['o']} izlaz)")


async def pending(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    rows = await asyncio.to_thread(db.query, "SELECT id, brand, agent, action_type, reason, payload FROM actions "
                                             "WHERE status = 'awaiting_approval' ORDER BY id LIMIT 20")
    if not rows:
        await update.message.reply_text("Ništa ne čeka odobrenje.")
        return
    for r in rows:
        text = (f"#{r['id']} · {r['brand']} · {r['agent']}\n{r['action_type']}\n{r['reason']}\n\n"
                f"{json.dumps(r['payload'], ensure_ascii=False, indent=1)[:1500]}")
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("✅ Da", callback_data=f"ok:{r['id']}"),
                                    InlineKeyboardButton("❌ Ne", callback_data=f"ne:{r['id']}")]])
        await update.message.reply_text(text, reply_markup=kb)


async def stop(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    await asyncio.to_thread(db.set_paused, True)
    await update.message.reply_text("⏸ Sve je pauzirano. Agenti ne pokreću poslove i ništa se ne izvršava. "
                                    "Oglase po potrebi pauziraj i direktno u Meta/Google. /nastavi vraća rad.")


async def resume(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    await asyncio.to_thread(db.set_paused, False)
    n = await asyncio.to_thread(actions.run_approved_backlog)
    await update.message.reply_text(f"▶️ Nastavljeno. Izvršeno odobrenih radnji koje su čekale: {n}.")


async def on_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if q.message is None or str(q.message.chat.id) != str(config.env("TELEGRAM_OWNER_CHAT_ID")):
        await q.answer("Nije dozvoljeno.")
        return
    await q.answer()
    try:
        verb, raw_id = q.data.split(":", 1)
        action_id = int(raw_id)
    except ValueError:
        return
    result = await asyncio.to_thread(actions.owner_decision, action_id, verb == "ok")
    label = {"executed": "✅ Odobreno i izvršeno", "rejected": "❌ Odbijeno", "failed": "⚠️ Odobreno, ali izvršenje nije uspjelo",
             "needs_integration": "✅ Odobreno; izvršava se ručno dok ne povežemo integraciju",
             "approved": "✅ Odobreno; izvršava se nakon /nastavi",
             "scheduled": "✅ Odobreno i zakazano"}.get(result.get("status"), f"Status: {result.get('status')}")
    extra = f"\n{result['error']}" if result.get("error") else ""
    if result.get("note"):
        extra += f"\n{result['note']}"
    for pub in (result.get("result") or {}).get("published", []) if isinstance(result.get("result"), dict) else []:
        extra += f"\n{pub.get('platform')}: {pub.get('permalink') or pub.get('note') or 'poslano'}"
    for err in (result.get("result") or {}).get("errors", []) if isinstance(result.get("result"), dict) else []:
        extra += f"\n⚠️ {err}"
    await q.edit_message_reply_markup(reply_markup=None)
    await q.message.reply_text(f"#{action_id}: {label}{extra}")


def main() -> None:
    app = Application.builder().token(config.env("TELEGRAM_BOT_TOKEN")).build()
    owner = _owner_filter()
    app.add_handler(CommandHandler(["status", "start"], status, filters=owner))
    app.add_handler(CommandHandler("cekanje", pending, filters=owner))
    app.add_handler(CommandHandler("stop", stop, filters=owner))
    app.add_handler(CommandHandler("nastavi", resume, filters=owner))
    app.add_handler(CallbackQueryHandler(on_button))
    log.info("Bot pokrenut")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
