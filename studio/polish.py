"""Dorada scenarija prije proizvodnje (iz pedrambuilds/youtube-agent-skill, MIT):
- humanizer: izbacuje tipične AI izraze iz titlova, glasa, naslova i opisa,
- naslovi: 10 prijedloga po provjerenim formulama, provjera dužine za mobitel, bira se najbolji,
- opis: pravila YouTubea (bez < >, malo hashtagova, ključne riječi na početku)."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import openai_api
from .yt import humanizer, titlecheck

FORMULAS = json.loads((Path(__file__).parent / "yt" / "titles.json").read_text(encoding="utf-8"))
SHORTS_FORMULAS = {"What Happens When X", "How X Actually Works", "The Truth About X", "X, Explained Simply",
                   "Is X Worth It?", "I Tested X So You Don't Have To", "X vs Y", "Inside X", "Why X Fails",
                   "Watch This Before You X", "The X Nobody Uses", "X Just Got Y"}


def human(text: str) -> str:
    if not text or not text.strip():
        return text
    out, _ = humanizer.clean(text if text.endswith("\n") else text + "\n")
    return out.strip()


def humanize_script(s: dict) -> dict:
    for ln in s.get("lines", []):
        for k in ("caption", "say"):
            if ln.get(k):
                ln[k] = human(ln[k])
    if s.get("lines") and s.get("title_card") is not None:
        s["title_card"] = human(s["title_card"])
    yt = s.setdefault("youtube", {})
    yt["description"] = human(yt.get("description", ""))
    return s


def _title_ok(t: str) -> tuple[bool, int]:
    ok, notes = titlecheck.check(t)
    return ok, len(notes)


def best_titles(s: dict, profile: dict) -> list[str]:
    forms = [f for f in FORMULAS if f["name"] in SHORTS_FORMULAS]
    ftxt = "\n".join(f"- {f['name']}: e.g. \"{f['example']}\"" for f in forms)
    story = " ".join(l.get("caption") or l.get("say", "") for l in s.get("lines", []))[:1500]
    user = (f"Channel: {profile.get('name')}. Short video story: {story}\n\n"
            f"Write 10 YouTube Shorts titles for it. Mix: the on-screen question itself, curiosity questions, and these "
            f"proven formulas where they fit:\n{ftxt}\n\nRules: every title must be true to the video (no promise it "
            f"doesn't keep), max 60 characters, no clickbait lies, no ALL CAPS words, no '!!'. Best first.\n"
            'Return JSON: {"titles": ["..."]}')
    data = openai_api.chat_json("You write YouTube titles that get clicked and keep their promise. JSON only.", user)
    titles = [human(str(t)).strip().strip('"') for t in data.get("titles", []) if str(t).strip()]
    good = [t for t in titles if _title_ok(t)[0]]
    good.sort(key=lambda t: (_title_ok(t)[1], len(t) > 60))  # bez napomena i kraći od 60 znakova prvi, zadržava redoslijed AI-ja
    return good[:10]


def description(s: dict, profile: dict) -> str:
    base = (s.get("youtube") or {}).get("description", "").strip()
    footer = ((profile.get("youtube") or {}).get("description_footer") or "").strip()
    text = base if (footer and footer[:30] in base) else f"{base}\n\n{footer}".strip()
    text = text.replace("<", "").replace(">", "")
    # najviše 5 hashtagova (više od 15 izgleda kao spam, preko 60 YouTube ignoriše sve)
    seen = []
    def keep(m):
        seen.append(m.group(0))
        return m.group(0) if len(seen) <= 5 else ""
    text = re.sub(r"(?<![\w#])#\w+", keep, text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()[:4900]


def polish(s: dict, profile: dict) -> dict:
    s = humanize_script(s)
    try:
        titles = best_titles(s, profile)
    except Exception:  # noqa: BLE001  naslovi nisu razlog da video padne
        titles = []
    yt = s.setdefault("youtube", {})
    if titles:
        yt["title"] = titles[0]
        yt["title_options"] = titles[1:]
    yt["title"] = (yt.get("title") or s.get("title") or s.get("title_card") or "")[:100]
    yt["description"] = description(s, profile)
    return s
