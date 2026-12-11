"""Rotacija kategorija i pravila Kontrolora za superstore."""
import datetime as dt
import os

import pytest

from agencija import config
from agencija.kontrolor import check_rules
from agencija.rotation import TESTING, WAITING, WINNER, Stats, category_of, evaluate, plan_week

ROT = config.settings()["rotation"]
CATS = config.settings()["categories"]
STORE = {"has_supplements": True, "limits": {"daily_ad_budget_eur": 100, "max_budget_shift_pct": 20,
                                           "max_auto_discount_pct": 10, "max_discount_pct": 30}}
MON = dt.date(2026, 12, 14)


def _states(**status):
    return [{"category": c, "status": status.get(c, WAITING), "last_tested": None} for c in CATS]


# --- Kategorija proizvoda ----------------------------------------------------------

def test_kategorija_po_tagu_i_tipu():
    cats = {"pets": {"tags": ["pets"], "product_types": ["Pet Toys"]}, "toys": {"tags": ["toys"]}}
    assert category_of({"productType": "Pet toys", "tags": []}, cats) == "pets"
    assert category_of({"productType": "", "tags": ["Toys", "sale"]}, cats) == "toys"
    assert category_of({"productType": "Nešto", "tags": ["xyz"]}, cats) is None


def test_prihod_po_kategoriji(monkeypatch):
    from agencija.tools import shopify
    li = lambda tag, amount, q: {"node": {"title": "x", "quantity": q, "sku": None,
                                         "originalTotalSet": {"shopMoney": {"amount": str(amount)}},
                                         "product": {"productType": "", "tags": [tag]}}}
    orders = [{"lineItems": {"edges": [li("pets", 20, 1), li("pets", 10, 2), li("toys", 15, 1)]}},
              {"lineItems": {"edges": [li("nepoznato", 5, 1)]}}]
    out = shopify.by_category(orders)
    assert out["pets"] == {"revenue": 30.0, "units": 3, "orders": 1}
    assert out["toys"]["orders"] == 1 and out["nerazvrstano"]["revenue"] == 5.0


# --- Prelazak statusa ----------------------------------------------------------------

def test_test_traje_sedmicu():
    assert evaluate(TESTING, Stats(orders=50, roas=5, days_in_status=3), ROT, 2.0)[0] == TESTING


def test_pobjednik_samo_uz_dovoljno_podataka_i_roas():
    assert evaluate(TESTING, Stats(orders=12, roas=2.5, days_in_status=7), ROT, 2.0)[0] == WINNER
    assert evaluate(TESTING, Stats(orders=3, roas=9.0, days_in_status=7), ROT, 2.0)[0] == WAITING   # premalo podataka
    assert evaluate(TESTING, Stats(orders=30, roas=1.2, days_in_status=7), ROT, 2.0)[0] == WAITING
    assert evaluate(TESTING, Stats(orders=30, roas=5, days_in_status=7), ROT, None)[0] == WAITING   # nema praga


def test_pobjednik_pada_nazad():
    assert evaluate(WINNER, Stats(days_below_roas=3), ROT, 2.0)[0] == WINNER
    assert evaluate(WINNER, Stats(days_below_roas=7), ROT, 2.0)[0] == WAITING


# --- Plan sedmice --------------------------------------------------------------------

def test_plan_bez_budzeta_je_samo_organski():
    p = plan_week(_states(), ROT, 0, MON)
    assert p["mode"] == "organic" and p["test_daily_total_eur"] == 0
    assert len(p["test"]) == 3                                    # kategorije su ipak na redu za test
    assert len(p["organic"]) == 7 and all(len(v) == 1 for v in p["organic"].values())


def test_plan_dijeli_budzet():
    p = plan_week(_states(pets=WINNER, toys=WINNER, kozmetika=TESTING), ROT, 100, MON)
    assert p["test_daily_total_eur"] == 25 and p["winners_daily_total_eur"] == 75
    assert [t["category"] for t in p["test"]][0] == "kozmetika"   # test koji još traje ostaje
    assert len(p["test"]) == 3 and all(t["daily_eur"] == 8.33 for t in p["test"])
    assert {w["category"] for w in p["winners"]} == {"pets", "toys"}


def test_rotacija_prvo_netestirane_pa_najstarije():
    st = _states()
    for s in st:
        s["last_tested"] = dt.date(2026, 11, 1) if s["category"] != "jewelry" else None
    st[0]["last_tested"] = dt.date(2026, 10, 1)                    # najdavnije testirana
    p = plan_week(st, ROT, 100, MON)
    assert [t["category"] for t in p["test"]][:2] == ["jewelry", st[0]["category"]]


def test_organski_raspored_pokriva_sve_kategorije_kroz_sedmice():
    seen = set()
    for w in range(3):
        p = plan_week(_states(), ROT, 0, MON + dt.timedelta(weeks=w))
        for cats in p["organic"].values():
            seen.update(cats)
    assert seen == set(CATS)


# --- Kontrolor: kategorije i test budžet -----------------------------------------------

def ad(**kw):
    base = {"current_daily_budget_eur": 8, "new_daily_budget_eur": 9, "account_daily_total_after_eur": 60}
    return {**base, **kw}


def test_oglas_mora_imati_kategoriju_i_sloj():
    r = check_rules("ads.change_budget", ad(), STORE, CATS, ROT)
    assert any(f.rule == "ads_category_slot" for f in r.findings)
    r = check_rules("ads.change_budget", ad(category="nepostoji", slot="test"), STORE, CATS, ROT)
    assert any(f.rule == "unknown_category" for f in r.findings)


def test_test_ne_smije_preci_svoj_dio_budzeta():
    ok = check_rules("ads.change_budget", ad(category="home", slot="test", test_daily_total_after_eur=25), STORE, CATS, ROT)
    assert ok.verdict == "allow"
    bad = check_rules("ads.change_budget", ad(category="home", slot="test", test_daily_total_after_eur=30), STORE, CATS, ROT)
    assert any(f.rule == "ads_test_limit" for f in bad.findings) and bad.verdict == "block"


def test_kozmetika():
    p = {"category": "kozmetika", "text": "Naša krema je potpuno bez hemikalija."}
    assert check_rules("social.publish_post", p, STORE, CATS, ROT).verdict == "block"
    p = {"category": "kozmetika", "text": "Dermatološki testirano."}
    assert check_rules("social.publish_post", p, STORE, CATS, ROT).verdict == "review"
    p["claim_evidence"] = "Izvještaj dobavljača 2026-11"
    assert check_rules("social.publish_post", p, STORE, CATS, ROT).verdict == "allow"


def test_igracke_i_bebe():
    p = {"category": "toys", "text": "100% sigurno za vaše dijete!", "age_range": "3+"}
    assert check_rules("social.publish_post", p, STORE, CATS, ROT).verdict == "block"
    p = {"category": "baby", "text": "Mekana dekica za bebe."}
    assert check_rules("social.publish_post", p, STORE, CATS, ROT).verdict == "review"     # nema uzrasta
    p["age_range"] = "0-12 mjeseci"
    assert check_rules("social.publish_post", p, STORE, CATS, ROT).verdict == "allow"


def test_elektronika_ce_oznaka():
    p = ad(category="elektronika", slot="winner")
    assert any(f.rule == "ce_marking" for f in check_rules("ads.change_budget", p, STORE, CATS, ROT).findings)
    p["ce_marked"] = True
    assert not any(f.rule == "ce_marking" for f in check_rules("ads.change_budget", p, STORE, CATS, ROT).findings)


def test_nakit_i_ljubimci():
    assert check_rules("social.publish_post", {"category": "jewelry", "text": "Hypoallergenic earrings"}, STORE, CATS, ROT).verdict == "review"
    assert check_rules("social.publish_post", {"category": "pets", "text": "Vet-approved snacks"}, STORE, CATS, ROT).verdict == "review"
    assert check_rules("social.publish_post", {"category": "home", "text": "Mekani jastuci za dnevni boravak"}, STORE, CATS, ROT).verdict == "allow"


def test_suplementi_samo_u_fitnessu():
    assert check_rules("social.publish_post", {"category": "fitness", "text": "Protein za oporavak"}, STORE, CATS, ROT).verdict == "review"
    assert check_rules("social.publish_post", {"category": "pets", "text": "Vitamin za sjajnu dlaku"}, STORE, CATS, ROT).verdict == "allow"


# --- Baza: sedmična rotacija od početka do kraja -------------------------------------------

@pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="nema DATABASE_URL")
def test_sedmicna_rotacija_u_bazi(monkeypatch):
    from agencija import db, rotation
    db.ensure_brands(config.settings()["brands"])
    db.execute("DELETE FROM category_state"); db.execute("DELETE FROM rotation_weeks"); db.execute("DELETE FROM kpi_daily")
    st = config.settings()
    p0 = rotation.update_and_plan("store", today=MON - dt.timedelta(days=7))      # budžet 0: niko ne ide u test
    assert p0["mode"] == "organic"
    assert {r["status"] for r in db.query("SELECT status FROM category_state")} == {"waiting"}
    assert "Na redu za test" in rotation.format_plan(p0)

    store = {**st["brands"]["store"], "limits": {**st["brands"]["store"]["limits"], "daily_ad_budget_eur": 100}}
    monkeypatch.setattr(config, "settings", lambda: {**st, "brands": {"store": store},
                                                     "rotation": {**st["rotation"], "promote": {"min_orders": 10, "min_roas": 2.0}}})

    p1 = rotation.update_and_plan("store", today=MON)
    first = [t["category"] for t in p1["test"]]
    assert len(first) == 3
    states = {r["category"]: r["status"] for r in db.query("SELECT category, status FROM category_state")}
    assert all(states[c] == "testing" for c in first)

    # prva testirana kategorija ima dobre rezultate, ostale ne
    win = first[0]
    for d in range(7):
        day = MON + dt.timedelta(days=d)
        db.execute("INSERT INTO kpi_daily VALUES (%s,'store','shopify',%s,'orders',3)", (day, win))
        db.execute("INSERT INTO kpi_daily VALUES (%s,'store','meta',%s,'spend',8)", (day, win))
        db.execute("INSERT INTO kpi_daily VALUES (%s,'store','meta',%s,'attributed_revenue',30)", (day, win))

    p2 = rotation.update_and_plan("store", today=MON + dt.timedelta(days=7))
    assert [w["category"] for w in p2["winners"]] == [win]
    assert not set(first) & {t["category"] for t in p2["test"]}          # nove kategorije na testu
    assert {c["category"] for c in p2["changes"]} == set(first)
    assert rotation.current_plan("store")["week_start"] == (MON + dt.timedelta(days=7)).isoformat()
