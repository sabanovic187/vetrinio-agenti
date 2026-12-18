"""Put svake radnje: prijedlog agenta -> Kontrolor -> pravila -> (odobrenje) -> izvršenje -> log.

Agenti NE mogu direktno mijenjati ništa vani. Mogu samo pozvati propose_action;
sve ostalo radi ovaj modul.
"""
from __future__ import annotations

import datetime as dt
import json

from . import config, db, kontrolor, policy, telegram
from .tools import mcp_remote, shopify, social


# --- Izvršioci po tipu radnje ------------------------------------------------

def _exec_update_product(brand: str, p: dict) -> dict:
    if p.get("items"):          # paket: više proizvoda u jednom odobrenju
        done, errors = [], []
        for it in p["items"][:50]:
            try:
                done.append(_exec_update_product(brand, it))
            except Exception as e:  # noqa: BLE001
                errors.append(f"{it.get('product_id')}: {e}")
        if not done:
            raise RuntimeError("; ".join(errors)[:1000])
        return {"updated": len(done), "errors": errors}
    return shopify.update_product(brand, p["product_id"], seo_title=p.get("seo_title"),
                                  seo_description=p.get("seo_description"),
                                  description_html=p.get("description_html"), tags=p.get("tags"))


def _exec_discount(brand: str, p: dict) -> dict:
    return shopify.create_discount_code(brand, title=p["title"], code=p["code"], percent=float(p["percent"]),
                                        starts_at=p["starts_at"], ends_at=p.get("ends_at"),
                                        collection_ids=p.get("collection_ids"))


def _exec_mcp(brand: str, p: dict) -> dict:
    return {"output": mcp_remote.call_tool(p["server"], p["tool"], p.get("args", {}))}


def _exec_social_post(brand: str, p: dict) -> dict:
    return social.publish(brand, p)


def _support_reply(brand: str, p: dict) -> dict:
    from . import podrska
    return podrska.exec_reply(brand, p)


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
    "social.publish_post": _exec_social_post,
    "support.reply_customer": lambda brand, p: _support_reply(brand, p),
    "support.reply_routine": lambda brand, p: _support_reply(brand, p),
    # social.reply_comment i support.* dobijaju izvršioce kad povežemo inbox
}


# --- Prijedlog -----------------------------------------------------------------

def _product_ids(payload: dict, brand: str = "store") -> list[str]:
    ids: list[str] = []

    def add(v):
        if isinstance(v, str) and v.startswith("gid://shopify/Product/") and v not in ids:
            ids.append(v)
    add(payload.get("product_id"))
    for it in payload.get("items") or []:
        if isinstance(it, dict):
            add(it.get("product_id") or it.get("id"))
    for cid in payload.get("creative_ids") or []:
        try:
            row = db.one("SELECT meta FROM creatives WHERE id = %s", (int(cid),))
            add(((row or {}).get("meta") or {}).get("product_id"))
        except Exception:  # noqa: BLE001
            pass
    if not ids:   # objava bez ID-a: probaj po handle-u iz linka na proizvod
        import re
        for key in ("product_url", "link", "url"):
            m = re.search(r"/products/([a-z0-9][a-z0-9-]*)", str(payload.get(key) or ""))
            if m:
                try:
                    from .tools import shopify
                    q = '{ products(first: 1, query: "handle:%s") { nodes { id } } }' % m.group(1)
                    node = (shopify.graphql(brand, q)["products"]["nodes"] or [None])[0]
                    add((node or {}).get("id"))
                except Exception:  # noqa: BLE001
                    pass
                break
    return ids[:5]


def product_facts(brand: str, payload: dict) -> str:
    """Naziv, opis i cijene proizvoda iz Shopifyja, da Kontrolor provjerava tvrdnje protiv izvora."""
    import re
    from .tools import shopify
    out = []
    for pid in _product_ids(payload, brand):
        try:
            p = shopify.get_product(brand, pid)
        except Exception:  # noqa: BLE001
            continue
        if not p:
            continue
        text = re.sub(r"<[^>]+>", " ", p.get("descriptionHtml") or "")
        text = re.sub(r"\s+", " ", text).strip()[:3000]
        prices = sorted({e["node"]["price"] for e in (p.get("variants") or {}).get("edges", [])})
        out.append(f"## {p.get('title')} ({pid})\nTip: {p.get('productType')}\nCijene (EUR): {', '.join(prices)}\n"
                   f"Opis: {text}")
    return "\n\n".join(out)


def _via_vibiz() -> bool:
    """Društvene mreže idu preko Vibiza kad je povezan (SOCIAL_VIA_VIBIZ=0 vraća stari put)."""
    if (config.env("SOCIAL_VIA_VIBIZ") or "1") == "0":
        return False
    from .tools import social
    return bool(social.get_integration("vibiz"))


def propose(brand: str, agent: str, action_type: str, payload: dict, reason: str, *, client=None) -> dict:
    brand_cfg = config.brand(brand)
    pol = config.policy()
    spec = pol.get("action_types", {}).get(action_type)
    if spec is None:     # izmišljen tip radnje: vrati agentu, ne gnjavi vlasnika
        return {"action_id": None, "status": "unknown_type",
                "note": f"Tip radnje '{action_type}' ne postoji. Dozvoljeni: {', '.join(sorted(pol.get('action_types', {})))}. "
                        "Provjere i čitanje podataka nisu radnje: uradi ih sam alatima za čitanje ili sačuvaj bilješku."}
    if action_type == "social.publish_post" and _via_vibiz():
        return {"action_id": None, "status": "use_vibiz",
                "note": "Objave sada idu SAMO preko Vibiza (odluka vlasnika 14.12.). Pozovi vibiz_draft_post s istim "
                        "platforms, text, hashtags, images/creative_ids, title i link; vlasnik objavljuje u Vibizu."}
    req = (pol.get("channels", {}).get(spec.get("channel", "")) or {}).get("requires")
    if req and not config.env(req):
        return {"action_id": None, "status": "not_connected",
                "note": f"Kanal '{spec.get('channel')}' još nije povezan ({req} nije podešen). Ne predlaži ove radnje; "
                        "pripremi nacrt (save_creative) da bude spreman kad vlasnik poveže kanal."}
    limit = (spec or {}).get("max_per_day")
    if limit is not None:
        n = db.one("SELECT count(*) AS n FROM actions WHERE brand = %s AND action_type = %s AND created_at >= current_date "
                   "AND status <> 'blocked'", (brand, action_type))["n"]
        if n >= limit:
            return {"action_id": None, "status": "limit",
                    "note": f"Dnevni limit za '{action_type}' ({limit}) je dostignut. Ne predlaži više danas; "
                            "spoji ideje u jedan bolji prijedlog sutra."}
    rev = kontrolor.review(action_type, payload, brand_cfg, brand_book=config.brand_book(brand),
                           rules_text=config.rules(), client=client, model=config.settings()["models"]["routine"],
                           categories=config.settings().get("categories"), rotation=config.settings().get("rotation"),
                           product_facts=product_facts(brand, payload))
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


ACTION_NAMES = {"social.publish_post": "Objava", "shopify.update_product_seo": "SEO naslov i opis",
                "shopify.update_product_copy": "Opis proizvoda", "shopify.create_discount": "Popust",
                "shopify.change_price": "Promjena cijene", "support.reply_customer": "Odgovor kupcu",
                "support.reply_routine": "Odgovor kupcu"}


def _plain(html: str | None, n: int = 300) -> str:
    import re
    t = re.sub(r"<[^>]+>", " ", html or "")
    t = " ".join(t.split())
    return t if len(t) <= n else t[: n - 1] + "…"


def pretty_payload(action_type: str, p: dict) -> str:
    """Čitljiv sažetak prijedloga za Telegram (umjesto sirovog JSON-a)."""
    e = telegram.esc
    if action_type == "social.publish_post":
        out = [f"<b>Gdje:</b> {e(', '.join(p.get('platforms') or [p.get('platform') or '?']))}"]
        if p.get("title"):
            out.append(f"<b>Naslov:</b> {e(p['title'])}")
        out.append(e(_plain(p.get("text"), 600)))
        if p.get("hashtags"):
            out.append(e(" ".join(h if h.startswith("#") else "#" + h for h in p["hashtags"])))
        if p.get("scheduled_at"):
            out.append(f"<b>Zakazano:</b> {e(p['scheduled_at'])}")
        return "\n".join(out)
    if action_type in ("shopify.update_product_seo", "shopify.update_product_copy"):
        items = p.get("items") or [p]
        out = [f"<b>Proizvoda:</b> {len(items)}"] if len(items) > 1 else []
        for it in items[:5]:
            if action_type.endswith("_seo"):
                out.append(f"• <b>{e(it.get('seo_title') or '?')}</b>\n  {e(_plain(it.get('seo_description'), 160))}")
            else:
                out.append(f"• {e(_plain(it.get('description_html'), 300))}")
        if len(items) > 5:
            out.append(f"… i još {len(items) - 5} (sve u Kancelariji)")
        return "\n".join(out)
    if action_type.startswith("support.reply"):
        return (f"<b>Kupac:</b> {e(p.get('to', ''))}\n<b>Naslov:</b> {e(p.get('subject', ''))}\n"
                f"<b>Pitanje:</b>\n{e(_plain(p.get('customer_message'), 700))}\n\n<b>Odgovor:</b>\n{e((p.get('text') or '')[:1500])}")
    if action_type == "shopify.create_discount":
        return (f"<b>{e(p.get('title', ''))}</b>\nKod: {e(p.get('code', ''))} · {e(p.get('percent', ''))} %\n"
                f"Od {e(p.get('starts_at', ''))} do {e(p.get('ends_at') or 'bez kraja')}")
    return f"<pre>{e(json.dumps(p, ensure_ascii=False, indent=1)[:1500])}</pre>"


def _ask_owner(action_id, brand, agent, action_type, payload, reason, rev, policy_reason) -> None:
    e = telegram.esc
    lines = [f"<b>#{action_id} · {e(ACTION_NAMES.get(action_type, action_type))}</b> · od: {e(agent)}",
             f"<b>Zašto:</b> {e(reason)}",
             pretty_payload(action_type, payload)]
    if rev.findings:
        lines.append("<b>Kontrolor:</b> " + e("; ".join(f.message for f in rev.findings)))
    lines.append(f"<i>{e(policy_reason)}</i>")
    if action_type == "social.publish_post":
        _preview_images(brand, payload)
    try:
        # Tiho: vlasnik dobija zbirnu obavijest u 10:00 i 17:00 (jobs.approvals_digest); hitno zvoni samo risk: high
        urgent = (config.policy().get("action_types", {}).get(action_type) or {}).get("risk") == "high"
        msg_id = telegram.send("\n".join(lines), [[("✅ Da", f"ok:{action_id}"), ("❌ Ne", f"ne:{action_id}")]],
                               silent=not urgent)
        if msg_id:
            db.execute("UPDATE actions SET telegram_msg_id = %s WHERE id = %s", (msg_id, action_id))
    except Exception:  # noqa: BLE001  Telegram nedostupan: radnja ostaje na čekanju, vidi se u /status
        pass


def _preview_images(brand: str, payload: dict) -> None:
    """Prije pitanja za odobrenje pošalji vlasniku slike objave, da vidi šta tačno ide van."""
    try:
        vids = social.resolve_videos(brand, payload)
        if vids:
            telegram.send_video(str(vids[0]), caption=social.caption(payload, 1000), silent=True)
            return
        refs = social.resolve_images(brand, payload)
        telegram.send_photos(refs, caption=social.caption(payload, 1000), silent=True)
    except Exception as ex:  # noqa: BLE001
        try:
            telegram.send(f"⚠️ Pregled slike nije uspio: {telegram.esc(ex)}", silent=True)
        except Exception:  # noqa: BLE001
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

    if a["action_type"] == "social.publish_post" and _via_vibiz():
        db.execute("UPDATE actions SET status = 'rejected', result = %s WHERE id = %s",
                   ({"note": "Otkazano: objave idu samo preko Vibiza"}, action_id))
        return {"status": "rejected", "note": "Objave idu samo preko Vibiza."}
    if a["action_type"] == "social.publish_post" and social.scheduled_in_future(a["payload"]):
        db.execute("UPDATE actions SET status = 'scheduled' WHERE id = %s", (action_id,))
        return {"status": "scheduled", "note": f"Objava je zakazana za {a['payload'].get('scheduled_at')}."}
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


def publish_due() -> int:
    """Objavljuje zakazane objave kojima je došlo vrijeme (poziva se svakih 30 min).

    Dok objave idu preko Vibiza (odluka vlasnika 16.12.), stare zakazane objave agenata se NE šalju
    (one su slale stare AI slike u TikTok nacrte) nego se jednom zauvijek otkazuju."""
    if _via_vibiz():
        db.execute("UPDATE actions SET status = 'rejected', result = %s WHERE action_type = 'social.publish_post' "
                   "AND status IN ('scheduled', 'approved', 'awaiting_approval')",
                   ({"note": "Otkazano: objave idu samo preko Vibiza"},))
        return 0
    rows = db.query("SELECT id, payload FROM actions WHERE status = 'scheduled' ORDER BY id")
    n = 0
    for r in rows:
        if social.scheduled_in_future(r["payload"]):
            continue
        db.execute("UPDATE actions SET status = 'approved' WHERE id = %s", (r["id"],))
        res = execute(r["id"])
        n += 1
        try:
            _report(r["id"], res)
        except Exception:  # noqa: BLE001
            pass
    return n


def _report(action_id: int, res: dict) -> None:
    e = telegram.esc
    if res.get("status") == "executed":
        links = [x.get("permalink") or x.get("note") or x.get("platform") for x in res["result"].get("published", [])]
        telegram.send(f"📣 Objava #{action_id} je objavljena.\n" + "\n".join(e(str(l)) for l in links if l))
    elif res.get("status") == "failed":
        telegram.send(f"⚠️ Objava #{action_id} nije uspjela: {e(res.get('error', ''))}")
