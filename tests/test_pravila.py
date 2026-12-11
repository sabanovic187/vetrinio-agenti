"""Testovi tvrdih pravila: Kontrolor i politika autonomije (bez baze i mreže)."""
from agencija import config
from agencija.kontrolor import check_rules
from agencija.policy import APPROVAL, AUTO, BLOCK, decide

BRAND = {"has_supplements": True, "limits": {"daily_ad_budget_eur": 50, "max_budget_shift_pct": 20,
                                           "max_auto_discount_pct": 10, "max_discount_pct": 30}}
POLICY = config.policy()


# --- Kontrolor -----------------------------------------------------------------

def test_oglasi_iskljuceni_kad_je_limit_nula():
    r = check_rules("ads.pause", {}, {"limits": {"daily_ad_budget_eur": 0}})
    assert r.verdict == "block"


def test_budzet_preko_tvrdog_limita_blokiran():
    r = check_rules("ads.change_budget", {"current_daily_budget_eur": 20, "new_daily_budget_eur": 22,
                                          "account_daily_total_after_eur": 60}, BRAND)
    assert r.verdict == "block"
    assert any(f.rule == "ads_hard_limit" for f in r.findings)


def test_veliki_pomak_budzeta_ide_na_pregled():
    r = check_rules("ads.change_budget", {"current_daily_budget_eur": 10, "new_daily_budget_eur": 15,
                                          "account_daily_total_after_eur": 40}, BRAND)
    assert r.verdict == "review"


def test_promjena_budzeta_bez_brojki_blokirana():
    r = check_rules("ads.change_budget", {"new_daily_budget_eur": 15}, BRAND)
    assert r.verdict == "block"


def test_popusti():
    assert check_rules("shopify.create_discount", {"percent": 10, "title": "x", "code": "A"}, BRAND).verdict == "allow"
    assert check_rules("shopify.create_discount", {"percent": 20, "title": "x", "code": "A"}, BRAND).verdict == "review"
    assert check_rules("shopify.create_discount", {"percent": 40, "title": "x", "code": "A"}, BRAND).verdict == "block"


def test_snizenje_bez_omnibus_cijene_blokirano():
    p = {"text": "Samo ovaj vikend -30% na sve igračke!"}
    assert check_rules("social.publish_post", p, BRAND).verdict == "block"
    p["lowest_price_30d_shown"] = True
    assert check_rules("social.publish_post", p, BRAND).verdict != "block"


def test_zdravstvene_tvrdnje_i_kilogrami():
    assert check_rules("social.publish_post", {"text": "Ovaj čaj liječi nesanicu"}, BRAND).verdict == "block"
    assert check_rules("social.publish_post", {"text": "Lose 10 kg in 2 weeks!"}, BRAND).verdict == "block"
    assert check_rules("social.publish_post", {"text": "Garantiert Ergebnisse in 7 Tagen"}, BRAND).verdict == "block"


def test_suplementi_idu_na_pregled():
    r = check_rules("social.publish_post", {"text": "Protein doprinosi rastu mišićne mase."}, BRAND)
    assert r.verdict == "review"


def test_lazna_recenzija_i_ai_osoba():
    assert check_rules("social.publish_post", {"text": "Super!", "presents_as_review": True}, BRAND).verdict == "block"
    assert check_rules("social.publish_post", {"text": "Pogledaj", "contains_ai_person": True}, BRAND).verdict == "block"
    ok = {"text": "Pogledaj", "contains_ai_person": True, "ai_label": True}
    assert check_rules("social.publish_post", ok, BRAND).verdict == "allow"


def test_obicna_objava_prolazi():
    r = check_rules("social.publish_post", {"text": "Tri ideje za šetnju sa psom kad pada kiša."}, BRAND)
    assert r.verdict == "allow"


# --- Politika ------------------------------------------------------------------

def test_zabranjeno_uvijek_blokirano():
    assert decide("shopify.delete_product", "allow", POLICY).outcome == BLOCK
    assert decide("shopify.refund", "allow", POLICY).outcome == BLOCK


def test_pauza_blokira_sve():
    assert decide("social.publish_post", "allow", POLICY, paused=True).outcome == BLOCK


def test_visok_rizik_uvijek_odobrenje():
    pol = {"channels": {"shop": {"autonomous": True}},
           "action_types": {"shopify.change_price": {"channel": "shop", "risk": "high"}}}
    assert decide("shopify.change_price", "allow", pol).outcome == APPROVAL


def test_kanal_nije_autonoman_trazi_odobrenje():
    assert decide("social.publish_post", "allow", POLICY).outcome == APPROVAL


def test_autonoman_kanal_izvrsava_sam_osim_kad_kontrolor_trazi_pregled():
    pol = {"channels": {"social": {"autonomous": True}},
           "action_types": {"social.publish_post": {"channel": "social", "risk": "low"}}}
    assert decide("social.publish_post", "allow", pol).outcome == AUTO
    assert decide("social.publish_post", "review", pol).outcome == APPROVAL
    assert decide("social.publish_post", "block", pol).outcome == BLOCK


def test_oglasi_u_fazi_citanja():
    pol = {"channels": {"ads": {"autonomous": True, "read_only": True}},
           "action_types": {"ads.pause": {"channel": "ads", "risk": "low"}}}
    assert decide("ads.pause", "allow", pol).outcome == APPROVAL


def test_nepoznata_radnja_nikad_automatski():
    assert decide("nesto.novo", "allow", POLICY).outcome == APPROVAL


def test_svi_agenti_imaju_upute():
    from agencija.toolkit import AGENTS
    for name in AGENTS:
        assert config.prompt(name)
