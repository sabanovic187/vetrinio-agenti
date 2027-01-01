"""Interni API: n8n ga zove po rasporedu. Nije izložen internetu (samo Docker mreža)."""
from __future__ import annotations

import hmac
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException

from . import config, db, telegram
from .jobs import JOBS

log = logging.getLogger("agencija")

@asynccontextmanager
async def _lifespan(_app):
    db.ensure_brands(config.settings()["brands"])
    yield


app = FastAPI(title="AI agencija", lifespan=_lifespan)
_running: set[str] = set()
_lock = threading.Lock()


def _auth(token: str | None) -> None:
    expected = config.env("AGENCIJA_API_TOKEN") or ""
    if not expected or not token or not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=401, detail="Neovlašteno")


@app.get("/health")
def health() -> dict:
    return {"ok": True, "paused": db.is_paused()}


@app.post("/jobs/{name}")
def run_job(name: str, x_agencija_token: str | None = Header(default=None)) -> dict:
    _auth(x_agencija_token)
    if name not in JOBS:
        raise HTTPException(404, f"Nepoznat posao: {name}")
    quiet = config.settings().get("quiet_mode") or {}
    if quiet.get("enabled") and name not in quiet.get("allowed_jobs", []):
        return {"status": "skipped", "reason": "quiet_mode", "job": name}
    with _lock:
        if name in _running:
            return {"status": "already_running"}
        _running.add(name)

    def _work() -> None:
        try:
            JOBS[name]()
        except Exception as e:  # noqa: BLE001
            log.exception("Posao %s nije uspio", name)
            try:
                telegram.send(f"⚠️ Posao <b>{telegram.esc(name)}</b> nije uspio: {telegram.esc(str(e)[:500])}")
            except Exception:  # noqa: BLE001
                pass
        finally:
            with _lock:
                _running.discard(name)

    threading.Thread(target=_work, daemon=True).start()
    return {"status": "started", "job": name}


# --- Alati za izolovani skill kontejner ----------------------------------------------
# Kontejner 'skills' nema bazu ni ključeve; ovdje izvršavamo njegove pozive alata,
# s istim provjerama (Kontrolor, pravila) kao za lokalne agente.

def _skill_auth(token: str | None) -> None:
    expected = config.env("SKILL_TOOLS_TOKEN") or ""
    if not expected or not token or not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=401, detail="Neovlašteno")


def _skill_tools(agent: str, brand: str | None):
    from .toolkit import AGENTS, agent_tools
    if agent not in config.settings().get("skill_agents", {}) or agent not in AGENTS:
        raise HTTPException(403, f"Agent '{agent}' nema pristup preko skill kontejnera")
    if brand and brand not in config.brand_slugs():
        raise HTTPException(404, f"Nepoznat brend: {brand}")
    import anthropic
    return {t.name: t for t in agent_tools(agent, brand or None, anthropic.Anthropic())}


@app.get("/tools/spec")
def tools_spec(agent: str, brand: str = "", x_skill_token: str | None = Header(default=None)) -> list[dict]:
    _skill_auth(x_skill_token)
    return [t.schema() for t in _skill_tools(agent, brand or None).values()]


@app.post("/tools/call")
def tools_call(body: dict, x_skill_token: str | None = Header(default=None)) -> dict:
    import json as _json
    _skill_auth(x_skill_token)
    tools = _skill_tools(body.get("agent", ""), body.get("brand") or None)
    t = tools.get(body.get("tool", ""))
    if t is None:
        raise HTTPException(404, "Alat nije dozvoljen ovom agentu")
    try:
        out = t.fn(**(body.get("input") or {}))
        text = out if isinstance(out, str) else _json.dumps(out, ensure_ascii=False, default=str)
        return {"output": text[:50_000], "is_error": False}
    except Exception as e:  # noqa: BLE001
        return {"output": f"Greška: {e}", "is_error": True}
