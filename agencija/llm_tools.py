"""Strukturirani odgovor modela preko jednog alata.

Neki modeli ne podržavaju prisilni tool_choice ("tool"/"any"). Tada tražimo isto
s tool_choice "auto" i jasnom uputom, a kao zadnju rezervu čitamo JSON iz teksta.
"""
from __future__ import annotations

import json

_unsupported: set[str] = set()   # modeli za koje znamo da odbijaju prisilni alat


def _extract(resp) -> dict | None:
    for b in resp.content:
        if getattr(b, "type", "") == "tool_use":
            return b.input
    raw = "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "") == "text").strip()
    if "{" in raw and "}" in raw:
        try:
            return json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
        except ValueError:
            return None
    return None


def _is_choice_error(e: Exception) -> bool:
    return "tool_choice" in str(e)


def call_tool(client, *, model: str, tool: dict, messages: list, max_tokens: int = 1500,
              system: str | None = None) -> dict:
    """Vrati ulaz alata (dict). Prazan dict ako model nije dao upotrebljiv odgovor."""
    base = {"model": model, "max_tokens": max_tokens, "tools": [tool], "messages": messages}
    if system:
        base["system"] = system
    if model not in _unsupported:
        try:
            resp = client.messages.create(**base, tool_choice={"type": "tool", "name": tool["name"]})
            return _extract(resp) or {}
        except Exception as e:  # noqa: BLE001
            if not _is_choice_error(e):
                raise
            _unsupported.add(model)
    hint = f"\n\nOdgovori ISKLJUČIVO pozivom alata `{tool['name']}`, bez ikakvog drugog teksta."
    fallback = dict(base)
    fallback["system"] = (system or "") + hint
    resp = client.messages.create(**fallback, tool_choice={"type": "auto"})
    return _extract(resp) or {}
