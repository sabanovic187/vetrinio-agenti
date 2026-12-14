"""Izolovani runner za agente sa skillovima (Claude Agent SDK).

Radi u kontejneru 'skills' koji NEMA bazu ni ključeve za Shopify/Meta/Klaviyo/Google Ads.
Naši alati (proizvodi, nacrti, propose_action...) dolaze preko internog API-ja glavnog
kontejnera, pa sve radnje prema vani i dalje idu kroz Kontrolora i odobrenja.

Dozvoljeni alati su zatvorena lista (permission_mode='dontAsk' odbija sve ostalo).
Plaćeno generisanje slika ima tvrdi dnevni limit po brendu.
"""
from __future__ import annotations

import datetime as dt
import hmac
import json
import os
import shutil
import uuid
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from . import config

PLUGINS_DIR = Path(os.environ.get("PLUGINS_DIR", config.ROOT / "vendor" / "plugins"))
WORK_DIR = Path(os.environ.get("WORK_DIR", "/work"))
MEDIA_DIR = Path(os.environ.get("MEDIA_DIR", "/media"))

# Ugrađeni alati Claude Codea koje skillovi trebaju. Sve ostalo je zabranjeno.
BUILTIN_TOOLS = ["Skill", "Read", "Write", "Edit", "Glob", "Grep", "Bash", "WebSearch", "WebFetch", "Task", "Agent", "TodoWrite"]
BANANA_TOOLS = ["banana_models", "banana_plan", "banana_portfolio_plan", "banana_typeset",
                "banana_generate", "banana_edit", "banana_portfolio_generate"]
PAID_IMAGE_TOOLS = {"banana_generate": 1, "banana_edit": 1, "banana_portfolio_generate": 3}


# --- Alati glavnog sistema, preko internog API-ja ----------------------------------

def _api(method: str, path: str, **kw) -> Any:
    base = os.environ["AGENCIJA_API_URL"].rstrip("/")
    r = httpx.request(method, base + path, timeout=120,
                      headers={"x-skill-token": os.environ.get("SKILL_TOOLS_TOKEN", "")}, **kw)
    r.raise_for_status()
    return r.json()


def build_tool_server(agent: str, brand: str | None):
    from claude_agent_sdk import create_sdk_mcp_server, tool

    specs = _api("GET", "/tools/spec", params={"agent": agent, "brand": brand or ""})
    tools = []
    for spec in specs:
        def make(name: str):
            async def call(args: dict) -> dict:
                import asyncio
                try:
                    res = await asyncio.to_thread(_api, "POST", "/tools/call",
                                                  json={"agent": agent, "brand": brand, "tool": name, "input": args})
                    return {"content": [{"type": "text", "text": res["output"]}], "is_error": res.get("is_error", False)}
                except Exception as e:  # noqa: BLE001
                    return {"content": [{"type": "text", "text": f"Greška: {e}"}], "is_error": True}
            return call
        tools.append(tool(spec["name"], spec["description"], spec["input_schema"])(make(spec["name"])))
    return create_sdk_mcp_server("agencija", tools=tools), [f"mcp__agencija__{s['name']}" for s in specs]


# --- Limit za plaćene slike ---------------------------------------------------------

def _counter_path() -> Path:
    return MEDIA_DIR / ".image_counter.json"


def images_used(brand: str, day: str | None = None) -> int:
    day = day or dt.date.today().isoformat()
    try:
        return json.loads(_counter_path().read_text()).get(day, {}).get(brand or "-", 0)
    except FileNotFoundError:
        return 0


def _add_images(brand: str, n: int) -> None:
    day = dt.date.today().isoformat()
    try:
        data = json.loads(_counter_path().read_text())
    except FileNotFoundError:
        data = {}
    data = {day: data.get(day, {})}            # čuvamo samo današnji dan
    data[day][brand or "-"] = data[day].get(brand or "-", 0) + n
    _counter_path().parent.mkdir(parents=True, exist_ok=True)
    _counter_path().write_text(json.dumps(data))


def image_guard(brand: str | None, limit: int):
    """PreToolUse hook: odbija plaćeno generisanje preko dnevnog limita."""
    async def hook(input_data: dict, tool_use_id: str | None, context) -> dict:
        name = input_data.get("tool_name", "").rsplit("__", 1)[-1]
        cost = PAID_IMAGE_TOOLS.get(name)
        if cost is None:
            return {}
        if images_used(brand) + cost > limit:
            return {"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": f"Dnevni limit slika za brend ({limit}) je potrošen. Nastavi bez novih slika."}}
        _add_images(brand, cost)
        return {}
    return hook


# --- Slike preko OpenAI-ja (in-process alati, s istim dnevnim limitom) ----------------

IMAGE_TOOLS = ["image_generate", "image_edit"]


def build_image_server(brand: str | None, cfg: dict):
    from claude_agent_sdk import create_sdk_mcp_server
    return create_sdk_mcp_server("slike", tools=image_tools(brand, cfg))


def image_tools(brand: str | None, cfg: dict) -> list:
    import asyncio

    from claude_agent_sdk import tool

    from . import images_openai as io

    model = cfg.get("image_model", "gpt-image-2.5-sunburst")
    limit = int(cfg.get("max_images_per_day", 10))
    common = {"prompt": {"type": "string"},
              "size": {"type": "string", "enum": sorted(io.SIZES)},
              "quality": {"type": "string", "enum": sorted(io.QUALITIES)},
              "n": {"type": "integer", "minimum": 1, "maximum": 4}}

    def reserve(n: int) -> str | None:
        if images_used(brand) + n > limit:
            return f"Dnevni limit slika za brend ({limit}) je potrošen. Nastavi bez novih slika."
        _add_images(brand, n)
        return None

    def reply(fn, args: dict) -> dict:
        n = int(args.get("n") or 1)
        msg = reserve(n)
        if msg:
            return {"content": [{"type": "text", "text": msg}], "is_error": True}
        try:
            res = fn(args)
            return {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}]}
        except Exception as e:  # noqa: BLE001
            return {"content": [{"type": "text", "text": f"Greška: {e}"}], "is_error": True}

    @tool("image_generate", "Nova slika iz opisa (OpenAI). Za proizvode radije koristi image_edit s pravom fotografijom. "
          "Vraća putanje sačuvanih slika.", {"type": "object", "properties": common, "required": ["prompt"]})
    async def image_generate(args: dict) -> dict:
        return await asyncio.to_thread(reply, lambda a: io.generate(
            a["prompt"], model=model, media_dir=MEDIA_DIR, brand=brand, size=a.get("size", "1024x1024"),
            quality=a.get("quality", cfg.get("image_quality", "medium")), n=int(a.get("n") or 1)), args)

    @tool("image_edit", "Nova slika na osnovu PRAVIH fotografija proizvoda (URL sa cdn.shopify.com ili putanja iz "
          "media foldera): nova scena, pozadina, lifestyle kadar, a proizvod ostaje vjeran originalu.",
          {"type": "object", "properties": {**common, "references": {"type": "array", "items": {"type": "string"}}},
           "required": ["prompt", "references"]})
    async def image_edit(args: dict) -> dict:
        return await asyncio.to_thread(reply, lambda a: io.edit(
            a["prompt"], a["references"], model=model, media_dir=MEDIA_DIR, brand=brand,
            size=a.get("size", "1024x1024"), quality=a.get("quality", cfg.get("image_quality", "medium")),
            n=int(a.get("n") or 1)), args)

    return [image_generate, image_edit]


# --- Sastavljanje opcija za Agent SDK -----------------------------------------------

STANDING_APPROVAL = """
## Odobrenja u ovom okruženju
Radiš bez čovjeka u razgovoru. Vlasnik je unaprijed odobrio:
- čitanje i analizu bilo koje javne stranice, uključujući njegove prodavnice;
- plaćeno generisanje slika u okviru dnevnog limita koji sistem sam provodi (kad skill traži
  potvrdu plana, prikaži plan u svom izvještaju i nastavi s tačno tim planom).
Sve prema vani (objava, promjena proizvoda, slanje) radi ISKLJUČIVO alatom
mcp__agencija__propose_action. Rezultate (članke, audite, slike) sačuvaj s
mcp__agencija__save_creative; fajlove snimaj samo u svoj radni folder.
"""


def build_options(agent: str, brand: str | None, run_dir: Path):
    from claude_agent_sdk import ClaudeAgentOptions, HookMatcher

    cfg = config.settings()["skill_agents"][agent]
    server, our_tools = build_tool_server(agent, brand)

    plugins = [{"type": "local", "path": str(PLUGINS_DIR / p)} for p in cfg.get("plugins", [])]
    mcp_servers: dict = {"agencija": server}
    allowed = BUILTIN_TOOLS + our_tools
    hooks = {}

    # Pojedinačni skillovi bez pluginovog .mcp.json-a (npr. banana): pakujemo ih u mali lokalni
    # plugin u radnom folderu, a njihov MCP server registrujemo sami, s našim ključem i limitom.
    if cfg.get("project_skills") and cfg.get("image_provider") == "gemini":
        local = run_dir / ".agencija-plugin"
        (local / ".claude-plugin").mkdir(parents=True, exist_ok=True)
        (local / ".claude-plugin" / "plugin.json").write_text(json.dumps(
            {"name": "agencija-skills", "version": "1.0.0", "description": "Odabrani vanjski skillovi"}))
        for s in cfg["project_skills"]:
            src = PLUGINS_DIR / s["plugin"] / "skills" / s["skill"]
            shutil.copytree(src, local / "skills" / s["skill"], dirs_exist_ok=True)
        plugins.append({"type": "local", "path": str(local)})

    if cfg.get("image_provider") == "openai":
        mcp_servers["slike"] = build_image_server(brand, cfg)
        allowed += [f"mcp__slike__{t}" for t in IMAGE_TOOLS]

    if cfg.get("image_provider") == "gemini":
        mcp_servers["banana"] = {
            "type": "stdio", "command": "python3",
            "args": [str(PLUGINS_DIR / "banana-claude/skills/banana/scripts/mcp_server.py")],
            "env": {"GEMINI_API_KEY": os.environ.get("GEMINI_API_KEY", ""), "PYTHONUNBUFFERED": "1",
                    "BANANA_OUTPUT_DIR": str(MEDIA_DIR / (brand or "zajednicko")),
                    "BANANA_HOME": str(MEDIA_DIR / ".banana")},
        }
        allowed += [f"mcp__banana__{t}" for t in BANANA_TOOLS]
        hooks["PreToolUse"] = [HookMatcher(matcher="mcp__banana__.*",
                                           hooks=[image_guard(brand, int(cfg.get("max_images_per_day", 10)))])]

    system = _system_prompt(agent, brand) + "\n" + STANDING_APPROVAL
    return ClaudeAgentOptions(
        model=config.model_for(agent),
        system_prompt={"type": "preset", "preset": "claude_code", "append": system},
        plugins=plugins,
        mcp_servers=mcp_servers,
        allowed_tools=allowed,
        permission_mode="dontAsk",
        setting_sources=["project"],          # samo skillovi iz radnog foldera, bez tuđih podešavanja
        cwd=str(run_dir),
        max_turns=int(cfg.get("max_turns", 60)),
        max_budget_usd=float(cfg.get("max_budget_usd", 3)),
        hooks=hooks or None,
        env={"HOME": str(run_dir)},
    )


def _system_prompt(agent: str, brand: str | None) -> str:
    parts = [config.prompt(agent), f"Danas je {dt.date.today().isoformat()}."]
    if (k := config.knowledge(agent)):
        parts.append(k)
    if brand:
        b = config.brand(brand)
        facts = {k: b.get(k) for k in ("name", "shop_domain", "markets", "languages", "currency",
                                        "has_supplements", "owner_on_camera", "limits")}
        parts.append(f"# Brend: {brand}\n```json\n{json.dumps(facts, ensure_ascii=False, indent=2)}\n```")
        parts.append("# Brend knjiga\n" + config.brand_book(brand))
    return "\n\n".join(parts)


async def run_agent(agent: str, brand: str | None, task: str) -> dict:
    from claude_agent_sdk import AssistantMessage, ResultMessage, TextBlock, ToolUseBlock, query

    run_dir = WORK_DIR / f"{dt.date.today().isoformat()}-{agent}-{uuid.uuid4().hex[:8]}"
    run_dir.mkdir(parents=True, exist_ok=True)
    options = build_options(agent, brand, run_dir)
    texts, tool_calls, result = [], 0, None
    async for msg in query(prompt=task, options=options):
        if isinstance(msg, AssistantMessage):
            for b in msg.content:
                if isinstance(b, TextBlock):
                    texts.append(b.text)
                elif isinstance(b, ToolUseBlock):
                    tool_calls += 1
        elif isinstance(msg, ResultMessage):
            result = msg
    usage = (getattr(result, "usage", None) or {}) if result else {}
    return {
        "text": (getattr(result, "result", None) or (texts[-1] if texts else "")) if result else "\n".join(texts[-1:]),
        "is_error": bool(getattr(result, "is_error", False)) if result else True,
        "usage": {"input_tokens": usage.get("input_tokens", 0), "output_tokens": usage.get("output_tokens", 0),
                  "tool_calls": tool_calls, "cost_usd": getattr(result, "total_cost_usd", None),
                  "model": options.model},
        "run_dir": str(run_dir),
    }


# --- HTTP ----------------------------------------------------------------------------

app = FastAPI(title="AI agencija – skills")


class RunRequest(BaseModel):
    agent: str
    brand: str | None = None
    task: str
    job: str | None = None


@app.get("/health")
def health() -> dict:
    return {"ok": True, "plugins": sorted(p.name for p in PLUGINS_DIR.iterdir()) if PLUGINS_DIR.exists() else []}


@app.post("/run")
async def run(req: RunRequest, x_skill_runner_token: str | None = Header(default=None)) -> dict:
    expected = os.environ.get("SKILL_RUNNER_TOKEN", "")
    if not expected or not x_skill_runner_token or not hmac.compare_digest(expected, x_skill_runner_token):
        raise HTTPException(401, "Neovlašteno")
    if req.agent not in config.settings().get("skill_agents", {}):
        raise HTTPException(404, f"Agent '{req.agent}' ne radi u ovom kontejneru")
    try:
        return await run_agent(req.agent, req.brand, req.task)
    except Exception as e:  # noqa: BLE001
        return {"text": "", "is_error": True, "error": str(e), "usage": {}}
