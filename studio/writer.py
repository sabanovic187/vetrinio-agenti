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
     "pause": 0.35,
     "number": "optional short number shown big on screen for this line, e.g. '9.8 m/s²', '-270°C', '3'; else empty"}
  ],
  "scenes": [{"prompt": "image prompt"}],
  "youtube": {"title": "max 70 chars, no clickbait lies", "description": "2 short sentences", "tags": ["..."]},
  "sources": ["only for true stories: fact + source"]
}
Lines contain ONLY the words the narrator says out loud: never stage directions, camera or editing words
("cut", "cuts away", "scene", "zoom", "[laughs]"), never labels like "Stage 1:". Rules for lines: {LINES} lines, {WORDS} words in total (captions). Each line is one or two short sentences. "scene" is an index into "scenes"
(0-based). Scene 0 is the title card background and is used only by the title_card, so lines start at scene 1
and move forward through the scenes in order (several consecutive lines may share a scene).
"pause" is the silence after the line in seconds (0.2-0.8); the final line has pause 0.
Rules for scenes: exactly N scenes (N given below). Each prompt describes ONE concrete image: subject,
setting, camera angle, lighting. Repeat the key visual details (same house, same room, same character look)
in every prompt so the images stay consistent. Append the channel image style to every prompt.
Never include text, letters, logos or real people in images."""


def _profile_text(p: dict) -> str:
    rules = "\n".join(f"- {r}" for r in p.get("story_rules", []))
    if p.get("characters"):
        rules += ("\n- RECURRING CHARACTERS (describe them exactly like this in EVERY image prompt where they appear):\n"
                  + str(p["characters"]).strip())
    if p.get("channel_sign"):
        rules += (f"\n- In exactly ONE scene (not scene 0) hide the channel name as readable text on an object in the "
                  f"background (billboard, T-shirt, truck, poster). Write it in that prompt as: a sign that reads "
                  f"\"{p['channel_sign']}\". No other text in any image.")
    return (f"CHANNEL: {p.get('name')}\nLANGUAGE: {p.get('language', 'en')}\nFORMAT:\n{p.get('format', '')}\n"
            f"TITLE CARD:\n{p.get('title_card', '')}\nSTORY RULES:\n{rules}\n"
            f"IMAGE STYLE (append to every prompt):\n{p.get('image_style', '').strip()}\n")


def write(profile: dict, recent_topics: list[str], topic: str | None = None) -> dict:
    n = int(profile.get("scenes", 7))
    avoid = "\n".join(f"- {t}" for t in recent_topics[-40:]) or "- (none yet)"
    ask = (f"Write the script for ONE new Short about: {topic}." if topic else
           "Pick a fresh story concept for the next Short. Ideas the channel likes (use as inspiration, "
           f"do not repeat exactly): {', '.join(profile.get('topics_seed', []))}.")
    ln = profile.get("length") or {}
    w, l = ln.get("words", [105, 135]), ln.get("lines", [10, 16])
    hint = SCHEMA_HINT.replace("{LINES}", f"{l[0]}-{l[1]}").replace("{WORDS}", f"{w[0]}-{w[1]}")
    user = (f"{_profile_text(profile)}\nN (number of scenes) = {n}\n\nALREADY USED on this studio's channels - "
            f"do not repeat these concepts:\n{avoid}\n\n{ask}\n\n{hint}")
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
        num = str(ln.get("number") or "").strip()[:14]
        lines.append({"caption": cap, "say": say, "scene": sc, "pause": min(max(pause, 0.0), 1.0), "number": num})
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


PROFILE_SYSTEM = """You design faceless YouTube Shorts channels that are produced automatically:
an AI writes the script, an image model draws 6-8 illustrations, a text-to-speech voice narrates, captions are burned in.
Given the owner's idea, you write the channel profile the pipeline will follow. Answer with JSON only."""

VOICES_HELP = ("af_heart (warm female, US), af_bella (bright female, US), af_nicole (soft whisper, US), "
               "af_sarah (calm female, US), bf_emma (calm female, UK), bf_isabella (female, UK), "
               "am_michael (deep male, US), am_adam (male, US), bm_george (deep male, UK), bm_lewis (male, UK)")


def generate_profile(idea: str, language: str = "en") -> dict:
    user = f"""Channel idea from the owner (may be written in Bosnian; the channel itself is in language '{language}'):
\"\"\"{idea.strip()[:2000]}\"\"\"

Return JSON with exactly these keys:
{{
  "name": "short catchy channel name",
  "language": "{language}",
  "format": "3-5 sentences: what one Short looks like, length 40-55 s, structure, narrator, ending",
  "title_card": "how to write the on-screen hook shown in the first 2 seconds, with 1-2 example patterns",
  "story_rules": ["6-9 concrete rules for the writer, including: originality (never copy existing posts, films or
                   creators), word count 105-135, no real private people, platform-safe content, no call to action
                   inside the story, and for factual channels: only verifiable facts with sources"],
  "voice": "one of: {VOICES_HELP}",
  "voice_speed": 0.9,
  "scenes": 7,
  "image_style": "one paragraph: consistent illustration style for ALL images (medium, colors, lighting, mood),
                  ending with: vertical composition, no text, no letters, no watermark",
  "sound": {{"ambience": "drone | soft | none", "static_on_keywords": []}},
  "youtube": {{"description_footer": "one line + 3-5 hashtags incl. #shorts", "made_for_kids": false}},
  "topics_seed": ["10 specific starting topics"]
}}
Only use "drone" ambience and static keywords for horror/mystery channels."""
    p = openai_api.chat_json(PROFILE_SYSTEM, user)
    need = ("format", "image_style", "story_rules")
    if not all(p.get(k) for k in need):
        raise ValueError("AI nije vratio potpun profil, probaj ponovo")
    p["voice"] = str(p.get("voice", "af_heart")).split()[0].strip(",")
    from .voice import VOICES
    if p["voice"] not in VOICES:
        p["voice"] = "af_heart"
    p["scenes"] = min(max(int(p.get("scenes", 7)), 5), 9)
    p["voice_speed"] = min(max(float(p.get("voice_speed", 0.9)), 0.75), 1.15)
    p["idea"] = idea.strip()[:2000]
    return p
