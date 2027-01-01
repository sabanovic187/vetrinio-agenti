"""Tanki klijent za OpenAI API (bez SDK-a). Ključ: STUDIO_OPENAI_API_KEY u okruženju."""
from __future__ import annotations

import base64
import json
import re

import httpx

from . import config

BASE = "https://api.openai.com/v1"


class OpenAIError(RuntimeError):
    pass


def _key() -> str:
    from . import store
    k = store.get("openai_key")
    if not k:
        raise OpenAIError("OpenAI ključ nije upisan (Admin → Podešavanja)")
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


def list_models() -> list[str]:
    r = httpx.get(f"{BASE}/models", timeout=30, headers={"Authorization": f"Bearer {_key()}"})
    if r.status_code >= 400:
        raise OpenAIError(f"OpenAI {r.status_code}: ne mogu pročitati listu modela")
    return [m["id"] for m in r.json().get("data", [])]


def _version(mid: str) -> tuple:
    """'gpt-5.2-mini-2026-03-01' -> (5, 2, datum) za poređenje (veće = novije)."""
    m = re.match(r"gpt-(?:image-)?(\d+)(?:\.(\d+))?", mid)
    if not m:
        return (0, 0, "")
    return (int(m.group(1)), int(m.group(2) or 0), mid)


BAD = ("audio", "realtime", "search", "transcribe", "tts", "codex", "instruct", "embedding", "moderation", "nano")


def best_model(kind: str) -> str:
    """Najnoviji dostupni model: 'text' = gpt-X-mini, 'image' = gpt-image(-mini)."""
    ids = list_models()
    if kind == "image":
        cands = [i for i in ids if i.startswith("gpt-image")]
        if cands:  # najnovija generacija, u njoj jeftinija 'mini' verzija ako postoji
            top = max(_version(i)[:2] for i in cands)
            gen = [i for i in cands if _version(i)[:2] == top]
            minis = [i for i in gen if "mini" in i] or gen
        else:
            minis = []
    else:
        cands = [i for i in ids if re.match(r"gpt-\d", i) and not any(b in i for b in BAD) and "image" not in i]
        minis = [i for i in cands if "mini" in i] or cands
    if not minis:
        raise OpenAIError(f"Na OpenAI nalogu nema dostupnog modela za {kind}")
    # bez datuma u nazivu (alias) ima prednost pred verzijom s datumom iste generacije
    minis.sort(key=lambda i: (_version(i)[:2], not re.search(r"\d{4}-\d{2}-\d{2}", i)))
    return minis[-1]


def _model_gone(e: Exception) -> bool:
    t = str(e).lower()
    return any(k in t for k in ("deprecated", "does not exist", "model_not_found", "not found", "no longer available"))


def _switch(kind: str) -> str:
    from . import store
    new = best_model(kind)
    store.update({"text_model" if kind == "text" else "image_model": new})
    return new


def chat_json(system: str, user: str, model: str | None = None, images: list[str] | None = None, timeout: float = 180) -> dict:
    model = model or config.settings()["text_model"]
    if "json" not in (system + user).lower():     # OpenAI odbija JSON način rada ako se ta riječ nigdje ne spominje
        system += "\n\nAnswer with one JSON object only."
    content = user if not images else [{"type": "text", "text": user}] + [
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(open(p, "rb").read()).decode(), "detail": "high"}} for p in images]
    payload = {"model": model,
               "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
               "response_format": {"type": "json_object"}}
    try:
        data = _post("/chat/completions", payload, timeout)
    except OpenAIError as e:
        if not _model_gone(e):
            raise
        payload["model"] = _switch("text")   # model ugašen: prelazimo na najnoviji dostupni i pamtimo ga
        data = _post("/chat/completions", payload, timeout)
    text = data["choices"][0]["message"]["content"]
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise OpenAIError(f"Model nije vratio ispravan JSON: {e}") from e


def web_json(system: str, user: str, model: str | None = None, timeout: float = 300) -> dict:
    """Kao chat_json, ali model smije pretraživati internet (za provjeru činjenica)."""
    data = _post("/responses", {"model": model or config.settings()["text_model"], "instructions": system, "input": user,
                                "tools": [{"type": "web_search"}]}, timeout)
    text = "".join(c.get("text", "") for o in data.get("output", []) if o.get("type") == "message" for c in o.get("content", []))
    a, b = text.find("{"), text.rfind("}")
    try:
        return json.loads(text[a:b + 1])
    except json.JSONDecodeError as e:
        raise OpenAIError(f"Provjera činjenica nije vratila ispravan JSON: {e}") from e


def speech(model: str, voice: str, system: str, user: str, timeout: float = 180) -> dict:
    """Glas s glumom (gpt-audio preko chat/completions). Vraća {"wav": bajtovi, "transcript": šta je stvarno rečeno}."""
    data = _post("/chat/completions", {"model": model, "modalities": ["text", "audio"], "audio": {"voice": voice, "format": "wav"},
                                       "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}, timeout)
    a = (data["choices"][0]["message"].get("audio") or {})
    return {"wav": base64.b64decode(a.get("data") or ""), "transcript": a.get("transcript") or ""}


def image(prompt: str, out_path: str, size: str = "1024x1536") -> str:
    s = config.settings()
    payload = {"model": s["image_model"], "prompt": prompt, "size": size, "quality": s["image_quality"], "n": 1}
    try:
        data = _post("/images/generations", payload, timeout=240)
    except OpenAIError as e:
        if not _model_gone(e):
            raise
        payload["model"] = _switch("image")
        data = _post("/images/generations", payload, timeout=240)
    item = data["data"][0]
    if item.get("b64_json"):
        raw = base64.b64decode(item["b64_json"])
    else:
        raw = httpx.get(item["url"], timeout=120).content
    with open(out_path, "wb") as f:
        f.write(raw)
    return out_path
