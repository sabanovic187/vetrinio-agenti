"""Agent: Claude + alati u petlji.

Lokalne alate (Shopify, baza, prijedlozi radnji) izvršavamo mi.
Udaljene MCP servere (Meta oglasi, Klaviyo, Google Ads) Claude zove direktno preko
MCP konektora, ali SAMO alate za čitanje; pisanje ide kroz propose_action.
"""
from __future__ import annotations

import datetime as dt
import json
import traceback
from dataclasses import dataclass
from typing import Any, Callable

from . import config

MCP_BETA = "mcp-client-2025-11-20"


@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict
    fn: Callable[..., Any]

    def schema(self) -> dict:
        return {"name": self.name, "description": self.description, "input_schema": self.input_schema}


def _client():
    import anthropic
    return anthropic.Anthropic()


def _block_to_dict(b) -> dict:
    return b.model_dump(exclude_none=True) if hasattr(b, "model_dump") else dict(b)


# Svaki rezultat alata ostaje u razgovoru i šalje se ponovo u svakom sljedećem koraku, pa ga držimo malim.
TOOL_RESULT_MAX = int(config.env("TOOL_RESULT_MAX", "12000"))


def _cache_tail(messages: list[dict]) -> list[dict]:
    """Označi zadnju poruku za keš, da se dosadašnji razgovor u sljedećem koraku čita iz keša."""
    if not messages:
        return messages
    out = [dict(m) for m in messages]
    last = out[-1]
    content = last["content"]
    if isinstance(content, str):
        content = [{"type": "text", "text": content}]
    content = [dict(b) for b in content]
    for b in content:
        b.pop("cache_control", None)
    if content and content[-1].get("type") in ("text", "tool_result"):
        content[-1]["cache_control"] = {"type": "ephemeral"}
    last["content"] = content
    return out


class Agent:
    def __init__(self, name: str, brand: str | None, tools: list[Tool], *, job: str | None = None,
                 client=None, mcp: tuple[list, list] | None = None, model: str | None = None,
                 recorder: Callable[[dict], None] | None = None, max_tokens: int = 16000):
        self.name, self.brand, self.job = name, brand, job
        self.tools = {t.name: t for t in tools}
        self.client = client or _client()
        self.mcp_servers, self.mcp_toolsets = mcp or ([], [])
        self.model = model or config.model_for(name)
        self.recorder = recorder
        self.max_tokens = max_tokens
        self.server_tools: list[dict] = []   # npr. web_search, izvršava ga Anthropic
        self._system_cache: str | None = None
        self.budget_check: Callable[[], None] | None = None   # baca grešku ako je dnevni budžet potrošen

    def system_prompt(self) -> str:
        parts = [config.prompt(self.name)]
        if (k := config.knowledge(self.name)):
            parts.append(k)
        parts.append(f"Danas je {dt.date.today().isoformat()}.")
        if self.brand:
            b = config.brand(self.brand)
            facts = {k: b.get(k) for k in ("name", "markets", "languages", "currency", "has_supplements", "owner_on_camera", "limits")}
            parts.append(f"# Brend: {self.brand}\n```json\n{json.dumps(facts, ensure_ascii=False, indent=2)}\n```")
            parts.append("# Brend knjiga\n" + config.brand_book(self.brand))
        return "\n\n".join(parts)

    def _create(self, messages: list[dict]):
        # Keširanje: sistemski prompt (brend knjiga) i alati se ne mijenjaju između koraka, pa se
        # od drugog koraka naplaćuju ~10% cijene umjesto pune.
        system = [{"type": "text", "text": self._system_cache or self.system_prompt(), "cache_control": {"type": "ephemeral"}}]
        self._system_cache = system[0]["text"]
        kwargs = dict(model=self.model, max_tokens=self.max_tokens, system=system, messages=_cache_tail(messages))
        tools = [t.schema() for t in self.tools.values()] + self.server_tools
        if tools:
            tools[-1] = {**tools[-1], "cache_control": {"type": "ephemeral"}}
        if self.mcp_servers:
            return self.client.beta.messages.create(
                **kwargs, tools=tools + self.mcp_toolsets, mcp_servers=self.mcp_servers, betas=[MCP_BETA])
        return self.client.messages.create(**kwargs, tools=tools) if tools else self.client.messages.create(**kwargs)

    def run(self, task: str, max_turns: int = 25) -> str:
        messages: list[dict] = [{"role": "user", "content": task}]
        usage = {"input_tokens": 0, "output_tokens": 0, "tool_calls": 0}
        final_text, status, error = "", "ok", None
        if self.budget_check:
            self.budget_check()
        try:
            for _ in range(max_turns):
                resp = self._create(messages)
                u = resp.usage
                # cijena u "ekvivalentu" običnih ulaznih tokena: upis u keš 1,25x, čitanje iz keša 0,1x
                usage["input_tokens"] += int((getattr(u, "input_tokens", 0) or 0)
                                             + 1.25 * (getattr(u, "cache_creation_input_tokens", 0) or 0)
                                             + 0.1 * (getattr(u, "cache_read_input_tokens", 0) or 0))
                usage["output_tokens"] += getattr(resp.usage, "output_tokens", 0) or 0
                content = [_block_to_dict(b) for b in resp.content]

                if resp.stop_reason == "max_tokens":   # odgovor odsječen: ne izvršavaj ga, traži kraće korake
                    note = {"type": "text", "text": (
                        "Tvoj prethodni odgovor je bio predug i odsječen, pa nijedan alat iz njega nije izvršen. "
                        "Ponovi ga u manjim koracima: najviše 2-3 poziva alata po odgovoru i kraći tekstovi.")}
                    last = messages[-1]
                    if isinstance(last["content"], str):
                        last["content"] = [{"type": "text", "text": last["content"]}]
                    last["content"] = [b for b in last["content"] if b.get("text") != note["text"]] + [note]
                    continue

                messages.append({"role": "assistant", "content": content})
                final_text = "".join(b.get("text", "") for b in content if b.get("type") == "text") or final_text

                if resp.stop_reason == "pause_turn":   # dug server alat (npr. pretraga): samo nastavi
                    continue
                calls = [b for b in content if b.get("type") == "tool_use"]
                if resp.stop_reason != "tool_use" or not calls:
                    break
                results = []
                for call in calls:
                    usage["tool_calls"] += 1
                    results.append(self._run_tool(call))
                messages.append({"role": "user", "content": results})
            else:
                final_text += "\n[Agent je dostigao maksimalan broj koraka.]"
        except Exception as e:  # noqa: BLE001
            status, error = "error", f"{e}\n{traceback.format_exc()}"
            raise
        finally:
            if self.recorder:
                self.recorder({"brand": self.brand, "agent": self.name, "job": self.job, "model": self.model,
                               "status": status, "summary": final_text[:2000], "error": error, **usage})
        return final_text

    def _run_tool(self, call: dict) -> dict:
        tool = self.tools.get(call["name"])
        if tool is None:
            return {"type": "tool_result", "tool_use_id": call["id"], "is_error": True,
                    "content": f"Nepoznat alat: {call['name']}"}
        try:
            out = tool.fn(**(call.get("input") or {}))
            text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False, default=str)
            if len(text) > TOOL_RESULT_MAX:
                text = text[:TOOL_RESULT_MAX] + (f"\n[ODSJEČENO: rezultat ima {len(text)} znakova, prikazano {TOOL_RESULT_MAX}. "
                                                 "Suzi upit (search, manji limit) umjesto da tražiš sve.]")
            return {"type": "tool_result", "tool_use_id": call["id"], "content": text}
        except Exception as e:  # noqa: BLE001
            return {"type": "tool_result", "tool_use_id": call["id"], "is_error": True, "content": f"Greška: {e}"}
