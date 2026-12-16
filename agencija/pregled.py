"""Pregled za Kancelariju: potrošnja, raspored, veze, prodaja i Vibiz. Sve samo čita.

Sporiji dijelovi (Vibiz) se keširaju 2 minute da stranica ostane brza.
"""
from __future__ import annotations

import datetime as dt
import json
import threading
import time
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config, db

TZ = ZoneInfo("Europe/Sarajevo")
N8N = Path(__file__).resolve().parent.parent / "n8n" / "rasporedi.json"
_cache: dict = {}
_lock = threading.Lock()

# Ime posla u n8n -> kratak opis za raspored (poslovi koji se vrte svakih 30 min se ne prikazuju)
JOB_LABELS = {
    "Dnevni izvještaj": ("Jutarnji izvještaj", "analyst"),
    "Optimizacija oglasa": ("Pregled oglasa", "media_buyer"),
    "Zadaci jutro": ("Agenti rade zadatke", "director"),
    "Zadaci popodne": ("Agenti rade zadatke", "director"),
    "Plan sedmice": ("Plan sedmice", "director"),
    "Mjesečni izvještaj": ("Mjesečni izvještaj", "analyst"),
    "SEO audit": ("SEO audit", "seo"),
    "Google Shopping": ("Google Shopping provjera", "seo"),
    "Vibiz katalog": ("Vibiz katalog osvježen", "social"),
    "Dnevne objave": ("Nacrti objava u Vibiz", "social"),
}


def _cached(key: str, ttl: float, fn):
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
    try:
        val = fn()
    except Exception as e:  # noqa: BLE001  jedan pokvaren izvor ne smije srušiti stranicu
        val = {"error": f"{type(e).__name__}: {str(e)[:160]}"}
    with _lock:
        _cache[key] = (time.time(), val)
    return val


# --- Cron ----------------------------------------------------------------------------

def _field(spec: str, lo: int, hi: int) -> set[int]:
    out: set[int] = set()
    for part in spec.split(","):
        step = 1
        if "/" in part:
            part, st = part.split("/")
            step = int(st)
        if part in ("*", ""):
            a, b = lo, hi
        elif "-" in part:
            a, b = (int(x) for x in part.split("-"))
        else:
            a = b = int(part)
        out.update(range(a, b + 1, step))
    return out


def cron_next(expr: str, start: dt.datetime, end: dt.datetime) -> list[dt.datetime]:
    """Termini između start i end (lokalno vrijeme). Podržava *, */n, a-b, liste."""
    mi, ho, dom, mon, dow = expr.split()
    M, H = _field(mi, 0, 59), _field(ho, 0, 23)
    D, MO = _field(dom, 1, 31), _field(mon, 1, 12)
    W = {d % 7 for d in _field(dow, 0, 7)}
    out, day = [], start.replace(hour=0, minute=0, second=0, microsecond=0)
    while day <= end:
        cron_dow = (day.weekday() + 1) % 7
        dom_ok, dow_ok = day.day in D, cron_dow in W
        ok = (dom_ok and dow_ok) if (dom == "*" or dow == "*") else (dom_ok or dow_ok)
        if day.month in MO and ok:
            for h in sorted(H):
                for m in sorted(M):
                    t = day.replace(hour=h, minute=m)
                    if start <= t <= end:
                        out.append(t)
        day += dt.timedelta(days=1)
    return out


def jobs_schedule(days: int = 7) -> list[dict]:
    if not N8N.exists():
        return []
    nodes = json.loads(N8N.read_text(encoding="utf-8")).get("nodes", [])
    now = dt.datetime.now(TZ)
    end = now + dt.timedelta(days=days)
    out = []
    for n in nodes:
        if not n.get("type", "").endswith("scheduleTrigger"):
            continue
        name = n["name"].replace(" (raspored)", "")
        if name not in JOB_LABELS:
            continue
        expr = n["parameters"]["rule"]["interval"][0].get("expression")
        if not expr:
            continue
        label, agent = JOB_LABELS[name]
        for t in cron_next(expr, now, end):
            out.append({"t": t.isoformat(), "kind": "job", "title": label, "agent": agent})
    return out


# --- Potrošnja -------------------------------------------------------------------------

def _claude(since_sql: str) -> float:
    from .toolkit import _price
    total = 0.0
    for r in db.query("SELECT model, coalesce(sum(input_tokens),0) AS i, coalesce(sum(output_tokens),0) AS o "
                      f"FROM agent_runs WHERE started_at >= {since_sql} GROUP BY model"):
        pi, po = _price(r["model"])
        total += r["i"] / 1e6 * pi + r["o"] / 1e6 * po
    return round(total, 2)


def spend() -> dict:
    from .tools import video
    by_agent = [{"agent": r["agent"], "usd": 0.0, "i": int(r["i"]), "o": int(r["o"]), "model": r["model"]}
                for r in db.query("SELECT agent, model, coalesce(sum(input_tokens),0) AS i, coalesce(sum(output_tokens),0) AS o "
                                  "FROM agent_runs WHERE started_at >= date_trunc('month', now()) GROUP BY agent, model")]
    from .toolkit import _price
    agg: dict[str, float] = {}
    for r in by_agent:
        pi, po = _price(r["model"])
        agg[r["agent"]] = agg.get(r["agent"], 0) + r["i"] / 1e6 * pi + r["o"] / 1e6 * po
    days = [{"day": r["d"].isoformat(), "usd": 0.0} for r in db.query(
        "SELECT d::date AS d FROM generate_series(current_date - 13, current_date, interval '1 day') d")]
    idx = {d["day"]: d for d in days}
    for r in db.query("SELECT started_at::date AS d, model, coalesce(sum(input_tokens),0) AS i, "
                      "coalesce(sum(output_tokens),0) AS o FROM agent_runs WHERE started_at >= current_date - 13 "
                      "GROUP BY 1, 2"):
        pi, po = _price(r["model"])
        if r["d"].isoformat() in idx:
            idx[r["d"].isoformat()]["usd"] += r["i"] / 1e6 * pi + r["o"] / 1e6 * po
    return {
        "claude": {"today": _claude("current_date"), "month": _claude("date_trunc('month', now())"),
                   "daily_limit": float(config.env("CLAUDE_DAILY_USD") or 8),
                   "by_agent": sorted(({"agent": k, "usd": round(v, 2)} for k, v in agg.items()),
                                      key=lambda x: -x["usd"])[:6],
                   "days": [{"day": d["day"], "usd": round(d["usd"], 2)} for d in days]},
        "fal": {"today": video.spent_today(), "month": video.spent_this_month(), "clips_today": video.clips_today(),
                "daily_limit": float(config.env("VIDEO_DAILY_USD") or 6),
                "monthly_limit": float(config.env("VIDEO_MONTHLY_USD") or 40)},
    }


# --- Prodaja ---------------------------------------------------------------------------

def sales() -> dict:
    rows = db.query("SELECT day, metric, coalesce(sum(value),0) AS v FROM kpi_daily WHERE channel='shopify' AND category='' "
                    "AND metric IN ('revenue','orders') AND day >= current_date - 13 GROUP BY day, metric")
    by: dict[str, dict] = {}
    for r in rows:
        by.setdefault(r["day"].isoformat(), {})[r["metric"]] = float(r["v"])
    today = dt.date.today()
    days = [(today - dt.timedelta(days=i)).isoformat() for i in range(13, -1, -1)]
    series = [{"day": d, "revenue": by.get(d, {}).get("revenue", 0.0), "orders": by.get(d, {}).get("orders", 0.0)} for d in days]
    last7 = series[-7:]
    return {"today": series[-1], "week_revenue": round(sum(x["revenue"] for x in last7), 2),
            "week_orders": int(sum(x["orders"] for x in last7)), "days": series}


# --- Veze ------------------------------------------------------------------------------

def connections() -> list[dict]:
    from .tools import social
    out = [{"name": "Shopify", "ok": True, "note": "vetrinio.com"}]
    for key, name in (("vibiz", "Vibiz (Instagram, Facebook)"), ("tiktok", "TikTok"), ("pinterest", "Pinterest"),
                      ("google", "Google Merchant"), ("instagram", "Instagram (direktno)")):
        v = social.get_integration(key)
        if not v:
            out.append({"name": name, "ok": False, "note": "nije povezano"})
            continue
        exp = v.get("expires_at")
        note = "povezano"
        if v.get("username") and len(v["username"]) <= 24:
            note = "@" + v["username"]
        ok = True
        if exp and not v.get("refresh_token") and exp < time.time():
            ok, note = False, "prijava istekla"
        out.append({"name": name, "ok": ok, "note": note})
    sync = social.get_integration("vibiz_offers") or {}
    return out + [{"name": "Vibiz katalog", "ok": bool(sync.get("map")),
                   "note": f"{len(sync.get('map') or {})} artikala" + (
                       f", osvježeno {dt.datetime.fromtimestamp(sync['synced_at'], TZ):%d.%m. %H:%M}" if sync.get("synced_at") else "")}]


# --- Objave ----------------------------------------------------------------------------

def own_posts() -> list[dict]:
    rows = db.query("SELECT id, status, payload, created_at FROM actions WHERE action_type='social.publish_post' "
                    "AND status IN ('scheduled','awaiting_approval','approved') ORDER BY id DESC LIMIT 20")
    out = []
    for r in rows:
        p = r["payload"] if isinstance(r["payload"], dict) else {}
        out.append({"id": r["id"], "source": "agencija", "status": r["status"],
                    "platforms": p.get("platforms") or ([p["platform"]] if p.get("platform") else []),
                    "text": (p.get("text") or p.get("title") or "")[:140], "when": p.get("scheduled_at")})
    return out


def vibiz_data() -> dict:
    from .tools import social, vibiz
    if not social.get_integration("vibiz"):
        return {"connected": False}
    with vibiz.Session(timeout=40) as s:
        bill = vibiz.billing(s)
        sched = vibiz.posts(s, "scheduled", 30)
        drafts = vibiz.posts(s, "draft", 30)
        published = vibiz.posts(s, "published", 10)
    return {"connected": True, "billing": bill, "scheduled": sched, "drafts": drafts, "published": published}


def overview() -> dict:
    vz = _cached("vibiz", 120, vibiz_data)
    return {
        "spend": _cached("spend", 30, spend),
        "sales": _cached("sales", 60, sales),
        "connections": _cached("conn", 60, connections),
        "jobs": _cached("jobs", 300, jobs_schedule),
        "posts": _cached("posts", 30, own_posts),
        "vibiz": vz,
        "generated": time.time(),
    }
