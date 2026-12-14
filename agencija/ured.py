"""Kancelarija: animirani prikaz agencije uživo (agencija.vetrinio.com).

Zasebna mala aplikacija (servis `ured`), jedina koja je preko Cloudflare tunela dostupna s interneta.
Interni API s poslovima (/jobs) ostaje samo u Docker mreži.

Prijava: stranica traži kod, bot ga šalje vlasniku na Telegram, vlasnik ga upiše i dobije
potpisani kolačić (30 dana). Bez Telegrama nema ulaska.

Kancelarija podatke samo čita, osim Odobri/Odbij, koje ide istim putem kao dugmad na Telegramu.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
import time
from pathlib import Path

from fastapi import Cookie, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response as RawResponse
from pydantic import BaseModel

from . import actions, config, db, telegram

app = FastAPI(title="Vetrinio kancelarija", docs_url=None, redoc_url=None, openapi_url=None)
PAGE = Path(__file__).with_name("ured.html")
COOKIE = "ured"
SESSION_DAYS = 30
CODE_TTL = 300
CODE_COOLDOWN = 60
MAX_TRIES = 5
_lock = threading.Lock()
_code: dict = {}          # {"hash": ..., "exp": ..., "tries": ..., "sent": ...}


def _secret() -> bytes:
    base = config.env("URED_SECRET") or config.env("AGENCIJA_API_TOKEN") or ""
    if not base:
        raise HTTPException(503, "Kancelarija nije podešena (nema tajnog ključa).")
    return hashlib.sha256(("ured:" + base).encode()).digest()


def _sign(exp: int) -> str:
    raw = str(exp).encode()
    mac = hmac.new(_secret(), raw, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(raw + b"." + mac).decode()


def _valid(token: str | None) -> bool:
    if not token:
        return False
    try:
        raw = base64.urlsafe_b64decode(token.encode())
        exp_s, mac = raw.split(b".", 1)
        ok = hmac.compare_digest(mac, hmac.new(_secret(), exp_s, hashlib.sha256).digest())
        return ok and int(exp_s) > time.time()
    except Exception:  # noqa: BLE001
        return False


def _need(token: str | None) -> None:
    if not _valid(token):
        raise HTTPException(401, "Prijavi se kodom s Telegrama.")


@app.middleware("http")
async def _headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.get("/", response_class=HTMLResponse)
def page() -> str:
    return PAGE.read_text(encoding="utf-8")


BRAND = Path(__file__).resolve().parent.parent / "assets" / "brand"
ICONS = {"icon-192.png": "vetrinio-icon-192.png", "icon-512.png": "vetrinio-icon-512.png",
         "icon-maskable.png": "vetrinio-icon-maskable-512.png", "apple-touch-icon.png": "vetrinio-icon-180.png",
         "favicon.png": "vetrinio-icon-32.png"}

MANIFEST = {
    "name": "Vetrinio agencija", "short_name": "Agencija", "id": "/", "start_url": "/", "scope": "/",
    "display": "standalone", "background_color": "#1B2A41", "theme_color": "#1B2A41", "lang": "bs",
    "description": "Kancelarija Vetrinio AI agencije: agenti, odobrenja, potrošnja i raspored objava.",
    "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
              {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png"},
              {"src": "/icon-maskable.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
}

# Minimalni service worker: potreban da se stranica može instalirati kao aplikacija.
# Ništa ne kešira (podaci su uvijek svježi sa servera).
SW = "self.addEventListener('install',e=>self.skipWaiting());" \
     "self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));" \
     "self.addEventListener('fetch',()=>{});"


@app.get("/manifest.webmanifest")
def manifest() -> JSONResponse:
    return JSONResponse(MANIFEST, media_type="application/manifest+json")


@app.get("/sw.js")
def service_worker() -> RawResponse:
    return RawResponse(SW, media_type="application/javascript")


@app.get("/health")
def health() -> dict:
    return {"ok": True}


# --- Prijava kodom s Telegrama ------------------------------------------------------

@app.post("/api/kod")
def send_code() -> dict:
    with _lock:
        if _code and time.time() - _code.get("sent", 0) < CODE_COOLDOWN:
            return {"ok": True, "note": "Kod je već poslan; pričekaj minutu za novi."}
        code = f"{secrets.randbelow(1_000_000):06d}"
        _code.clear()
        _code.update({"hash": hashlib.sha256(code.encode()).hexdigest(), "exp": time.time() + CODE_TTL,
                      "tries": 0, "sent": time.time()})
    telegram.send(f"🔑 Kod za Kancelariju: <b>{code}</b>\nVaži 5 minuta. Ako ga nisi tražio ti, ignoriši ovu poruku.")
    return {"ok": True}


class Login(BaseModel):
    code: str


@app.post("/api/prijava")
def login(body: Login, response: Response) -> dict:
    with _lock:
        if not _code or time.time() > _code["exp"] or _code["tries"] >= MAX_TRIES:
            _code.clear()
            raise HTTPException(401, "Kod je istekao. Zatraži novi.")
        _code["tries"] += 1
        ok = hmac.compare_digest(_code["hash"], hashlib.sha256(body.code.strip().encode()).hexdigest())
        if ok:
            _code.clear()
    if not ok:
        raise HTTPException(401, "Pogrešan kod.")
    exp = int(time.time()) + SESSION_DAYS * 86400
    response.set_cookie(COOKIE, _sign(exp), max_age=SESSION_DAYS * 86400, httponly=True, secure=True, samesite="strict")
    try:
        telegram.send("🔓 Neko se upravo prijavio u Kancelariju (agencija.vetrinio.com).")
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True}


@app.post("/api/odjava")
def logout(response: Response) -> dict:
    response.delete_cookie(COOKIE)
    return {"ok": True}


# --- Stanje agencije ----------------------------------------------------------------

AGENT_IDS = ["director", "researcher", "analyst", "copywriter", "visual", "social", "seo",
             "media_buyer", "email", "shop_support", "kontrolor"]


def _short(text: str | None, n: int = 90) -> str:
    t = " ".join((text or "").split())
    return t if len(t) <= n else t[: n - 1] + "…"


def _pl(a: dict) -> dict:
    p = a.get("payload")
    return p if isinstance(p, dict) else {}


def _action_title(a: dict) -> str:
    p = _pl(a)
    for k in ("title", "text", "subject", "name"):
        if p.get(k):
            return _short(str(p[k]), 70)
    return a["action_type"]


def _action_image(a: dict) -> str | None:
    p = _pl(a)
    for ref in p.get("images") or []:
        if isinstance(ref, str) and ref.startswith("https://"):
            return ref
    return None


def _run_label(r: dict) -> str:
    job = r.get("job") or ""
    if job.startswith("task:"):
        t = db.one("SELECT title FROM tasks WHERE id = %s", (int(job.split(":", 1)[1]),)) if job[5:].isdigit() else None
        return "je završio zadatak: " + _short(t["title"] if t else job, 80)
    names = {"daily_report": "je poslao jutarnji izvještaj", "weekly_plan": "je napravio plan sedmice",
             "weekly_research": "je završio sedmično istraživanje", "ads_optimize": "je pregledao oglase",
             "monthly_report": "je napravio mjesečni izvještaj", "seo_audit": "je završio SEO audit"}
    base = names.get(job, "je završio posao" + (f" ({job})" if job else ""))
    return base if r["status"] == "ok" else base.replace("je ", "nije uspio: ", 1)


def state() -> dict:
    db.execute("CREATE TABLE IF NOT EXISTS agent_live (agent TEXT PRIMARY KEY, job TEXT, task TEXT, "
               "started_at TIMESTAMPTZ NOT NULL DEFAULT now())")
    live = {r["agent"]: r for r in db.query(
        "SELECT agent, job, task, started_at FROM agent_live WHERE started_at > now() - interval '3 hours'")}
    pending = db.query("SELECT id, agent, action_type, payload, reason, created_at FROM actions "
                       "WHERE status = 'awaiting_approval' ORDER BY id LIMIT 30")
    runs_today = {r["agent"]: r for r in db.query(
        "SELECT agent, count(*) AS n, count(*) FILTER (WHERE status='ok') AS ok, coalesce(sum(input_tokens),0) AS i, "
        "coalesce(sum(output_tokens),0) AS o FROM agent_runs WHERE started_at >= current_date GROUP BY agent")}
    tasks_done = {r["agent"]: r["n"] for r in db.query(
        "SELECT agent, count(*) AS n FROM tasks WHERE status='done' AND updated_at >= current_date GROUP BY agent")}
    reviewed = db.one("SELECT count(*) AS n FROM actions WHERE created_at >= current_date AND kontrolor IS NOT NULL")["n"]
    open_tasks = {r["agent"]: r["n"] for r in db.query(
        "SELECT agent, count(*) AS n FROM tasks WHERE status='open' GROUP BY agent")}

    events = []
    for r in db.query("SELECT agent, job, status, summary, finished_at AS t FROM agent_runs "
                      "WHERE finished_at IS NOT NULL ORDER BY finished_at DESC LIMIT 40"):
        events.append({"agent": r["agent"], "text": _run_label(r), "t": r["t"], "kind": "run"})
    for r in db.query("SELECT id, agent, action_type, payload, status, created_at, decided_at, decided_by FROM actions "
                      "ORDER BY id DESC LIMIT 40"):
        events.append({"agent": r["agent"], "text": f"je predložio #{r['id']}: {_action_title(r)}", "t": r["created_at"],
                       "kind": "proposed", "id": r["id"]})
        if r["decided_by"] == "owner" and r["decided_at"]:
            word = "odobrio" if r["status"] not in ("rejected",) else "odbio"
            events.append({"agent": r["agent"], "text": f"Ti si {word} #{r['id']}: {_action_title(r)}",
                           "t": r["decided_at"], "kind": "decided", "id": r["id"], "ok": word == "odobrio"})
    for r in db.query("SELECT id, agent, title, created_by, created_at FROM tasks ORDER BY id DESC LIMIT 30"):
        events.append({"agent": r["agent"], "from": r["created_by"], "text": f"je dobio zadatak: {_short(r['title'], 80)}",
                       "t": r["created_at"], "kind": "task", "id": r["id"]})
    events = [e for e in events if e["t"]]
    events.sort(key=lambda e: e["t"], reverse=True)
    events = events[:40]

    agents = {}
    for a in AGENT_IDS:
        my_pending = [p for p in pending if p["agent"] == a]
        lv = live.get(a)
        status = "working" if lv else ("waiting" if my_pending else "idle")
        rt = runs_today.get(a, {})
        agents[a] = {
            "status": status,
            "now": _short(lv["task"], 120) if lv else None,
            "since": lv["started_at"].isoformat() if lv else None,
            "done_today": (tasks_done.get(a, 0) + int(rt.get("ok", 0) or 0)) if a != "kontrolor" else reviewed,
            "tokens_today": int(rt.get("i", 0) or 0) + int(rt.get("o", 0) or 0),
            "open_tasks": open_tasks.get(a, 0),
            "pending": len(my_pending),
            "history": [{"text": e["text"], "t": e["t"].isoformat()} for e in events if e["agent"] == a][:6],
        }

    revenue = db.one("SELECT coalesce(sum(value),0) AS v FROM kpi_daily WHERE day = current_date AND channel = 'shopify' "
                     "AND category = '' AND metric = 'revenue'")["v"]
    return {
        "paused": db.is_paused(),
        "agents": agents,
        "approvals": [{"id": p["id"], "agent": p["agent"], "type": p["action_type"], "title": _action_title(p),
                       "reason": _short(p["reason"], 160), "image": _action_image(p),
                       "platforms": [str(x) for x in (_pl(p).get("platforms") or ([_pl(p)["platform"]] if _pl(p).get("platform") else []))
                                     if x],
                       "t": p["created_at"].isoformat()} for p in pending],
        "feed": [{"agent": e["agent"], "from": e.get("from"), "text": e["text"], "t": e["t"].isoformat(),
                  "kind": e["kind"], "id": e.get("id"), "ok": e.get("ok")} for e in events],
        "kpi": {"revenue_today": float(revenue or 0),
                "tokens_today": sum(v["tokens_today"] for v in agents.values()),
                "done_today": sum(v["done_today"] for v in agents.values() if v is not agents["kontrolor"]),
                "pending": len(pending)},
        "server_time": time.time(),
    }


@app.get("/api/stanje")
def get_state(ured: str | None = Cookie(default=None)) -> dict:
    _need(ured)
    try:
        return state()
    except Exception as e:  # noqa: BLE001
        import logging
        logging.getLogger("ured").exception("stanje")
        raise HTTPException(500, f"Greška pri čitanju stanja: {type(e).__name__}: {str(e)[:200]}") from e


@app.get("/api/pregled")
def get_overview(ured: str | None = Cookie(default=None)) -> dict:
    _need(ured)
    from . import pregled
    return pregled.overview()


class Decision(BaseModel):
    id: int
    ok: bool


@app.post("/api/odluka")
def decide(body: Decision, request: Request, ured: str | None = Cookie(default=None)) -> dict:
    _need(ured)
    if request.headers.get("x-ured") != "1":      # samo naša stranica (fetch s posebnim zaglavljem)
        raise HTTPException(403, "Odbijeno.")
    res = actions.owner_decision(body.id, body.ok)
    try:
        telegram.send(f"{'✅' if body.ok else '❌'} #{body.id} {'odobreno' if body.ok else 'odbijeno'} iz Kancelarije · "
                      f"{telegram.esc(res.get('status', ''))}", silent=True)
    except Exception:  # noqa: BLE001
        pass
    return {k: v for k, v in res.items() if k in ("status", "note", "error")}


# Ikone (na kraju, da ne prekriju druge rute)
@app.get("/{name}")
def icon(name: str):
    if name not in ICONS:
        raise HTTPException(404)
    return FileResponse(BRAND / ICONS[name], media_type="image/png")
