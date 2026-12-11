"""Integracija s pravim Postgresom. Pokreće se samo ako je DATABASE_URL postavljen."""
import os

import pytest

pytestmark = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="nema DATABASE_URL")


@pytest.fixture(autouse=True)
def _setup():
    from agencija import config, db
    db.ensure_brands(config.settings()["brands"])
    db.set_paused(False)
    yield
    db.set_paused(False)


def test_put_radnje_kroz_odobrenje():
    from agencija import actions, db
    r = actions.propose("store", "social", "social.publish_post",
                        {"platform": "instagram", "text": "Tri ideje za šetnju po kiši."}, "test")
    assert r["status"] == "awaiting_approval"
    res = actions.owner_decision(r["action_id"], True)
    assert res["status"] == "needs_integration"      # objave na mreže povezujemo u Fazi 2
    row = db.one("SELECT status, decided_by FROM actions WHERE id = %s", (r["action_id"],))
    assert row == {"status": "needs_integration", "decided_by": "owner"}


def test_odbijanje():
    from agencija import actions
    r = actions.propose("store", "social", "social.publish_post", {"text": "Zdravo"}, "test")
    assert actions.owner_decision(r["action_id"], False)["status"] == "rejected"
    # druga odluka na istu radnju ne mijenja ništa
    assert actions.owner_decision(r["action_id"], True)["status"] == "rejected"


def test_zabrane_i_kontrolor():
    from agencija import actions
    assert actions.propose("store", "shop_support", "shopify.delete_product", {"product_id": "x"}, "t")["status"] == "blocked"
    r = actions.propose("store", "shop_support", "shopify.create_discount",
                        {"title": "x", "code": "X", "percent": 45}, "t")
    assert r["status"] == "blocked" and any(f["rule"] == "discount_max" for f in r["findings"])


def test_pauza():
    from agencija import actions, db
    db.set_paused(True)
    assert db.is_paused()
    r = actions.propose("store", "social", "social.publish_post", {"text": "Zdravo"}, "t")
    assert r["status"] == "blocked"


def test_automatsko_izvrsenje_kad_je_kanal_autonoman(monkeypatch):
    from agencija import actions, config
    pol = {**config.policy(), "channels": {**config.policy()["channels"], "seo": {"autonomous": True}}}
    monkeypatch.setattr(config, "policy", lambda: pol)
    monkeypatch.setitem(actions.EXECUTORS, "shopify.update_product_seo", lambda brand, p: {"ok": p["product_id"]})
    r = actions.propose("store", "seo", "shopify.update_product_seo",
                        {"product_id": "gid://shopify/Product/1", "seo_title": "Igračka za pse"}, "t")
    assert r["status"] == "executed"


def test_alati_memorije_i_zadaci():
    from agencija import toolkit
    tools = toolkit.common_tools("store", "copywriter", client=None)
    cid = tools["save_creative"].fn(kind="post", body="Tekst", language="de")["creative_id"]
    assert any(c["id"] == cid for c in tools["list_creatives"].fn())
    tools["save_note"].fn(topic="istrazivanje", body="Konkurent X ima besplatnu dostavu od 29 EUR")
    assert tools["read_notes"].fn(topic="istraz")
    d = toolkit.director_tools()
    assert "task_id" in d["create_task"].fn(brand="store", agent="copywriter", title="T", brief="B")
    assert "Nepoznat agent" in d["create_task"].fn(brand="store", agent="nepostojeci", title="T", brief="B")
    assert d["list_tasks"].fn()


def test_api_zastita():
    from fastapi.testclient import TestClient
    from agencija.api import app
    os.environ["AGENCIJA_API_TOKEN"] = "tajna"
    with TestClient(app) as c:
        assert c.get("/health").json()["ok"] is True
        assert c.post("/jobs/daily_report").status_code == 401
        assert c.post("/jobs/nema", headers={"x-agencija-token": "tajna"}).status_code == 404
