"""Izolovani skill kontejner: opcije Agent SDK-a, limit slika, zaštita internih alata."""
import asyncio
import os
from pathlib import Path

import pytest

from agencija import skills_runner as sr

PLUGINS = Path(__file__).resolve().parent.parent / "vendor" / "plugins"
FAKE_SPEC = [{"name": "save_creative", "description": "x", "input_schema": {"type": "object", "properties": {}}},
             {"name": "propose_action", "description": "x", "input_schema": {"type": "object", "properties": {}}}]


@pytest.fixture
def runner_env(tmp_path, monkeypatch):
    monkeypatch.setattr(sr, "PLUGINS_DIR", PLUGINS)
    monkeypatch.setattr(sr, "MEDIA_DIR", tmp_path / "media")
    monkeypatch.setattr(sr, "_api", lambda method, path, **kw: FAKE_SPEC)
    return tmp_path


@pytest.mark.skipif(not PLUGINS.exists(), reason="skillovi nisu preuzeti (vendor/fetch_skills.sh)")
def test_opcije_seo_agenta(runner_env):
    o = sr.build_options("seo", "store", runner_env)
    assert o.permission_mode == "dontAsk"
    assert o.max_budget_usd == 6
    assert {Path(p["path"]).name for p in o.plugins} == {"claude-seo", "claude-blog"}
    assert "mcp__agencija__propose_action" in o.allowed_tools
    assert not any(t.startswith("mcp__banana") for t in o.allowed_tools)


def test_opcije_vizuelnog_agenta_openai(runner_env):
    o = sr.build_options("visual", "store", runner_env)
    assert "slike" in o.mcp_servers and "banana" not in o.mcp_servers
    assert "mcp__slike__image_edit" in o.allowed_tools
    assert not (runner_env / ".agencija-plugin").exists()       # banana se ne učitava


@pytest.mark.skipif(not PLUGINS.exists(), reason="skillovi nisu preuzeti (vendor/fetch_skills.sh)")
def test_opcije_vizuelnog_agenta_gemini(runner_env, monkeypatch):
    from agencija import config
    st = config.settings()
    visual = {**st["skill_agents"]["visual"], "image_provider": "gemini"}
    monkeypatch.setattr(config, "settings", lambda: {**st, "skill_agents": {**st["skill_agents"], "visual": visual}})
    o = sr.build_options("visual", "store", runner_env)
    assert "banana" in o.mcp_servers and "slike" not in o.mcp_servers
    assert o.mcp_servers["banana"]["env"]["BANANA_OUTPUT_DIR"].endswith("/store")
    assert (runner_env / ".agencija-plugin" / "skills" / "banana" / "SKILL.md").exists()
    assert "PreToolUse" in o.hooks


def test_dnevni_limit_slika(runner_env):
    hook = sr.image_guard("store", limit=3)
    run = lambda tool: asyncio.run(hook({"tool_name": f"mcp__banana__{tool}"}, None, None))
    assert run("banana_plan") == {}                       # planiranje je besplatno
    assert run("banana_generate") == {}                   # 1
    assert run("banana_edit") == {}                       # 2
    denied = run("banana_portfolio_generate")             # +3 > 3
    assert denied["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert run("banana_generate") == {}                   # 3
    assert run("banana_generate")["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert sr.images_used("store") == 3
    assert sr.images_used("drugi") == 0                 # brojač je po prodavnici


@pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="nema DATABASE_URL")
def test_interni_alati_zasticeni(monkeypatch):
    from fastapi.testclient import TestClient
    from agencija.api import app
    monkeypatch.setenv("SKILL_TOOLS_TOKEN", "tajna2")
    with TestClient(app) as c:
        h = {"x-skill-token": "tajna2"}
        assert c.get("/tools/spec", params={"agent": "seo", "brand": "store"}, headers={"x-skill-token": "krivo"}).status_code == 401
        assert c.get("/tools/spec", params={"agent": "analyst", "brand": "store"}, headers=h).status_code == 403
        names = [t["name"] for t in c.get("/tools/spec", params={"agent": "seo", "brand": "store"}, headers=h).json()]
        assert "propose_action" in names and "record_kpi" not in names
        r = c.post("/tools/call", headers=h, json={"agent": "seo", "brand": "store", "tool": "record_kpi", "input": {}})
        assert r.status_code == 404
        r = c.post("/tools/call", headers=h, json={"agent": "seo", "brand": "store", "tool": "propose_action",
                                                   "input": {"action_type": "shopify.delete_product",
                                                             "payload": {"product_id": "x"}, "reason": "t"}}).json()
        assert '"blocked"' in r["output"]


@pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="nema DATABASE_URL")
def test_glavni_sistem_salje_seo_agenta_u_skill_kontejner(monkeypatch):
    from types import SimpleNamespace as NS
    from agencija import db, remote_agent, toolkit
    monkeypatch.setenv("SKILL_RUNNER_URL", "http://skills:8100")
    sent = {}

    def fake_post(url, **kw):
        sent.update(url=url, json=kw["json"])
        return NS(raise_for_status=lambda: None, json=lambda: {
            "text": "Audit gotov.", "is_error": False,
            "usage": {"input_tokens": 100, "output_tokens": 50, "tool_calls": 7, "model": "m"}})
    monkeypatch.setattr(remote_agent.httpx, "post", fake_post)

    a = toolkit.build_agent("seo", "store", job="test")
    assert isinstance(a, remote_agent.RemoteSkillAgent)
    assert a.run("Uradi SEO audit") == "Audit gotov."
    assert sent["url"] == "http://skills:8100/run" and sent["json"]["agent"] == "seo"
    row = db.one("SELECT tool_calls, status FROM agent_runs WHERE job = 'test' ORDER BY id DESC LIMIT 1")
    assert row == {"tool_calls": 7, "status": "ok"}
    # agenti bez skillova i dalje rade lokalno
    assert not isinstance(toolkit.build_agent("analyst", "store", client=NS(messages=None)), remote_agent.RemoteSkillAgent)
