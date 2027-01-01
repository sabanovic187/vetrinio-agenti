"""Pisac: od profila kanala i (opcionalne) teme pravi scenarij, opise scena i YouTube tekst."""
from __future__ import annotations

import json
import re

from . import openai_api

SYSTEM = """You are the head writer of a faceless YouTube Shorts channel.
You write tight, gripping scripts that keep viewers watching to the last second, and precise image prompts
for an illustrator. You always follow the channel profile rules exactly. You answer with JSON only."""

SCHEMA_HINT = """Return JSON with exactly these keys:
{
  "topic": "short name of the story concept",
  "title_card": "the on-screen question/hook shown in the first seconds (also read by the narrator)",
  "lines": [
    {"caption": "sentence as shown in subtitles (digits allowed, e.g. 3:12)",
     "say": "the same sentence written for text-to-speech: numbers as words (three twelve), commas for
             short pauses, '...' for dramatic pauses",
     "scene": 1,
     "pause": 0.35}
  ],
  "scenes": [{"prompt": "image prompt"}],
  "youtube": {"title": "max 70 chars, no clickbait lies", "description": "2 short sentences", "tags": ["..."]},
  "sources": ["only for true stories: fact + source"]
}
Rules for lines: 10-16 lines. Each line is one or two short sentences. "scene" is an index into "scenes"
(0-based). Scene 0 is the title card background and is used only by the title_card, so lines start at scene 1
and move forward through the scenes in order (several consecutive lines may share a scene).
"pause" is the silence after the line in seconds (0.2-0.8); the final line has pause 0.
Rules for scenes: exactly N scenes (N given below). Each prompt describes ONE concrete image: subject,
setting, camera angle, lighting. Repeat the key visual details (same house, same room, same character look)
in every prompt so the images stay consistent. Append the channel image style to every prompt.
Never include text, letters, logos or real people in images."""


def _profile_text(p: dict) -> str:
    rules = "\n".join(f"- {r}" for r in p.get("story_rules", []))
    return (f"CHANNEL: {p.get('name')}\nLANGUAGE: {p.get('language', 'en')}\nFORMAT:\n{p.get('format', '')}\n"
            f"TITLE CARD:\n{p.get('title_card', '')}\nSTORY RULES:\n{rules}\n"
            f"IMAGE STYLE (append to every prompt):\n{p.get('image_style', '').strip()}\n")


def write(profile: dict, recent_topics: list[str], topic: str | None = None) -> dict:
    n = int(profile.get("scenes", 7))
    avoid = "\n".join(f"- {t}" for t in recent_topics[-40:]) or "- (none yet)"
    ask = (f"Write the script for ONE new Short about: {topic}." if topic else
           "Pick a fresh story concept for the next Short. Ideas the channel likes (use as inspiration, "
           f"do not repeat exactly): {', '.join(profile.get('topics_seed', []))}.")
    user = (f"{_profile_text(profile)}\nN (number of scenes) = {n}\n\nALREADY USED - do not repeat these concepts:\n"
            f"{avoid}\n\n{ask}\n\n{SCHEMA_HINT}")
    data = openai_api.chat_json(SYSTEM, user)
    return validate(data, n)


def validate(data: dict, n: int) -> dict:
    for k in ("title_card", "lines", "scenes", "youtube"):
        if k not in data:
            raise ValueError(f"Scenarij nema polje '{k}'")
    scenes = [s["prompt"] if isinstance(s, dict) else str(s) for s in data["scenes"]][:n]
    if len(scenes) < 3:
        raise ValueError("Premalo scena u scenariju")
    lines = []
    for ln in data["lines"]:
        cap = str(ln.get("caption", "")).strip()
        if not cap:
            continue
        say = str(ln.get("say") or cap).strip()
        sc = int(ln.get("scene", 1))
        sc = min(max(sc, 1), len(scenes) - 1)
        if lines and sc < lines[-1]["scene"]:  # scene idu samo naprijed
            sc = lines[-1]["scene"]
        pause = float(ln.get("pause", 0.35))
        lines.append({"caption": cap, "say": say, "scene": sc, "pause": min(max(pause, 0.0), 1.0)})
    if len(lines) < 5:
        raise ValueError("Premalo rečenica u scenariju")
    lines[-1]["pause"] = 0.0
    words = sum(len(re.findall(r"\w+", l["caption"])) for l in lines)
    yt = data.get("youtube") or {}
    return {
        "topic": str(data.get("topic") or "")[:120],
        "title_card": str(data["title_card"]).strip(),
        "lines": lines,
        "scenes": scenes,
        "youtube": {"title": str(yt.get("title", ""))[:100], "description": str(yt.get("description", "")),
                    "tags": [str(t) for t in (yt.get("tags") or [])][:15]},
        "sources": [str(s) for s in (data.get("sources") or [])],
        "word_count": words,
    }


def as_json(script: dict) -> str:
    return json.dumps(script, ensure_ascii=False)
