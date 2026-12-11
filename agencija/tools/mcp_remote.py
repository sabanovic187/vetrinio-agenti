"""Udaljeni MCP serveri: Meta oglasi, Klaviyo, Google Ads.

Agentima dajemo SAMO alate za čitanje (allowlist). Lista se pravi automatski:
pri startu pitamo server koje alate ima i uključujemo samo one čije ime počinje
s 'get', 'list', 'read', 'search', 'query', 'describe' ili sadrži 'insight'/'report'.
Pisanje ide preko propose_action -> Kontrolor -> odobrenje -> call_tool() ispod.
"""
from __future__ import annotations

import asyncio
import re

from .. import config

READ_PATTERN = re.compile(r"^(get|list|read|search|query|describe|fetch|find)|insight|report|preview", re.I)
_tool_cache: dict[str, list[dict]] = {}


def _server(name: str) -> dict | None:
    s = config.settings().get("mcp_servers", {}).get(name)
    if not s or not s.get("url"):
        return None
    token = config.env(s["token_env"])
    if not token:
        return None
    return {**s, "token": token}


async def _list_tools_async(url: str, token: str) -> list[dict]:
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    async with streamablehttp_client(url, headers={"Authorization": f"Bearer {token}"}) as (r, w, _):
        async with ClientSession(r, w) as s:
            await s.initialize()
            res = await s.list_tools()
            return [{"name": t.name, "description": t.description or ""} for t in res.tools]


def list_tools(name: str) -> list[dict]:
    if name not in _tool_cache:
        s = _server(name)
        _tool_cache[name] = asyncio.run(_list_tools_async(s["url"], s["token"])) if s else []
    return _tool_cache[name]


def read_only_names(tools: list[dict]) -> list[str]:
    return [t["name"] for t in tools if READ_PATTERN.search(t["name"])]


def toolsets(names: list[str]) -> tuple[list, list]:
    """(mcp_servers, tools) za Messages API, samo s alatima za čitanje."""
    servers, sets = [], []
    for name in names:
        s = _server(name)
        if not s:
            continue
        url = s.get("read_only_url") or s["url"]
        try:
            allowed = read_only_names(list_tools(name))
        except Exception:  # noqa: BLE001  server nedostupan: preskoči ga, agent radi bez njega
            continue
        if not allowed:
            continue
        servers.append({"type": "url", "url": url, "name": name, "authorization_token": s["token"]})
        sets.append({"type": "mcp_toolset", "mcp_server_name": name,
                     "default_config": {"enabled": False},
                     "configs": {t: {"enabled": True} for t in allowed}})
    return servers, sets


async def _call_async(url: str, token: str, tool: str, args: dict) -> str:
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    async with streamablehttp_client(url, headers={"Authorization": f"Bearer {token}"}) as (r, w, _):
        async with ClientSession(r, w) as s:
            await s.initialize()
            res = await s.call_tool(tool, args)
            text = "\n".join(getattr(c, "text", "") for c in res.content)
            if res.isError:
                raise RuntimeError(text or "MCP alat je vratio grešku")
            return text


def call_tool(server: str, tool: str, args: dict) -> str:
    """Izvršava alat za PISANJE. Poziva ga samo izvršilac nakon odobrenja."""
    s = _server(server)
    if not s:
        raise RuntimeError(f"MCP server '{server}' nije povezan.")
    return asyncio.run(_call_async(s["url"], s["token"], tool, args))
