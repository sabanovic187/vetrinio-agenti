"""Put svake radnje: prijedlog agenta -> Kontrolor -> pravila -> (odobrenje) -> izvršenje -> log.

Agenti NE mogu direktno mijenjati ništa vani. Mogu samo pozvati propose_action;
sve ostalo radi ovaj modul.
"""
from __future__ import annotations

import datetime as dt
import json

from . import config, db, kontrolor, policy, telegram
from .tools import mcp_remote, shopify


# --- Izvršioci po tipu radnje ------------------------------------------------

def _exec_update_product(brand: str, p: dict) -> dict:
    return shopify.update_product(brand, p["product_id"], seo_title=p.get("seo_title"),
                                  seo_description=p.get("seo_description"),
                                  description_html=p.get("description_html"), tags=p.get("tags"))


def _exec_discount(brand: str, p: dict) -> dict:
    return shopify.create_discount_code(brand, title=p["title"], code=p["code"], percent=float(p["percent"]),
                                        starts_at=p["starts_at"], ends_at=p.get("ends_at"),
                                        collection_ids=p.get("collection_ids"))


def _exec_mcp(brand: str, p: dict) -> dict:
    return {"output": mcp_remote.call_tool(p["server"], p["tool"], p.get("args", {}))}


EXECUTORS = {
    "shopify.update_product_seo": _exec_update_product,
    "shopify.update_product_copy": _exec_update_product,
    "shopify.create_discount": _exec_discount,
    # Radnje na oglasima/Klaviyu izvršavaju se kao MCP poziv koji agent navede u payload-u
    "ads.pause": _exec_mcp,
    "ads.change_budget": _exec_mcp,
    "ads.create_campaign": _exec_mcp,
    "ads.launch_creative_test": _exec_mcp,
    "email.send_campaign": _exec_mcp,
    "email.send_to_full_list": _exec_mcp,
    "email.change_flow": _exec_mcp,
    "mcp.call": _exec_mcp,
    # social.* i support.* dobijaju izvršioce kad povežemo Meta Graph API i inbox (Faza 2)
}


# --- Prijedlog -----------------------------------------------------------------

def propose(brand: str, agent: str, action_type: str, payload: dict, reason: str, *, client=None) -> dict:
    brand_cfg = config.brand(brand)
    rev = kontrolor.review(action_type, payload, brand_cfg, brand_book=config.brand_book(brand),
                           rules_text=config.rules(), client=client, model=config.settings()["models"]["routine"],
                           categories=config.settings().get("categories"), rotation=config.settings().get("rotation"))
    decision = policy.decide(action_type, rev.verdict, config.policy(), paused=db.is_paused())

    status = {"auto": "approved", "approval": "awaiting_approval", "block": "blocked"}[decision.outcome]
    row = db.one(
        "INSERT INTO actions (brand, agent, action_type, payload, reason, status, kontrolor, decided_by, decided_at) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
        (brand, agent, action_type, payload, reason, status,
         {**rev.to_dict(), "policy": decision.reason}, "policy",
         None if status == "awaiting_approval" else dt.datetime.now(dt.timezone.utc)),
    )
    action_id = row["id"]

    if status == "approved":
        result = execute(action_id)
        return {"action_id": action_id, "status": result["status"], "note": decision.reason}
    if status == "awaiting_approval":
        _ask_owner(action_id, brand, agent, action_type, payload, reason, rev, decision.reason)
        return {"action_id": action_id, "status": status,
                "note": "Poslano vlasniku na odobrenje. Nastavi s drugim poslom; ne ponavljaj prijedlog."}
    return {"action_id": action_id, "status": status, "note": decision.reason,
            "findings": [f.__dict__ for f in rev.findings]}


def _ask_owner(action_id, brand, agent, action_type, payload, reason, rev, policy_reason) -> None:
    e = telegram.esc
    lines = [f"<b>Odobrenje #{action_id}</b> · {e(brand)} · {e(agent)}",
             f"<b>Radnja:</b> {e(action_type)}",
             f"<b>Zašto:</b> {e(reason)}",
             f"<pre>{e(json.dumps(payload, ensure_ascii=False, indent=1)[:1800])}</pre>"]
    if rev.findings:
        lines.append("<b>Kontrolor:</b> " + e("; ".join(f.message for f in rev.findings)))
    lines.append(f"<i>{e(policy_reason)}</i>")
    try:
        msg_id = telegram.send("\n".join(lines), [[("✅ Da", f"ok:{action_id}"), ("❌ Ne", f"ne:{action_id}")]])
        if msg_id:
            db.execute("UPDATE actions SET telegram_msg_id = %s WHERE id = %s", (msg_id, action_id))
    except Exception:  # noqa: BLE001  Telegram nedostupan: radnja ostaje na čekanju, vidi se u /status
        pass


# --- Odluka vlasnika i izvršenje ------------------------------------------------

def owner_decision(action_id: int, approved: bool) -> dict:
    row = db.one("SELECT status FROM actions WHERE id = %s", (action_id,))
    if not row or row["status"] != "awaiting_approval":
        return {"status": row["status"] if row else "missing"}
    db.execute("UPDATE actions SET status = %s, decided_by = 'owner', decided_at = now() WHERE id = %s",
               ("approved" if approved else "rejected", action_id))
    return execute(action_id) if approved else {"status": "rejected"}


def execute(action_id: int) -> dict:
    a = db.one("SELECT * FROM actions WHERE id = %s", (action_id,))
    if a is None or a["status"] != "approved":
        return {"status": a["status"] if a else "missing"}
    if db.is_paused():
        return {"status": "approved", "note": "Sistem je pauziran; izvršava se nakon /nastavi."}
    # Zabranjene radnje nikad, čak ni s odobrenjem
    spec = config.policy()["action_types"].get(a["action_type"], {})
    if spec.get("forbidden"):
        db.execute("UPDATE actions SET status = 'blocked' WHERE id = %s", (action_id,))
        return {"status": "blocked"}

    fn = EXECUTORS.get(a["action_type"])
    if fn is None:
        db.execute("UPDATE actions SET status = 'needs_integration' WHERE id = %s", (action_id,))
        return {"status": "needs_integration", "note": "Za ovu radnju još nema automatskog izvršioca."}
    try:
        result = fn(a["brand"], a["payload"])
        db.execute("UPDATE actions SET status = 'executed', result = %s, executed_at = now() WHERE id = %s",
                   (result if isinstance(result, dict) else {"result": result}, action_id))
        return {"status": "executed", "result": result}
    except Exception as e:  # noqa: BLE001
        db.execute("UPDATE actions SET status = 'failed', result = %s WHERE id = %s", ({"error": str(e)}, action_id))
        return {"status": "failed", "error": str(e)}


def run_approved_backlog() -> int:
    """Izvršava odobrene radnje koje su čekale (npr. tokom pauze)."""
    rows = db.query("SELECT id FROM actions WHERE status = 'approved' ORDER BY id")
    for r in rows:
        execute(r["id"])
    return len(rows)
