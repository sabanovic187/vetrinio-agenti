"""Rotacija marketinga kroz kategorije superstorea.

Tri sloja:
  1. Izviđanje: organske objave se rotiraju kroz SVE kategorije (besplatno).
  2. Test: svake sedmice nekoliko kategorija dobije mali, jednak budžet (test_share).
  3. Pobjednici: kategorije koje su prošle test dijele ostatak budžeta.

Kategorija prelazi iz testa u pobjednike tek uz dovoljno podataka (min_orders) i ROAS iznad
praga; pobjednik koji predugo ostane ispod praga vraća se u rotaciju.

Čiste funkcije (bez baze) su na vrhu, da se lako testiraju; ispod su funkcije koje rade s bazom.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

WAITING, TESTING, WINNER, PAUSED = "waiting", "testing", "winner", "paused"


# --- Pripadnost proizvoda kategoriji ------------------------------------------------------

def category_of(product: dict, categories: dict) -> str | None:
    """Proizvod (productType, tags) -> slug kategorije. Prvo se gleda Product type, pa tagovi."""
    ptype = (product.get("productType") or "").strip().lower()
    tags = {t.strip().lower() for t in (product.get("tags") or [])}
    for slug, c in categories.items():
        if ptype and ptype in {p.lower() for p in c.get("product_types", [])}:
            return slug
    for slug, c in categories.items():
        if tags & {t.lower() for t in c.get("tags", [])}:
            return slug
    return None


# --- Prelazak između statusa -------------------------------------------------------------

@dataclass
class Stats:
    orders: int = 0                 # narudžbe iz kategorije u periodu testa
    roas: float | None = None       # ROAS oglasa kategorije u periodu testa
    days_in_status: int = 0
    days_below_roas: int = 0        # dani zaredom ispod praga (za pobjednike)


def evaluate(status: str, s: Stats, rot: dict, min_roas: float | None) -> tuple[str, str]:
    """Vraća (novi_status, razlog)."""
    if status == TESTING:
        if s.days_in_status < int(rot.get("test_days", 7)):
            return TESTING, "Test još traje."
        if min_roas is None:
            return WAITING, "Test završen, ali prag ROAS-a nije postavljen; ne mogu proglasiti pobjednika."
        enough = s.orders >= int(rot["promote"].get("min_orders", 10))
        if enough and s.roas is not None and s.roas >= min_roas:
            return WINNER, f"Prošao test: {s.orders} narudžbi, ROAS {s.roas:.2f} ≥ {min_roas}."
        if not enough:
            return WAITING, f"Premalo podataka ({s.orders} narudžbi); vraća se u rotaciju."
        return WAITING, f"ROAS {s.roas if s.roas is not None else 'nepoznat'} ispod praga {min_roas}; vraća se u rotaciju."
    if status == WINNER:
        if s.days_below_roas >= int(rot["demote"].get("max_days_below_roas", 7)):
            return WAITING, f"{s.days_below_roas} dana ispod praga ROAS-a; vraća se u rotaciju."
        return WINNER, "I dalje pobjednik."
    return status, "Bez promjene."


# --- Plan sedmice ------------------------------------------------------------------------

def plan_week(states: list[dict], rot: dict, daily_budget: float, week_start: dt.date,
              names: dict[str, str] | None = None) -> dict:
    """states: [{category, status, last_tested}] NAKON evaluate(). Vraća plan sedmice."""
    names = names or {}
    active = [s for s in states if s["status"] != PAUSED]
    winners = sorted(s["category"] for s in active if s["status"] == WINNER)
    still_testing = sorted(s["category"] for s in active if s["status"] == TESTING)

    slots = max(0, int(rot.get("test_slots_per_week", 3)) - len(still_testing))
    waiting = [s for s in active if s["status"] == WAITING]
    # Prvo kategorije koje nikad nisu testirane, pa one testirane najdavnije
    waiting.sort(key=lambda s: (s.get("last_tested") is not None, s.get("last_tested") or dt.date.min, s["category"]))
    new_tests = [s["category"] for s in waiting[:slots]]
    tests = still_testing + new_tests

    budget = max(0.0, float(daily_budget or 0))
    test_total = round(budget * float(rot.get("test_share", 0.25)), 2) if tests else 0.0
    winner_total = round(budget - test_total, 2) if winners else 0.0
    per_test = round(test_total / len(tests), 2) if tests else 0.0
    per_winner = round(winner_total / len(winners), 2) if winners else 0.0

    # Organske objave: sve aktivne kategorije redom, s pomakom po sedmici da se pokrije sve
    order = sorted(s["category"] for s in active)
    per_day = int(rot.get("organic_posts_per_day", 1))
    offset = (week_start.isocalendar()[1] * per_day * 7) % len(order) if order else 0
    organic = {}
    for d in range(7):
        day = (week_start + dt.timedelta(days=d)).isoformat()
        organic[day] = [order[(offset + d * per_day + k) % len(order)] for k in range(per_day)] if order else []

    notes = []
    if budget <= 0:
        notes.append("Budžet za oglase je 0: ove sedmice radi samo organsko izviđanje.")
    elif not winners:
        notes.append(f"Još nema pobjednika: od {budget} EUR dnevno troši se samo test dio ({test_total} EUR).")

    return {
        "week_start": week_start.isoformat(),
        "mode": "organic" if budget <= 0 else "paid",
        "daily_budget_eur": budget,
        "test": [{"category": c, "name": names.get(c, c), "new": c in new_tests, "daily_eur": per_test} for c in tests],
        "winners": [{"category": c, "name": names.get(c, c), "daily_eur": per_winner} for c in winners],
        "test_daily_total_eur": test_total,
        "winners_daily_total_eur": winner_total,
        "organic": organic,
        "notes": notes,
    }


# --- Rad s bazom ---------------------------------------------------------------------------

def _min_roas(brand_cfg: dict, rot: dict) -> float | None:
    v = rot.get("promote", {}).get("min_roas")
    if v is None:
        v = brand_cfg.get("limits", {}).get("min_roas")
    return float(v) if v is not None else None


def ensure_categories(brand: str) -> None:
    from . import config, db
    for slug in config.settings().get("categories", {}):
        db.execute("INSERT INTO category_state (brand, category) VALUES (%s, %s) ON CONFLICT DO NOTHING", (brand, slug))


def _stats(brand: str, category: str, since: dt.date, min_roas: float | None) -> Stats:
    from . import db
    orders = db.one("SELECT coalesce(sum(value),0) AS v FROM kpi_daily WHERE brand=%s AND category=%s "
                    "AND channel='shopify' AND metric='orders' AND day >= %s", (brand, category, since))["v"]
    ads = db.one("SELECT coalesce(sum(value) FILTER (WHERE metric='spend'),0) AS spend, "
                 "coalesce(sum(value) FILTER (WHERE metric='attributed_revenue'),0) AS rev FROM kpi_daily "
                 "WHERE brand=%s AND category=%s AND channel IN ('meta','google') AND day >= %s", (brand, category, since))
    roas = float(ads["rev"]) / float(ads["spend"]) if float(ads["spend"]) > 0 else None
    below = 0
    if min_roas is not None:
        days = db.query("SELECT day, sum(value) FILTER (WHERE metric='spend') AS spend, "
                        "sum(value) FILTER (WHERE metric='attributed_revenue') AS rev FROM kpi_daily "
                        "WHERE brand=%s AND category=%s AND channel IN ('meta','google') AND day >= current_date - 30 "
                        "GROUP BY day ORDER BY day DESC", (brand, category))
        for d in days:
            if d["spend"] and float(d["spend"]) > 0 and float(d["rev"] or 0) / float(d["spend"]) < min_roas:
                below += 1
            else:
                break
    return Stats(orders=int(orders), roas=roas, days_below_roas=below)


def update_and_plan(brand: str, today: dt.date | None = None) -> dict:
    """Ažurira statuse kategorija i pravi plan za ovu sedmicu. Poziva se svakog ponedjeljka."""
    from . import config, db
    today = today or dt.date.today()
    week_start = today - dt.timedelta(days=today.weekday())
    st = config.settings()
    rot, cats = st["rotation"], st.get("categories", {})
    brand_cfg = config.brand(brand)
    min_roas = _min_roas(brand_cfg, rot)
    ensure_categories(brand)

    changes = []
    states = db.query("SELECT category, status, since, last_tested FROM category_state WHERE brand=%s", (brand,))
    for s in states:
        if s["category"] not in cats:
            continue
        stats = _stats(brand, s["category"], s["since"], min_roas)
        stats.days_in_status = (today - s["since"]).days
        new, why = evaluate(s["status"], stats, rot, min_roas)
        if new != s["status"]:
            db.execute("UPDATE category_state SET status=%s, since=%s WHERE brand=%s AND category=%s",
                       (new, today, brand, s["category"]))
            changes.append({"category": s["category"], "from": s["status"], "to": new, "why": why})
            s["status"], s["since"] = new, today

    states = [s for s in states if s["category"] in cats]
    plan = plan_week(states, rot, float(brand_cfg["limits"].get("daily_ad_budget_eur") or 0), week_start,
                     {k: v.get("name", k) for k, v in cats.items()})
    for t in plan["test"]:
        if t["new"] and plan["mode"] == "paid":     # bez budžeta nema testa; kategorije samo čekaju red
            db.execute("UPDATE category_state SET status='testing', since=%s, last_tested=%s WHERE brand=%s AND category=%s",
                       (today, today, brand, t["category"]))
    plan["changes"] = changes
    db.execute("INSERT INTO rotation_weeks (brand, week_start, plan) VALUES (%s,%s,%s) "
               "ON CONFLICT (brand, week_start) DO UPDATE SET plan = EXCLUDED.plan, created_at = now()",
               (brand, week_start, plan))
    return plan


def current_plan(brand: str) -> dict | None:
    from . import db
    row = db.one("SELECT plan FROM rotation_weeks WHERE brand=%s ORDER BY week_start DESC LIMIT 1", (brand,))
    return row["plan"] if row else None


def format_plan(plan: dict) -> str:
    """Kratak tekst plana za Telegram."""
    lines = []
    if plan["test"] and plan["mode"] == "organic":
        lines.append("Na redu za test kad uključiš oglase: " + ", ".join(t["name"] for t in plan["test"]))
    elif plan["test"]:
        lines.append("Test: " + ", ".join(f"{t['name']}{' (novo)' if t['new'] else ''} {t['daily_eur']} EUR/dan" for t in plan["test"]))
    if plan["winners"]:
        lines.append("Pobjednici: " + ", ".join(f"{w['name']} {w['daily_eur']} EUR/dan" for w in plan["winners"]))
    for c in plan.get("changes", []):
        lines.append(f"{c['category']}: {c['from']} → {c['to']} ({c['why']})")
    lines += plan.get("notes", [])
    return "\n".join(lines)
