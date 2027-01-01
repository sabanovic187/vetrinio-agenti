"""Tanki klijent za OpenAI API (bez SDK-a). Ključ: STUDIO_OPENAI_API_KEY u okruženju."""
from __future__ import annotations

import base64
import json

import httpx

from . import config

BASE = "https://api.openai.com/v1"


class OpenAIError(RuntimeError):
    pass


def _key() -> str:
    k = config.env("STUDIO_OPENAI_API_KEY") or config.env("OPENAI_API_KEY")
    if not k:
        raise OpenAIError("Nedostaje STUDIO_OPENAI_API_KEY u studio/.env")
    return k


def _post(path: str, payload: dict, timeout: float = 180) -> dict:
    r = httpx.post(f"{BASE}{path}", json=payload, timeout=timeout,
                   headers={"Authorization": f"Bearer {_key()}"})
    if r.status_code >= 400:
        try:
            msg = r.json().get("error", {}).get("message", r.text)
        except Exception:  # noqa: BLE001
            msg = r.text
        raise OpenAIError(f"OpenAI {r.status_code}: {msg[:300]}")
    return r.json()


def chat_json(system: str, user: str, model: str | None = None) -> dict:
    model = model or config.settings()["text_model"]
    data = _post("/chat/completions", {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "response_format": {"type": "json_object"},
    })
    text = data["choices"][0]["message"]["content"]
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise OpenAIError(f"Model nije vratio ispravan JSON: {e}") from e


def image(prompt: str, out_path: str, size: str = "1024x1536") -> str:
    s = config.settings()
    data = _post("/images/generations", {"model": s["image_model"], "prompt": prompt, "size": size,
                                         "quality": s["image_quality"], "n": 1}, timeout=240)
    item = data["data"][0]
    if item.get("b64_json"):
        raw = base64.b64decode(item["b64_json"])
    else:
        raw = httpx.get(item["url"], timeout=120).content
    with open(out_path, "wb") as f:
        f.write(raw)
    return out_path
