"""Kancelarije studija (web). Svaki korisnik vidi samo svoju kancelariju; admin vidi sve."""
from __future__ import annotations

import datetime as dt
import json
import re
import secrets
import shutil
import time
from contextlib import asynccontextmanager

import yaml
from fastapi import Cookie, FastAPI, File, Form, Header, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from . import auth, config, db, images, runner, store, tg

_stop = None


@asynccontextmanager
async def lifespan(app):
    global _stop
    db.con()
    if config.env("STUDIO_RUNNER", "1") == "1":
        _stop = runner.start()
    yield
    if _stop:
        _stop.set()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
PAGE = (config.ROOT / "web.html").read_text(encoding="utf-8")


@app.middleware("http")
async def _headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "same-origin"
    return resp


def _user(token: str | None) -> dict:
    u = auth.user_from_session(token)
    if not u:
        raise HTTPException(401, "Prijavi se")
    return u


def _office_for(u: dict, office_id: int) -> dict:
    if not u["is_admin"] and u["office_id"] != office_id:
        raise HTTPException(403, "Nije tvoja kancelarija")
    o = db.office(office_id)
    if not o:
        raise HTTPException(404, "Nema kancelarije")
    return o


def _job_for(u: dict, job_id: int) -> dict:
    j = db.one("SELECT * FROM jobs WHERE id = ?", (job_id,))
    if not j:
        raise HTTPException(404, "Nema videa")
    _office_for(u, j["office_id"])
    return j


@app.get("/", response_class=HTMLResponse)
@app.get("/setup", response_class=HTMLResponse)
@app.get("/pozivnica/{tok}", response_class=HTMLResponse)
def page(tok: str | None = None) -> str:
    return PAGE


@app.get("/health")
def health() -> dict:
    return {"ok": True, "worker_online": images.worker_online()}


# --- prvo pokretanje: admin nalog uz kod na vlasnikov (Vetrinio) Telegram -------------

def _needs_setup() -> bool:
    return not db.one("SELECT 1 FROM users WHERE is_admin = 1 AND pass_hash IS NOT NULL")


@app.get("/api/setup")
def setup_state() -> dict:
    return {"needed": _needs_setup()}


@app.post("/api/setup/code")
def setup_code() -> dict:
    if not _needs_setup():
        raise HTTPException(400, "Admin već postoji")
    tok, chat = config.env("STUDIO_SETUP_TG_TOKEN"), config.env("STUDIO_SETUP_CHAT_ID")
    if not (tok and chat):
        raise HTTPException(503, "Telegram vlasnika nije dostupan serveru")
    last = db.kv_get("setup_code_sent", 0)
    if time.time() - last < 60:
        raise HTTPException(429, "Kod je upravo poslan. Sačekaj minutu.")
    code = f"{secrets.randbelow(10**6):06d}"
    db.kv_set("setup_code", {"code": code, "exp": time.time() + 900, "tries": 0})
    db.kv_set("setup_code_sent", time.time())
    import httpx
    httpx.post(f"https://api.telegram.org/bot{tok}/sendMessage", timeout=20,
               json={"chat_id": chat, "text": f"🎬 Kod za otvaranje admin naloga u Studiju: {code}\n(vrijedi 15 min)"})
    return {"ok": True}


class Setup(BaseModel):
    code: str
    username: str
    password: str


@app.post("/api/setup")
def setup_admin(body: Setup, response: Response) -> dict:
    if not _needs_setup():
        raise HTTPException(400, "Admin već postoji")
    c = db.kv_get("setup_code") or {}
    if not c or time.time() > c["exp"] or c["tries"] >= 5:
        raise HTTPException(400, "Kod je istekao. Zatraži novi.")
    if not secrets.compare_digest(body.code.strip(), c["code"]):
        c["tries"] += 1
        db.kv_set("setup_code", c)
        raise HTTPException(400, "Pogrešan kod")
    uname = re.sub(r"[^a-z0-9_.-]", "", body.username.strip().lower())
    if not uname or len(body.password) < 10:
        raise HTTPException(400, "Korisničko ime je obavezno, a lozinka mora imati bar 10 znakova")
    u = db.one("SELECT id FROM users WHERE username = ?", (uname,))
    uid = u["id"] if u else db.ex("INSERT INTO users(username) VALUES (?)", (uname,))
    db.ex("UPDATE users SET is_admin = 1, pass_hash = ? WHERE id = ?", (auth.hash_pw(body.password), uid))
    db.kv_set("setup_code", None)
    response.set_cookie(auth.COOKIE, auth.make_session(uid), max_age=auth.SESSION_DAYS * 86400,
                        httponly=True, secure=config.settings()["public_url"].startswith("https"), samesite="strict")
    return {"ok": True}


class Login(BaseModel):
    username: str
    password: str


@app.post("/api/login")
def login(body: Login, request: Request, response: Response) -> dict:
    ip = request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "?")
    if auth.too_many(ip):
        raise HTTPException(429, "Previše pokušaja. Probaj za 15 minuta.")
    u = db.one("SELECT * FROM users WHERE username = ?", (body.username.strip().lower(),))
    if not u or not auth.check_pw(body.password, u["pass_hash"]):
        auth.failed(ip)
        time.sleep(0.8)
        raise HTTPException(401, "Pogrešno korisničko ime ili lozinka")
    secure = config.settings()["public_url"].startswith("https")
    response.set_cookie(auth.COOKIE, auth.make_session(u["id"]), max_age=auth.SESSION_DAYS * 86400,
                        httponly=True, secure=secure, samesite="strict")
    return {"ok": True}


@app.post("/api/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(auth.COOKIE)
    return {"ok": True}


class Invite(BaseModel):
    token: str
    password: str


@app.post("/api/invite")
def accept_invite(body: Invite, response: Response) -> dict:
    u = db.one("SELECT * FROM users WHERE invite_token = ? AND invite_expires > datetime('now')", (body.token,))
    if not u:
        raise HTTPException(400, "Pozivnica nije važeća ili je istekla")
    if len(body.password) < 10:
        raise HTTPException(400, "Lozinka mora imati bar 10 znakova")
    db.ex("UPDATE users SET pass_hash = ?, invite_token = NULL, invite_expires = NULL WHERE id = ?",
          (auth.hash_pw(body.password), u["id"]))
    secure = config.settings()["public_url"].startswith("https")
    response.set_cookie(auth.COOKIE, auth.make_session(u["id"]), max_age=auth.SESSION_DAYS * 86400,
                        httponly=True, secure=secure, samesite="strict")
    return {"ok": True, "username": u["username"]}


@app.get("/api/me")
def me(studio: str | None = Cookie(default=None)) -> dict:
    u = _user(studio)
    if u["is_admin"]:
        offices = db.q("SELECT id, name, slug FROM offices ORDER BY id")
    else:
        offices = db.q("SELECT id, name, slug FROM offices WHERE id = ?", (u["office_id"],))
    return {"user": u, "offices": offices, "templates": config.profile_templates()}


def _job_out(j: dict) -> dict:
    s = json.loads(j["script"]) if j["script"] else {}
    return {"id": j["id"], "status": j["status"], "step": j["step"], "topic": j["topic"], "title": j["title"],
            "error": j["error"], "created_at": j["created_at"], "updated_at": j["updated_at"],
            "has_video": bool(j["video"]), "origin": j["origin"], "planned": j["planned"], "image_source": j["image_source"],
            "voice": s.get("voice") if isinstance(s.get("voice"), str) else None, "youtube": s.get("youtube"), "title_card": s.get("title_card"), "sources": s.get("sources", []),
            "lines": [l.get("say", "") for l in s.get("lines", [])]}


@app.get("/api/office/{office_id}")
def office_state(office_id: int, studio: str | None = Cookie(default=None)) -> dict:
    u = _user(studio)
    o = _office_for(u, office_id)
    jobs = db.q("SELECT * FROM jobs WHERE office_id = ? ORDER BY id DESC LIMIT 250", (office_id,))
    return {
        "office": {"id": o["id"], "name": o["name"], "slug": o["slug"], "videos_per_day": o["videos_per_day"],
                   "telegram": bool(o["telegram_chat_id"]), "active": bool(o["active"]),
                   "profile_yaml": yaml.safe_dump(o["profile"], allow_unicode=True, sort_keys=False, width=110)},
        "jobs": [_job_out(j) for j in jobs],
        "queue": db.one("SELECT count(*) AS n FROM jobs WHERE status IN ('queued','working')")["n"],
        "worker_online": images.worker_online(),
        "openai_images_today": db.kv_get(f"openai_images:{dt.date.today().isoformat()}", 0),
        "openai_images_limit": config.settings()["max_openai_images_per_day"],
    }


class NewJob(BaseModel):
    topic: str | None = None


@app.post("/api/office/{office_id}/job")
def new_job(office_id: int, body: NewJob, studio: str | None = Cookie(default=None)) -> dict:
    u = _user(studio)
    _office_for(u, office_id)
    waiting = db.one("SELECT count(*) AS n FROM jobs WHERE office_id = ? AND status = 'queued'", (office_id,))["n"]
    if waiting >= 5:
        raise HTTPException(429, "Već imaš 5 videa u redu. Sačekaj da se naprave.")
    topic = (body.topic or "").strip()[:300] or None
    jid = db.ex("INSERT INTO jobs(office_id, topic) VALUES (?, ?)", (office_id, topic))
    return {"id": jid}


@app.post("/api/office/{office_id}/import")
def import_video(office_id: int, video: UploadFile = File(...), thumb: UploadFile = File(...), meta: str = Form(...),
                 studio: str | None = Cookie(default=None)) -> dict:
    """Gotov video napravljen na računaru: ide na odobrenje kao i svaki drugi, s oznakom i planiranim datumom."""
    o = _office_for(_user(studio), office_id)
    try:
        m = json.loads(meta)
        title, topic = str(m["title"]).strip()[:100], str(m["topic"]).strip()[:300]
        planned = dt.datetime.fromisoformat(str(m["planned"])).strftime("%Y-%m-%d %H:%M")
        script = {"topic": topic, "title_card": str(m.get("title_card") or ""), "voice": str(m.get("voice") or ""),
                  "lines": [{"say": str(x)[:400]} for x in m.get("lines") or []][:60],
                  "youtube": {"title": title, "description": str(m.get("description") or "")[:3000],
                              "tags": [str(t)[:60] for t in m.get("tags") or []][:30]}}
        assert title and topic
    except (ValueError, KeyError, TypeError, AssertionError):
        raise HTTPException(400, "Podaci o videu nisu ispravni")
    old = db.one("SELECT id FROM jobs WHERE office_id = ? AND origin = 'racunar' AND status NOT IN ('failed', 'rejected') AND topic = ?", (office_id, topic))
    if old:
        raise HTTPException(409, f"Ovaj video je već u studiju (#{old['id']})")
    pic = thumb.file.read(5_000_001)
    if len(pic) > 5_000_000 or not pic.startswith(b"\xff\xd8"):
        raise HTTPException(400, "Sličica mora biti JPG do 5 MB")
    if b"ftyp" not in video.file.read(12) or (video.size or 0) > 95_000_000:
        raise HTTPException(400, "Video mora biti MP4 do 95 MB")
    video.file.seek(0)
    if shutil.disk_usage(config.MEDIA).free < 3_000_000_000:
        raise HTTPException(507, "Na serveru nema dovoljno mjesta")
    jid = db.ex("INSERT INTO jobs(office_id, status, topic, title, script, origin, planned, image_source) VALUES (?, 'working', ?, ?, ?, 'racunar', ?, 'racunar')",
                (office_id, topic, title, json.dumps(script, ensure_ascii=False), planned))
    folder = config.MEDIA / o["slug"] / f"{jid:05d}"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with open(folder / "short.mp4", "wb") as f:
            shutil.copyfileobj(video.file, f, 1 << 20)
        (folder / "thumb.jpg").write_bytes(pic)
    except OSError:
        db.ex("DELETE FROM jobs WHERE id = ?", (jid,))
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(500, "Video nije sačuvan")
    db.set_job(jid, status="review", video=str(folder / "short.mp4"), thumb=str(folder / "thumb.jpg"))
    return {"id": jid}


class Decision(BaseModel):
    ok: bool


@app.post("/api/job/{job_id}/decision")
def decide(job_id: int, body: Decision, studio: str | None = Cookie(default=None)) -> dict:
    u = _user(studio)
    j = _job_for(u, job_id)
    if j["status"] not in ("review", "approved", "rejected"):
        raise HTTPException(400, "Video još nije gotov")
    db.set_job(job_id, status="approved" if body.ok else "rejected")
    return {"ok": True}


@app.post("/api/job/{job_id}/retry")
def retry(job_id: int, studio: str | None = Cookie(default=None)) -> dict:
    u = _user(studio)
    j = _job_for(u, job_id)
    if j["status"] != "failed" or j["origin"]:
        raise HTTPException(400, "Samo neuspjeli video se može ponoviti")
    db.set_job(job_id, status="queued", error=None, step=None)
    return {"ok": True}


@app.get("/media/{job_id}/{kind}")
def media(job_id: int, kind: str, studio: str | None = Cookie(default=None)):
    u = _user(studio)
    j = _job_for(u, job_id)
    path = {"video": j["video"], "thumb": j["thumb"]}.get(kind)
    if not path:
        raise HTTPException(404, "Nema fajla")
    name = re.sub(r"[^A-Za-z0-9 _-]", "", (j["title"] or f"short {job_id}"))[:60].strip() or f"short {job_id}"
    if kind == "video":
        return FileResponse(path, media_type="video/mp4", filename=f"{name}.mp4")
    return FileResponse(path, media_type="image/jpeg")


class Settings(BaseModel):
    videos_per_day: int
    profile_yaml: str
    active: bool = True
    name: str | None = None


@app.post("/api/office/{office_id}/settings")
def save_settings(office_id: int, body: Settings, studio: str | None = Cookie(default=None)) -> dict:
    u = _user(studio)
    _office_for(u, office_id)
    try:
        prof = yaml.safe_load(body.profile_yaml)
        assert isinstance(prof, dict) and prof.get("format") and prof.get("image_style")
    except Exception:  # noqa: BLE001
        raise HTTPException(400, "Profil nije ispravan YAML (mora imati bar 'format' i 'image_style')")
    vpd = min(max(int(body.videos_per_day), 0), 4)
    db.ex("UPDATE offices SET profile = ?, videos_per_day = ?, active = ? WHERE id = ?",
          (json.dumps(prof, ensure_ascii=False), vpd, int(body.active), office_id))
    name = (body.name or "").strip()[:60]
    if name:      # slug (folder na disku) ostaje isti
        db.ex("UPDATE offices SET name = ? WHERE id = ?", (name, office_id))
    return {"ok": True}


@app.get("/api/office/{office_id}/music")
def music_list(office_id: int, studio: str | None = Cookie(default=None)) -> list[str]:
    u = _user(studio)
    o = _office_for(u, office_id)
    from . import pipeline
    return sorted(p.name for p in pipeline.music_dir(o["slug"]).iterdir() if p.is_file())


@app.post("/api/office/{office_id}/music")
async def music_upload(office_id: int, file: UploadFile = File(...), studio: str | None = Cookie(default=None)) -> dict:
    u = _user(studio)
    o = _office_for(u, office_id)
    from . import pipeline
    name = re.sub(r"[^A-Za-z0-9 ._-]", "", file.filename or "track.mp3")[:80] or "track.mp3"
    if not name.lower().endswith((".mp3", ".wav", ".m4a", ".ogg")):
        raise HTTPException(400, "Samo mp3, wav, m4a ili ogg")
    raw = await file.read()
    if len(raw) > 20_000_000:
        raise HTTPException(400, "Fajl je veći od 20 MB")
    d = pipeline.music_dir(o["slug"])
    if len(list(d.iterdir())) >= 20:
        raise HTTPException(400, "Najviše 20 pjesama po kanalu")
    (d / name).write_bytes(raw)
    return {"ok": True}


@app.delete("/api/office/{office_id}/music/{name}")
def music_delete(office_id: int, name: str, studio: str | None = Cookie(default=None)) -> dict:
    u = _user(studio)
    o = _office_for(u, office_id)
    from . import pipeline
    p = pipeline.music_dir(o["slug"]) / re.sub(r"[/\\]", "", name)
    if p.exists():
        p.unlink()
    return {"ok": True}


@app.get("/api/office/{office_id}/profile/template/{name}")
def profile_from_template(office_id: int, name: str, studio: str | None = Cookie(default=None)) -> dict:
    """Šablon kao prijedlog profila (ne sprema se dok korisnik ne klikne Sačuvaj)."""
    u = _user(studio)
    _office_for(u, office_id)
    if name not in config.profile_templates():
        raise HTTPException(404, "Nema šablona")
    return {"profile_yaml": yaml.safe_dump(config.profile_template(name), allow_unicode=True, sort_keys=False, width=110)}


class Idea(BaseModel):
    idea: str


@app.post("/api/office/{office_id}/profile/generate")
def generate_profile(office_id: int, body: Idea, studio: str | None = Cookie(default=None)) -> dict:
    """Napravi prijedlog profila iz opisa. Ne sprema se dok korisnik ne klikne Sačuvaj."""
    u = _user(studio)
    _office_for(u, office_id)
    if len(body.idea.strip()) < 15:
        raise HTTPException(400, "Opiši ideju kanala u bar jednoj rečenici")
    from . import writer
    try:
        prof = writer.generate_profile(body.idea)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Profil nije napravljen: {e}")
    return {"profile_yaml": yaml.safe_dump(prof, allow_unicode=True, sort_keys=False, width=110)}


@app.post("/api/office/{office_id}/telegram")
def telegram_link(office_id: int, studio: str | None = Cookie(default=None)) -> dict:
    u = _user(studio)
    _office_for(u, office_id)
    code = secrets.token_urlsafe(9)
    db.ex("UPDATE offices SET telegram_code = ? WHERE id = ?", (code, office_id))
    bot = tg.api("getMe").get("username")
    if not bot:
        raise HTTPException(503, "Telegram bot studija nije podešen")
    return {"url": f"https://t.me/{bot}?start={code}"}


# --- admin ---------------------------------------------------------------------------

def _admin(token: str | None) -> dict:
    u = _user(token)
    if not u["is_admin"]:
        raise HTTPException(403, "Samo admin")
    return u


class NewOffice(BaseModel):
    name: str
    template: str
    username: str
    idea: str | None = None


@app.post("/api/admin/office")
def admin_new_office(body: NewOffice, studio: str | None = Cookie(default=None)) -> dict:
    _admin(studio)
    if body.template != "custom" and body.template not in config.profile_templates():
        raise HTTPException(400, "Nepoznat šablon")
    if body.template == "custom" and len((body.idea or "").strip()) < 15:
        raise HTTPException(400, "Opiši ideju kanala u bar jednoj rečenici")
    uname = re.sub(r"[^a-z0-9_.-]", "", body.username.strip().lower())
    if not uname or db.one("SELECT 1 FROM users WHERE username = ?", (uname,)):
        raise HTTPException(400, "Korisničko ime je prazno ili zauzeto")
    slug = re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-") or f"k{secrets.token_hex(3)}"
    if db.one("SELECT 1 FROM offices WHERE slug = ?", (slug,)):
        slug += "-" + secrets.token_hex(2)
    if body.template == "custom":
        from . import writer
        try:
            prof = writer.generate_profile(body.idea)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, f"Profil nije napravljen: {e}")
    else:
        prof = config.profile_template(body.template)
    oid = db.ex("INSERT INTO offices(slug, name, profile) VALUES (?, ?, ?)",
                (slug, body.name.strip()[:60], json.dumps(prof, ensure_ascii=False)))
    uid = db.ex("INSERT INTO users(username, office_id) VALUES (?, ?)", (uname, oid))
    return {"office_id": oid, "invite": auth.new_invite(uid)}


@app.post("/api/admin/invite/{username}")
def admin_reinvite(username: str, studio: str | None = Cookie(default=None)) -> dict:
    _admin(studio)
    u = db.one("SELECT id FROM users WHERE username = ?", (username,))
    if not u:
        raise HTTPException(404, "Nema korisnika")
    return {"invite": auth.new_invite(u["id"])}


@app.get("/api/admin/settings")
def admin_settings(studio: str | None = Cookie(default=None)) -> dict:
    _admin(studio)
    return store.public_view()


@app.post("/api/admin/settings")
def admin_save_settings(body: dict, studio: str | None = Cookie(default=None)) -> dict:
    _admin(studio)
    if body.pop("regenerate_worker_token", False):
        store.worker_token(regenerate=True)
    store.update(body)
    return store.public_view()


@app.get("/api/admin/models")
def admin_models(studio: str | None = Cookie(default=None)) -> dict:
    _admin(studio)
    from . import openai_api
    try:
        ids = openai_api.list_models()
        return {"text": openai_api.best_model("text"), "image": openai_api.best_model("image"),
                "all": sorted(i for i in ids if i.startswith("gpt-"))}
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, str(e))


@app.get("/api/admin/users")
def admin_users(studio: str | None = Cookie(default=None)) -> list[dict]:
    _admin(studio)
    return db.q("SELECT u.username, u.is_admin, u.pass_hash IS NOT NULL AS active, o.name AS office "
                "FROM users u LEFT JOIN offices o ON o.id = u.office_id ORDER BY u.id")


# --- radnik na tvom računaru (slike) -------------------------------------------------

def _worker(token: str | None) -> None:
    good = store.worker_token()
    if not good or not token or not secrets.compare_digest(token, good):
        raise HTTPException(401, "Neovlašteno")
    db.kv_set("worker_seen", time.time())


@app.get("/api/worker/task")
def worker_task(x_worker_token: str | None = Header(default=None)) -> dict:
    _worker(x_worker_token)
    # zadatak koji je radnik uzeo a nije vratio 5 min vraćamo u red
    db.ex("UPDATE image_tasks SET status = 'pending' WHERE status = 'taken' AND taken_at < datetime('now', '-5 minutes')")
    t = db.one("SELECT id, prompt FROM image_tasks WHERE status = 'pending' ORDER BY id LIMIT 1")
    if not t:
        return {}
    db.ex("UPDATE image_tasks SET status = 'taken', taken_at = datetime('now') WHERE id = ?", (t["id"],))
    return {"id": t["id"], "prompt": t["prompt"], "width": 832, "height": 1472}


@app.post("/api/worker/task/{task_id}")
async def worker_done(task_id: int, image: UploadFile = File(...), x_worker_token: str | None = Header(default=None)) -> dict:
    _worker(x_worker_token)
    t = db.one("SELECT t.*, o.slug FROM image_tasks t JOIN jobs j ON j.id = t.job_id JOIN offices o ON o.id = j.office_id "
               "WHERE t.id = ?", (task_id,))
    if not t or t["status"] not in ("taken", "pending"):
        raise HTTPException(404, "Nema zadatka")
    raw = await image.read()
    if len(raw) > 25_000_000 or not raw[:8].startswith((b"\x89PNG", b"\xff\xd8")):
        raise HTTPException(400, "Nije slika")
    folder = config.MEDIA / t["slug"] / f"{t['job_id']:05d}"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"scene_{t['idx']:02d}.png"
    path.write_bytes(raw)
    db.ex("UPDATE image_tasks SET status = 'done', path = ? WHERE id = ?", (str(path), task_id))
    return {"ok": True}
