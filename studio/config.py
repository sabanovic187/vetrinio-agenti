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
    """Globalna podešavanja (modeli, limiti). Mogu se mijenjati bez diranja koda."""
    base = {
        "text_model": env("STUDIO_TEXT_MODEL", "gpt-5-mini"),
        "image_model": env("STUDIO_IMAGE_MODEL", "gpt-image-1-mini"),
        "image_quality": env("STUDIO_IMAGE_QUALITY", "medium"),
        # tvrdi dnevni limit OpenAI slika za SVE kancelarije zajedno (zaštita budžeta)
        "max_openai_images_per_day": int(env("STUDIO_MAX_OPENAI_IMAGES_PER_DAY", "60")),
        "public_url": env("STUDIO_PUBLIC_URL", "http://localhost:8300"),
    }
    return base


def profile_template(name: str) -> dict:
    return yaml.safe_load((PROFILES / f"{name}.yaml").read_text(encoding="utf-8"))


def profile_templates() -> list[str]:
    return sorted(p.stem for p in PROFILES.glob("*.yaml"))


for d in (DATA, MEDIA, MODELS):
    d.mkdir(parents=True, exist_ok=True)
