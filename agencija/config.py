"""Učitavanje konfiguracije, brend knjiga, uputa agenata i pravilnika."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(os.environ.get("AGENCIJA_ROOT", Path(__file__).resolve().parent.parent))


@lru_cache
def settings() -> dict:
    return yaml.safe_load((ROOT / "config" / "settings.yaml").read_text(encoding="utf-8"))


@lru_cache
def policy() -> dict:
    return yaml.safe_load((ROOT / "config" / "policy.yaml").read_text(encoding="utf-8"))


def brand(slug: str) -> dict:
    brands = settings()["brands"]
    if slug not in brands:
        raise KeyError(f"Nepoznat brend: {slug}")
    return {"slug": slug, **brands[slug]}


def brand_slugs() -> list[str]:
    return list(settings()["brands"].keys())


def brand_book(slug: str) -> str:
    return (ROOT / brand(slug)["brand_book"]).read_text(encoding="utf-8")


def prompt(agent: str) -> str:
    """Zajednička pravila + upute konkretnog agenta."""
    base = (ROOT / "prompts" / "_zajednicko.md").read_text(encoding="utf-8")
    own = (ROOT / "prompts" / f"{agent}.md").read_text(encoding="utf-8")
    return base + "\n\n" + own


KNOWLEDGE_NOTE = (
    "# Referentno znanje\n"
    "Ispod su stručni vodiči (marketing, dropshipping). Koristi ih kao znanje i provjerene okvire. "
    "Pravila: (1) naša pravila, brend knjiga i odluke vlasnika uvijek imaju prednost; (2) NE postavljaj pitanja "
    "iz dijelova 'Before Starting' / 'Information collection': odgovore nađi u brend knjigi, bilješkama i alatima; "
    "(3) ne preporučuj plaćene alate, agencije ni partnere koji se spominju u vodičima; (4) nikad ne izmišljaj "
    "recenzije, lažnu hitnost ni tvrdnje o proizvodu koje nisu u opisu proizvoda.")


def knowledge(agent: str) -> str:
    """Stručni vodiči dodijeljeni agentu u settings.yaml -> knowledge."""
    names = (settings().get("knowledge") or {}).get(agent) or []
    parts = []
    for n in names:
        f = ROOT / "knowledge" / f"{n}.md"
        if f.exists():
            parts.append(f"## Vodič: {n}\n\n" + f.read_text(encoding="utf-8"))
    return (KNOWLEDGE_NOTE + "\n\n" + "\n\n".join(parts)) if parts else ""


def rules() -> str:
    return (ROOT / "rules" / "kontrolor.md").read_text(encoding="utf-8")


def model_for(agent: str) -> str:
    m = settings()["models"]
    if agent == "director":
        return m["director"]
    if agent in {"support"}:
        return m["routine"]
    return m["specialist"]


def env(name: str, default: str | None = None) -> str | None:
    return os.environ.get(name, default)
