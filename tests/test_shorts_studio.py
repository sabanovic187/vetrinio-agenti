"""Studio: loginovi/pozivnice, izolacija kancelarija, validacija scenarija, radnik. Bez OpenAI-ja i bez Kokoro modela."""
import json
import os
import tempfile

import pytest

os.environ.setdefault("STUDIO_DATA", tempfile.mkdtemp())
os.environ.setdefault("STUDIO_SECRET", "x" * 40)
os.environ["STUDIO_RUNNER"] = "0"
os.environ["STUDIO_PUBLIC_URL"] = "http://testserver"
os.environ["STUDIO_WORKER_TOKEN"] = "w" * 40

from fastapi.testclient import TestClient  # noqa: E402

from studio import auth, db, writer  # noqa: E402
from studio.web import app  # noqa: E402


def _login_via_invite(c, url):
    tok = url.rsplit("/", 1)[1]
    r = c.post("/api/invite", json={"token": tok, "password": "tajna-lozinka-123"})
    assert r.status_code == 200, r.text
    return r.json()["username"]


@pytest.fixture(scope="module")
def setup():
    admin = TestClient(app)
    uid = db.ex("INSERT INTO users(username, is_admin) VALUES ('admin', 1)")
    _login_via_invite(admin, auth.new_invite(uid))
    r1 = admin.post("/api/admin/office", json={"name": "Creepy One", "template": "creepy_stories", "username": "ana"})
    r2 = admin.post("/api/admin/office", json={"name": "True Two", "template": "true_stories", "username": "bane"})
    assert r1.status_code == 200 and r2.status_code == 200
    ana, bane = TestClient(app), TestClient(app)
    _login_via_invite(ana, r1.json()["invite"])
    _login_via_invite(bane, r2.json()["invite"])
    return admin, ana, bane, r1.json()["office_id"], r2.json()["office_id"]


def test_isolation(setup):
    admin, ana, bane, o1, o2 = setup
    assert ana.get(f"/api/office/{o1}").status_code == 200
    assert ana.get(f"/api/office/{o2}").status_code == 403
    assert bane.get(f"/api/office/{o1}").status_code == 403
    assert admin.get(f"/api/office/{o2}").status_code == 200
    assert [o["id"] for o in ana.get("/api/me").json()["offices"]] == [o1]
    assert ana.get("/api/admin/users").status_code == 403


def test_job_and_media_access(setup):
    admin, ana, bane, o1, o2 = setup
    jid = ana.post(f"/api/office/{o1}/job", json={"topic": "doorbell camera"}).json()["id"]
    assert bane.get(f"/media/{jid}/video").status_code == 403
    assert bane.post(f"/api/job/{jid}/decision", json={"ok": True}).status_code == 403
    assert TestClient(app).get(f"/api/office/{o1}").status_code == 401


def test_invite_single_use_and_login(setup):
    c = TestClient(app)
    assert c.post("/api/login", json={"username": "ana", "password": "pogresna"}).status_code == 401
    assert c.post("/api/login", json={"username": "ana", "password": "tajna-lozinka-123"}).status_code == 200
    assert c.post("/api/invite", json={"token": "nepostojeci", "password": "x" * 12}).status_code == 400


def test_settings_validation(setup):
    admin, ana, bane, o1, o2 = setup
    assert ana.post(f"/api/office/{o1}/settings", json={"videos_per_day": 2, "profile_yaml": "nije: [yaml"}).status_code == 400
    prof = ana.get(f"/api/office/{o1}").json()["office"]["profile_yaml"]
    assert ana.post(f"/api/office/{o1}/settings", json={"videos_per_day": 9, "profile_yaml": prof}).status_code == 200
    assert db.office(o1)["videos_per_day"] == 4


def test_worker_flow(setup):
    admin, ana, bane, o1, o2 = setup
    c = TestClient(app)
    assert c.get("/api/worker/task").status_code == 401
    jid = db.ex("INSERT INTO jobs(office_id) VALUES (?)", (o1,))
    db.ex("INSERT INTO image_tasks(job_id, idx, prompt) VALUES (?, 0, 'a dark hallway')", (jid,))
    h = {"X-Worker-Token": "w" * 40}
    t = c.get("/api/worker/task", headers=h).json()
    assert t["prompt"] == "a dark hallway"
    assert c.post(f"/api/worker/task/{t['id']}", headers=h, files={"image": ("a.png", b"notpng", "image/png")}).status_code == 400
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 100
    assert c.post(f"/api/worker/task/{t['id']}", headers=h, files={"image": ("a.png", png, "image/png")}).status_code == 200
    assert db.one("SELECT status FROM image_tasks WHERE id = ?", (t["id"],))["status"] == "done"


def test_first_run_setup(monkeypatch):
    import httpx
    from studio import web
    sent = {}
    monkeypatch.setenv("STUDIO_SETUP_TG_TOKEN", "t")
    monkeypatch.setenv("STUDIO_SETUP_CHAT_ID", "1")
    monkeypatch.setattr(httpx, "post", lambda url, **kw: sent.update(kw["json"]) or None)
    db.ex("UPDATE users SET is_admin = 0 WHERE username = 'admin'")   # simuliraj prazan studio
    try:
        c = TestClient(app)
        assert c.get("/api/setup").json()["needed"] is True
        assert c.post("/api/setup/code").status_code == 200
        code = sent["text"].split(": ")[1].split()[0]
        assert c.post("/api/setup", json={"code": "000000" if code != "000000" else "111111", "username": "x", "password": "y" * 12}).status_code == 400
        assert c.post("/api/setup", json={"code": code, "username": "Boss", "password": "y" * 12}).status_code == 200
        assert c.get("/api/setup").json()["needed"] is False
        assert c.get("/api/admin/settings").status_code == 200
        r = c.post("/api/admin/settings", json={"openai_key": "sk-test", "max_openai_images_per_day": 9999}).json()
        assert r["openai_key_set"] is True and "openai_key" not in r and r["max_openai_images_per_day"] == 500
        assert c.post("/api/setup/code").status_code == 400
    finally:
        db.ex("UPDATE users SET is_admin = 1 WHERE username = 'admin'")


def test_writer_validate():
    raw = {"title_card": "What did you hear?", "topic": "x",
           "lines": [{"caption": f"Line {i}.", "say": f"Line {i}.", "scene": s, "pause": 0.3}
                     for i, s in enumerate([1, 1, 3, 2, 4, 5, 9])],
           "scenes": [{"prompt": f"p{i}"} for i in range(7)], "youtube": {"title": "T", "description": "D", "tags": ["a"]}}
    s = writer.validate(raw, 7)
    scenes = [l["scene"] for l in s["lines"]]
    assert scenes == sorted(scenes) and max(scenes) <= 6 and min(scenes) >= 1
    assert s["lines"][-1]["pause"] == 0.0
    with pytest.raises(ValueError):
        writer.validate({"title_card": "x", "lines": [], "scenes": [], "youtube": {}}, 7)


def test_custom_office_profile(setup, monkeypatch):
    admin, ana, bane, o1, o2 = setup
    from studio import openai_api
    fake = {"name": "Noir Tales", "format": "f", "title_card": "t", "story_rules": ["a"], "voice": "bm_george (deep)",
            "voice_speed": 3, "scenes": 20, "image_style": "noir comic", "sound": {"ambience": "soft"},
            "youtube": {}, "topics_seed": ["x"]}
    monkeypatch.setattr(openai_api, "chat_json", lambda s, u, model=None: dict(fake))
    assert admin.post("/api/admin/office", json={"name": "N", "template": "custom", "username": "cira", "idea": "kratko"}).status_code == 400
    r = admin.post("/api/admin/office", json={"name": "Noir", "template": "custom", "username": "cira",
                                              "idea": "Detektivske priče u noir stilu sa dubokim glasom"})
    assert r.status_code == 200, r.text
    p = db.office(r.json()["office_id"])["profile"]
    assert p["voice"] == "bm_george" and p["scenes"] == 9 and p["voice_speed"] == 1.15
    g = ana.post(f"/api/office/{o1}/profile/generate", json={"idea": "Kraće priče, muški dubok glas, noir stil"})
    assert g.status_code == 200 and "Noir Tales" in g.json()["profile_yaml"]
    assert bane.post(f"/api/office/{o1}/profile/generate", json={"idea": "xxxxxxxxxxxxxxxxxxxxxx"}).status_code == 403


def test_anim_validate_and_build():
    import copy
    from studio import animate
    spec = animate.validate(copy.deepcopy(animate.EXAMPLE))
    spans = [(0.2 + i * 2, 1.9 + i * 2) for i in range(len(spec["lines"]))]
    ep = animate.build_ep(spec, spans, spans[-1][1] + 1.5)
    assert ep["scene"] == "street" and ep["numbers"][-1]["text"] == "0"
    assert all(k["t"] <= ep["duration"] for a in ep["actors"] for k in a["track"])
    bad = copy.deepcopy(animate.EXAMPLE)
    bad["chuck"][0]["pose"] = "backflip"
    with pytest.raises(ValueError):
        animate.validate(bad)
    bad = copy.deepcopy(animate.EXAMPLE)
    bad["fx"][0]["t"] = "L9.end"
    with pytest.raises(ValueError):
        animate.validate(bad)
