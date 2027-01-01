"""Podešavanja studija. Sve tajne dolaze iz okruženja (studio/.env na serveru), nikad iz koda."""
from __future__ import annotations

import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("STUDIO_DATA", "/data"))
MEDIA = DATA / "videos"
MODELS = DATA / "models"
DB_PATH = DATA / "studio.db"
FONTS = ROOT / "fonts"
PROFILES = ROOT / "profiles"


def env(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name)
    return v if v not in (None, "") else default


def settings() -> dict:
    """Modeli, limiti i javna adresa: admin ih mijenja u kancelariji (Admin → Podešavanja)."""
    from . import store
    return {k: store.get(k) for k in ("text_model", "image_model", "image_quality",
                                      "max_openai_images_per_day", "public_url")}


def profile_template(name: str) -> dict:
    return yaml.safe_load((PROFILES / f"{name}.yaml").read_text(encoding="utf-8"))


def profile_templates() -> list[str]:
    return sorted(p.stem for p in PROFILES.glob("*.yaml"))


for d in (DATA, MEDIA, MODELS):
    d.mkdir(parents=True, exist_ok=True)
