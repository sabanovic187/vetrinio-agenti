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


def _fake_timing(lines):
    words, spans, t = [], [], 0.1
    for i, l in enumerate(lines):
        a = t
        for w in l["say"].split():
            words.append([w, round(t, 2), round(t + 0.25, 2), i])
            t += 0.28
        spans.append([a, t])
        t += l["gap"]
    return words, spans, t + 1.5


def test_anim_examples_validate_and_build():
    import json
    from studio import animate, chuck_examples, chuck_writer
    for e in chuck_examples.ALL:
        chuck_writer.check_script(e)
        d = animate.validate_shots(e["direction"], e["lines"])
        assert animate.validate_shots(json.loads(json.dumps(d)), e["lines"]) == d     # pregled sličica vraća već provjerene kadrove
        words, spans, dur = _fake_timing(e["lines"])
        ep = animate.build_ep({"direction": d}, words, spans, dur)
        assert ep["shots"][0]["t0"] == 0 and abs(ep["shots"][-1]["t1"] - dur) < 1e-6
        assert all(s["t1"] > s["t0"] for s in ep["shots"])
        assert all(b["t"] - a["t"] >= 0.8 for a, b in zip(ep["fx"], ep["fx"][1:]))


def test_anim_rejects_bad_direction():
    import copy
    from studio import animate, chuck_examples
    e = chuck_examples.GRAVITY
    def bad(change):
        d = copy.deepcopy(e["direction"])
        change(d["shots"])
        with pytest.raises(ValueError):
            animate.validate_shots(d, e["lines"])
    bad(lambda s: s[0]["chuck"]["keys"][0].update(do="backflip"))
    bad(lambda s: s[3].update(at="2.banana"))
    bad(lambda s: s[0]["chuck"]["keys"][0].update(do="fall"))     # pad na mjestu koje ima tlo
    bad(lambda s: s.reverse())


def test_chuck_writer_flow(monkeypatch):
    """Cijeli put pisca s lažnim AI-jem: ideje, scenarij, kritičar traži preradu, činjenice, režija s jednom greškom."""
    import copy, json
    from studio import chuck_writer as cw, chuck_examples as ce, openai_api
    g = ce.GRAVITY
    script = {**{k: copy.deepcopy(g[k]) for k in ("topic", "title", "lines")}, "facts": [], "description": "d", "tags": ["a"]}
    calls = []
    broken = copy.deepcopy(g["direction"]); broken["shots"][0]["set"] = "nowhere"
    def chat(system, user, model=None, images=None, timeout=0):
        assert "json" in user.lower()
        if images:
            calls.append("review"); return {"ok": True}
        if system == cw.CRITIC:
            calls.append("critic"); two = "SCRIPT 1:" in user
            return {"scores": [6, 9] if two else [6], "best": 1 if two else 0, "notes": ["x"]}
        if system == cw.VIEWER:
            calls.append("viewer"); lost = calls.count("viewer") == 1
            return {"lines": [{"i": i, "clear": not (lost and i == 5), "follows": True} for i in range(len(g["lines"]))], "ideas": 1, "one_story": True}
        if system == cw.guide():
            calls.append("direct"); return copy.deepcopy(g["direction"] if "REJECTED" in user else broken)
        if '"ideas"' in user:
            calls.append("ideas"); return {"ideas": [{"question": "q?", "surprise": 9, "story": 8, "swipe": 20}]}
        calls.append("write"); return {"scripts": [copy.deepcopy(script)]} if '"scripts"' in user else copy.deepcopy(script)
    monkeypatch.setattr(openai_api, "chat_json", chat)
    monkeypatch.setattr(openai_api, "web_json", lambda *a, **k: {"errors": [], "sources": [{"title": "NASA", "url": "https://nasa.gov"}]})
    s = cw.write({"topics_seed": []}, [e["topic"] for e in cw.READY], None)     # zaliha potrošena
    assert calls == ["ideas", "write", "critic", "viewer", "write", "viewer", "critic", "direct", "direct"]
    assert s["score"] == 9 and s["sources"] and s["youtube"]["title"] == g["title"]
    json.dumps(s)
    assert cw.review(s, "x.jpg", {}) is None


def test_chuck_vocab_matches_engine(tmp_path):
    pytest.importorskip("skia")
    import json, subprocess, sys
    from studio import animate
    out = tmp_path / "v.json"
    subprocess.run([sys.executable, str(animate.HERE / "engine.py"), "vocab", str(out)], check=True)
    assert json.loads(out.read_text(encoding="utf-8")) == animate.V


def test_openai_json_word_always_present(monkeypatch):
    from studio import openai_api
    sent = []
    monkeypatch.setattr(openai_api, "_post", lambda path, payload, timeout=0: sent.append(payload) or
                        {"choices": [{"message": {"content": "{}"}}]})
    openai_api.chat_json("You are an editor.", "Rewrite this.", model="m")
    assert "json" in str(sent[0]["messages"]).lower()


def test_chuck_writer_refuses_script_nobody_understands(monkeypatch):
    import copy
    from studio import chuck_writer as cw, chuck_examples as ce, openai_api
    g = ce.GRAVITY
    script = {**{k: copy.deepcopy(g[k]) for k in ("topic", "title", "lines")}, "facts": [], "description": "d", "tags": []}
    def chat(system, user, model=None, images=None, timeout=0):
        if system == cw.CRITIC:
            return {"scores": [9, 9] if "SCRIPT 1:" in user else [9], "best": 0, "notes": []}
        if system == cw.VIEWER:
            return {"lines": [{"i": i, "clear": True, "follows": True} for i in range(len(g["lines"]))], "ideas": 6, "one_story": False}
        if '"ideas": [' in user:
            return {"ideas": [{"question": "q?"}]}
        return {"scripts": [copy.deepcopy(script)]} if '"scripts"' in user else copy.deepcopy(script)
    monkeypatch.setattr(openai_api, "chat_json", chat)
    with pytest.raises(ValueError, match="jasan"):
        cw.write_script({}, [], None)


def test_chuck_ready_scripts(monkeypatch):
    """Svaki gotov scenarij prolazi pravila, a server ih troši redom i bez ponavljanja."""
    from studio import chuck_writer as cw, chuck_examples as ce, openai_api
    bad = []
    for e in cw.READY:
        try:
            cw.check_script(e)
            cw.animate.validate_shots(e["direction"], e["lines"])      # svaka ima ručno složene kadrove
        except (ValueError, TypeError, AttributeError) as x:
            bad.append(f"{e['topic']}: {x}")
    assert not bad, "\n".join(bad)
    assert len({e["topic"] for e in cw.READY}) == len(cw.READY) == 20
    def no_ai(*a, **k):
        raise AssertionError("gotova epizoda s režijom ne smije zvati AI")
    monkeypatch.setattr(openai_api, "chat_json", no_ai)
    s = cw.write({}, [], None)
    assert s["topic"] == ce.JUMP["topic"] and s["reviewed"] and s["direction"]["shots"]
    assert cw.write({}, [s["topic"], cw.READY[1]["topic"]], None)["topic"] == ce.HOLE["topic"]
    for e in cw.READY:                                                  # nijedna ne zove AI, ni po naslovu
        assert cw.write({}, [], e["title"])["topic"] == e["topic"]


def test_story_ready_and_plan(monkeypatch, tmp_path):
    """Jezive priče: svaka iz zalihe je ispravna, ne zove AI, i svaki trenutak videa ima svoju sliku."""
    from PIL import Image
    from studio import openai_api, story_maker as sm
    def no_ai(*a, **k):
        raise AssertionError("gotova priča ne smije zvati AI")
    monkeypatch.setattr(openai_api, "chat_json", no_ai)
    used = []
    for _ in sm.READY:
        used.append(sm.write({}, used)["topic"])
    assert len(set(used)) == len(sm.READY) >= 10
    assert sm.write({}, [], sm.READY[3]["title"])["topic"] == sm.READY[3]["topic"]
    s = sm.write({}, [])
    img = tmp_path / "a.png"
    Image.new("RGB", (64, 96), (10, 10, 20)).save(img)
    words, spans, t = [], [], 0.
    for i, l in enumerate(s["lines"]):
        a = t
        for w in l["say"].split():
            words.append([w, t, t + .3, i])
            t += .3
        spans.append([a, t])
        t += l["gap"]
    ep = sm.build_ep(s, [str(img)] * len(s["shots"]), words, spans, t)
    assert ep["shots"][0]["t0"] == 0 and ep["shots"][-1]["t1"] == t
    assert all(a["t1"] == b["t0"] > a["t0"] for a, b in zip(ep["shots"], ep["shots"][1:]))
    assert ep["shots"][0]["lift"] > 1 and ep["hush"] and ep["fx"]
    bad = {**s, "shots": s["shots"][:4]}
    with pytest.raises(ValueError):
        sm.check(bad)


def test_story_review_only_lists_valid_pictures(monkeypatch, tmp_path):
    from PIL import Image
    from studio import openai_api, story_maker as sm
    s = sm.write({}, [])
    paths = []
    for i in range(len(s["shots"])):
        paths.append(str(tmp_path / f"{i}.png"))
        Image.new("RGB", (64, 96)).save(paths[-1])
    monkeypatch.setattr(openai_api, "chat_json", lambda *a, **k: {"bad": [{"n": 2, "prompt": "x" * 40}, {"n": 99, "prompt": "x" * 40}, {"n": "?"}, {"n": 1, "prompt": ""}]})
    assert sm.review(s, paths, tmp_path) == {2: "x" * 40}


def test_narrator_gender_follows_story():
    from studio import actor, story_maker as sm
    for e in sm.READY:
        man = any(w in e["look"] for w in ("father is a man", "narrator is a man", "narrator is a young man"))
        assert sm.narrator(sm.check(e)) == ("man" if man else "woman"), e["title"]
    assert not set(actor.VOICES["man"]) & set(actor.VOICES["woman"])
    with pytest.raises(ValueError, match="narrator"):
        sm.check({**sm.READY[0], "narrator": None})


def test_actor_retries_wrong_words(monkeypatch):
    """Ako glumac promijeni riječi, snima se ponovo; nikad ne prolazi pogrešan tekst."""
    import io
    import numpy as np
    import soundfile as sf
    from studio import actor, openai_api
    b = io.BytesIO()
    sf.write(b, np.zeros(24000, dtype="float32"), 24000, format="WAV")
    said = ["Sure! It was my husband.", "It was my husband."]
    monkeypatch.setattr(openai_api, "speech", lambda *a, **k: {"wav": b.getvalue(), "transcript": said.pop(0)})
    assert len(actor._act("It was my husband.", "", "", "story", "marin")[0]) == 24000 and not said
    monkeypatch.setattr(openai_api, "speech", lambda *a, **k: {"wav": b.getvalue(), "transcript": "Something else."})
    with pytest.raises(RuntimeError):
        actor._act("It was my husband.", "", "", "story", "marin")


def test_pauses_follow_punctuation():
    """Tačka dobije dužu tišinu od zareza, a vremena riječi prate pomjeren zvuk."""
    import numpy as np
    from studio import actor
    sr = 24000
    tone = lambda s: (.3 * np.sin(np.arange(int(s * sr)) * .05)).astype("float32")
    gap = np.zeros(int(.12 * sr), dtype="float32")
    x = np.concatenate([tone(.4), gap, tone(.4), gap, tone(.4)])
    y, ws = actor.space(x, sr, [["one,", 0, .4], ["two.", .52, .92], ["three", 1.04, 1.44]], [actor.PAUSE[","], actor.PAUSE["."], 0])
    g1, g2 = ws[1][1] - ws[0][2], ws[2][1] - ws[1][2]
    assert abs(len(y) / sr - (1.44 + .08 + .30)) < .05
    assert g2 > g1 + .15 and abs(ws[2][1] - 1.42) < .06


def test_pictures_describe_only_people_in_them():
    from studio import story_maker as sm
    s = sm.check(sm.READY[1])
    p = sm.prompts(s)
    porch = next(x for x in p if "standing barefoot" in x)
    assert "messy black hair" in porch and "red hair" not in porch
    assert "red hair" in p[1] and "messy black hair" in p[1]
    assert "red hair" not in p[0] and "blue striped pajamas" not in p[0]


def test_slow_whisper_is_accepted(monkeypatch):
    import io
    import numpy as np
    import soundfile as sf
    from studio import actor, openai_api
    b = io.BytesIO()
    sf.write(b, (.2 * np.sin(np.arange(24000 * 6) * .05)).astype("float32"), 24000, format="WAV")
    monkeypatch.setattr(openai_api, "speech", lambda *a, **k: {"wav": b.getvalue(), "transcript": "Who are you talking to?"})
    assert len(actor._act("Who are you talking to?", "", "", "story", "marin")[0]) == 24000 * 6


def test_polish(monkeypatch):
    from studio import openai_api, polish
    monkeypatch.setattr(openai_api, "chat_json", lambda s, u, model=None: {"titles": [
        "WHAT IF GRAVITY VANISHED!!", "What if gravity switched off for 5 seconds?", "x" * 120, "Why jumping is a bad idea"]})
    s = {"title_card": "Q?", "lines": [{"caption": "Let's delve into this.", "say": "Let's delve into this.", "pause": 0.3}],
         "youtube": {"title": "", "description": "A game-changer <b>story</b>."}}
    out = polish.polish(s, {"name": "Chuck", "youtube": {"description_footer": "#a #b #c #d #e #f #g"}})
    assert "delve" not in out["lines"][0]["caption"] and out["lines"][0]["caption"] == out["lines"][0]["say"]
    assert out["youtube"]["title"] == "What if gravity switched off for 5 seconds?"
    assert "x" * 120 not in out["youtube"]["title_options"]
    assert "<" not in out["youtube"]["description"] and out["youtube"]["description"].count("#") == 5


def test_import_from_computer(setup, monkeypatch):
    from studio import pipeline, runner
    admin, ana, bane, o1, o2 = setup
    meta = {"title": "Lokalni video", "topic": "lokalna tema", "planned": "2027-01-05T18:00", "tags": ["a"], "lines": ["Why?"]}
    mp4, jpg = b"\x00\x00\x00\x18ftypmp42" + b"0" * 50, b"\xff\xd8\xff" + b"0" * 20

    def send(c, office, m=meta, video=mp4):
        return c.post(f"/api/office/{office}/import", data={"meta": json.dumps(m)},
                      files={"video": ("a.mp4", video, "video/mp4"), "thumb": ("a.jpg", jpg, "image/jpeg")})
    assert send(TestClient(app), o1).status_code == 401
    assert send(bane, o1).status_code == 403
    assert send(ana, o1, {"title": "x"}).status_code == 400
    assert send(ana, o1, video=b"nije video nego nesto drugo").status_code == 400
    before = len(ana.get(f"/api/office/{o1}").json()["jobs"])
    jid = send(ana, o1).json()["id"]
    assert send(ana, o1).status_code == 409                       # isti video ne može dvaput
    j = next(x for x in ana.get(f"/api/office/{o1}").json()["jobs"] if x["id"] == jid)
    assert len(ana.get(f"/api/office/{o1}").json()["jobs"]) == before + 1
    assert (j["status"], j["origin"], j["planned"]) == ("review", "racunar", "2027-01-05 18:00")
    assert ana.get(f"/media/{jid}/video").content == mp4 and bane.get(f"/media/{jid}/video").status_code == 403
    assert "lokalna tema" in pipeline.recent_topics(o1)
    # uvezeni video ne oduzima studiju njegove dnevne videe
    db.ex("UPDATE jobs SET created_at = datetime('now', '-3 days') WHERE office_id = ? AND origin IS NULL", (o1,))
    db.ex("UPDATE offices SET videos_per_day = 2 WHERE id = ?", (o1,))
    db.kv_set("scheduled_day", None)
    monkeypatch.setattr(runner, "START_HOUR", 0)
    n = db.one("SELECT count(*) AS n FROM jobs WHERE office_id = ? AND origin IS NULL", (o1,))["n"]
    runner.schedule_daily()
    assert db.one("SELECT count(*) AS n FROM jobs WHERE office_id = ? AND origin IS NULL", (o1,))["n"] == n + 2


def test_old_database_gets_new_columns(tmp_path, monkeypatch):
    import sqlite3
    from studio import config
    p = tmp_path / "stara.db"
    c = sqlite3.connect(p)
    c.executescript("CREATE TABLE offices(id INTEGER PRIMARY KEY); CREATE TABLE jobs(id INTEGER PRIMARY KEY, office_id INTEGER, status TEXT, topic TEXT); INSERT INTO jobs VALUES (7, 1, 'review', 't');")
    c.commit(); c.close()
    monkeypatch.setattr(config, "DB_PATH", p)
    monkeypatch.setattr(db, "_con", None)
    assert db.one("SELECT id, origin, planned FROM jobs") == {"id": 7, "origin": None, "planned": None}
    db._con.close()


def test_pause_is_never_cut_into_a_word():
    """Whisper kaže da riječ prestaje na 1.0, a glas stvarno ćuti tek od 1.3: pauza ide u tišinu, ne u riječ."""
    import numpy as np
    from studio import actor
    sr = 24000
    tone = lambda s: (.3 * np.sin(np.arange(int(s * sr)) * .05)).astype("float32")
    gap = lambda s: np.zeros(int(s * sr), dtype="float32")
    x = np.concatenate([tone(1.3), gap(.2), tone(.8)])
    y, ws = actor.space(x.copy(), sr, [["night.", .5, 1.], ["From", 1., 2.3]], [.42, 0])
    assert abs(len(y) - len(x) - .22 * sr) < 600
    assert np.abs(y[:int(1.29 * sr)] - x[:int(1.29 * sr)]).max() < 1e-6      # riječ je netaknuta
    assert ws[1][1] > 1.6
    # bez prave tišine (samo kratko zatvoreno "t") ne ubacuje se ništa
    x = np.concatenate([tone(1.), gap(.06), tone(1.)])
    y, _ = actor.space(x.copy(), sr, [["night,", .5, 1.], ["it", 1.05, 2.]], [.2, 0])
    assert len(y) == len(x)


def test_stall_inside_a_sentence_is_shortened():
    import numpy as np
    from studio import actor
    sr = 24000
    tone = lambda s: (.3 * np.sin(np.arange(int(s * sr)) * .05)).astype("float32")
    x = np.concatenate([tone(.5), np.zeros(int(.5 * sr), dtype="float32"), tone(.5)])
    y, ws = actor.space(x, sr, [["the", .1, .5], ["door", 1., 1.5]], [0, 0])
    assert abs(len(y) / sr - 1.14) < .03 and abs(ws[1][1] - .61) < .05


def test_rename_office(setup):
    _, ana, bane, o1, _ = setup
    o = ana.get(f"/api/office/{o1}").json()["office"]
    body = {"videos_per_day": o["videos_per_day"], "profile_yaml": o["profile_yaml"]}
    assert bane.post(f"/api/office/{o1}/settings", json={**body, "name": "Tudje"}).status_code == 403
    assert ana.post(f"/api/office/{o1}/settings", json={**body, "name": " Novo ime "}).status_code == 200
    assert ana.post(f"/api/office/{o1}/settings", json=body).status_code == 200      # bez imena se ne mijenja
    n = ana.get(f"/api/office/{o1}").json()["office"]
    assert (n["name"], n["slug"]) == ("Novo ime", o["slug"])
