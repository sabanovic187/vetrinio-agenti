"""Kancelarija: prijava kodom s Telegrama, zaštita API-ja, odluke."""
import datetime as dt

import pytest
from fastapi.testclient import TestClient

from agencija import ured


@pytest.fixture
def c(monkeypatch):
    monkeypatch.setenv("AGENCIJA_API_TOKEN", "tajna")
    sent = []
    monkeypatch.setattr(ured.telegram, "send", lambda t, *a, **k: sent.append(t))
    ured._code.clear()
    cl = TestClient(ured.app, base_url="https://testserver")
    cl.sent = sent
    return cl


def _code(sent):
    import re
    return re.search(r"<b>(\d{6})</b>", sent[0]).group(1)


def test_bez_prijave_nema_podataka(c):
    assert c.get("/api/stanje").status_code == 401
    assert c.post("/api/odluka", json={"id": 1, "ok": True}, headers={"x-ured": "1"}).status_code == 401
    assert "Kancelarija" in c.get("/").text


def test_prijava_kodom(c, monkeypatch):
    c.post("/api/kod")
    assert c.post("/api/prijava", json={"code": "000000" if _code(c.sent) != "000000" else "111111"}).status_code == 401
    r = c.post("/api/prijava", json={"code": _code(c.sent)})
    assert r.status_code == 200 and "ured" in r.cookies
    monkeypatch.setattr(ured, "state", lambda: {"ok": 1})
    assert c.get("/api/stanje").json() == {"ok": 1}
    # kod se ne može iskoristiti dvaput
    c.cookies.clear()
    assert c.post("/api/prijava", json={"code": _code(c.sent)}).status_code == 401


def test_previse_pokusaja_ponisti_kod(c):
    c.post("/api/kod")
    good = _code(c.sent)
    bad = "000000" if good != "000000" else "111111"
    for _ in range(ured.MAX_TRIES):
        c.post("/api/prijava", json={"code": bad})
    assert c.post("/api/prijava", json={"code": good}).status_code == 401


def test_lazni_kolacic(c):
    c.cookies.set("ured", "abc")
    assert c.get("/api/stanje").status_code == 401


def test_odluka_trazi_zaglavlje(c, monkeypatch):
    c.post("/api/kod")
    c.post("/api/prijava", json={"code": _code(c.sent)})
    calls = []
    monkeypatch.setattr(ured.actions, "owner_decision", lambda i, ok: calls.append((i, ok)) or {"status": "executed"})
    assert c.post("/api/odluka", json={"id": 5, "ok": True}).status_code == 403
    assert c.post("/api/odluka", json={"id": 5, "ok": True}, headers={"x-ured": "1"}).json() == {"status": "executed"}
    assert calls == [(5, True)]


def test_stanje_iz_baze(monkeypatch):
    now = dt.datetime.now(dt.timezone.utc)

    def q(sql, params=None):
        if "FROM agent_live" in sql:
            return [{"agent": "copywriter", "job": "task:3", "task": "Zadatak #3: Opis za kameru", "started_at": now}]
        if "status = 'awaiting_approval'" in sql:
            return [{"id": 9, "agent": "social", "action_type": "social.publish_post", "reason": "Test",
                     "payload": {"title": "Pin", "images": ["https://cdn.shopify.com/x.jpg?v=1"], "platforms": ["pinterest"]},
                     "created_at": now}]
        if "FROM agent_runs WHERE finished_at" in sql:
            return [{"agent": "analyst", "job": "daily_report", "status": "ok", "summary": "", "t": now}]
        if "FROM tasks ORDER BY" in sql:
            return [{"id": 3, "agent": "copywriter", "title": "Opis za kameru", "created_by": "director", "created_at": now}]
        return []

    monkeypatch.setattr(ured.db, "query", q)
    monkeypatch.setattr(ured.db, "one", lambda sql, p=None: {"n": 0, "v": 0})
    monkeypatch.setattr(ured.db, "execute", lambda *a, **k: None)
    monkeypatch.setattr(ured.db, "is_paused", lambda: False)
    s = ured.state()
    assert s["agents"]["copywriter"]["status"] == "working"
    assert s["agents"]["social"]["status"] == "waiting" and s["approvals"][0]["image"].startswith("https://")
    assert {f["kind"] for f in s["feed"]} >= {"run", "task"}


def test_aplikacija_manifest_i_ikone(c):
    m = c.get("/manifest.webmanifest")
    assert m.status_code == 200 and m.json()["display"] == "standalone"
    assert c.get("/icon-192.png").headers["content-type"] == "image/png"
    assert c.get("/sw.js").status_code == 200
    assert c.get("/nesto.png").status_code == 404
    assert c.get("/health").json() == {"ok": True}
    assert c.get("/api/pregled").status_code == 401
