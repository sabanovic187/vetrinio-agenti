"""Generisanje i uređivanje slika preko OpenAI Images API-ja (za Vizuelnog kreatora).

- image_generate: nova slika iz opisa
- image_edit: nova slika na osnovu PRAVE fotografije proizvoda (proizvod ostaje vjeran originalu)

Tvrdi dnevni limit po brendu dijeli brojač sa skills_runner.image_guard.
Slike se čuvaju u MEDIA_DIR/<brend>/<datum>/; OpenAI ih označava C2PA metapodacima kao AI-generisane.
"""
from __future__ import annotations

import base64
import datetime as dt
import os
import uuid
from pathlib import Path
from urllib.parse import urlparse

import httpx

API = "https://api.openai.com/v1/images"
SIZES = {"1024x1024", "1024x1536", "1536x1024", "auto"}
QUALITIES = {"low", "medium", "high", "auto"}
# Reference slike smiju doći samo iz Shopify CDN-a ili iz našeg media foldera
ALLOWED_HOSTS = ("cdn.shopify.com",)


class ImageError(RuntimeError):
    pass


def _key() -> str:
    k = os.environ.get("OPENAI_API_KEY")
    if not k:
        raise ImageError("OPENAI_API_KEY nije postavljen")
    return k


def _out_dir(media_dir: Path, brand: str | None) -> Path:
    d = media_dir / (brand or "zajednicko") / dt.date.today().isoformat()
    d.mkdir(parents=True, exist_ok=True)
    return d


def _save(body: dict, media_dir: Path, brand: str | None, fmt: str) -> list[str]:
    paths = []
    for item in body.get("data", []):
        if not item.get("b64_json"):
            continue
        p = _out_dir(media_dir, brand) / f"{uuid.uuid4().hex[:12]}.{fmt}"
        p.write_bytes(base64.b64decode(item["b64_json"]))
        paths.append(str(p))
    if not paths:
        raise ImageError("OpenAI nije vratio sliku")
    return paths


def _check(size: str, quality: str, n: int) -> None:
    if size not in SIZES:
        raise ImageError(f"Veličina mora biti jedna od {sorted(SIZES)}")
    if quality not in QUALITIES:
        raise ImageError(f"Kvalitet mora biti jedan od {sorted(QUALITIES)}")
    if not 1 <= n <= 4:
        raise ImageError("n mora biti između 1 i 4")


def generate(prompt: str, *, model: str, media_dir: Path, brand: str | None, size: str = "1024x1024",
             quality: str = "medium", n: int = 1, fmt: str = "png", client: httpx.Client | None = None) -> dict:
    _check(size, quality, n)
    c = client or httpx.Client(timeout=300)
    r = c.post(f"{API}/generations", headers={"Authorization": f"Bearer {_key()}"},
               json={"model": model, "prompt": prompt, "size": size, "quality": quality, "n": n, "output_format": fmt})
    if r.status_code >= 400:
        raise ImageError(f"OpenAI greška {r.status_code}: {r.text[:500]}")
    body = r.json()
    return {"paths": _save(body, media_dir, brand, fmt), "usage": body.get("usage"), "model": model}


def _load_reference(ref: str, media_dir: Path, client: httpx.Client) -> tuple[str, bytes]:
    if ref.startswith(("http://", "https://")):
        host = urlparse(ref).hostname or ""
        if not any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS):
            raise ImageError(f"Reference slike su dozvoljene samo sa {ALLOWED_HOSTS} ili iz media foldera")
        r = client.get(ref, follow_redirects=False)
        r.raise_for_status()
        return Path(urlparse(ref).path).name or "ref.png", r.content
    p = Path(ref).resolve()
    if media_dir.resolve() not in p.parents:
        raise ImageError("Lokalne reference moraju biti u media folderu")
    return p.name, p.read_bytes()


def edit(prompt: str, references: list[str], *, model: str, media_dir: Path, brand: str | None,
         size: str = "1024x1024", quality: str = "medium", n: int = 1, fmt: str = "png",
         client: httpx.Client | None = None) -> dict:
    _check(size, quality, n)
    if not 1 <= len(references) <= 8:
        raise ImageError("Treba 1-8 referentnih slika")
    c = client or httpx.Client(timeout=300)
    files = [("image[]", (name, data, "image/png")) for name, data in (_load_reference(r, media_dir, c) for r in references)]
    r = c.post(f"{API}/edits", headers={"Authorization": f"Bearer {_key()}"}, files=files,
               data={"model": model, "prompt": prompt, "size": size, "quality": quality, "n": str(n), "output_format": fmt})
    if r.status_code >= 400:
        raise ImageError(f"OpenAI greška {r.status_code}: {r.text[:500]}")
    body = r.json()
    return {"paths": _save(body, media_dir, brand, fmt), "usage": body.get("usage"), "model": model}
