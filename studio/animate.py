"""Chuck Goes First: 2D animacija iz koda (kao video s drugovog računara).
AI napiše 'scenarij animacije' (JSON), engine.js ga iscrta u headless Chromeu, zvuk se pravi kodom."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import numpy as np

from . import openai_api

HERE = Path(__file__).resolve().parent / "anim"
GY = 1500
SCENES = ("street", "space", "ocean", "park")
POSES = ("idle", "talk", "grin", "shocked", "scared", "jump", "float", "flail", "freeze", "lookdown", "run", "wave", "proud", "dizzy")
DOG_POSES = ("sit", "run", "float", "scared")
FX = ("boing", "whoosh", "freeze", "gulp", "tick", "pop", "splash")

GUIDE = """You direct one episode of the animated YouTube Short "Chuck Goes First" (vertical 1080x1920, 30-40 s).
Chuck (spiky dark hair, orange hoodie, coffee cup) and his dachshund are drawn by a code engine. You write the script
AND the animation directions as JSON. The engine only understands what is listed here.

STYLE OF THE SCRIPT (very important):
- Line 0 is the what-if question itself (it is also the on-screen title). No intro.
- Then 5-9 SHORT lines (3-9 words each), simple words, like talking to a friend. Second person or "Chuck ...".
- Build tension with a countdown or steps, one surprising real science fact with a number, and a punchline.
- The last line is the punchline: the moment right BEFORE the disaster (cut before impact). No injuries shown.
- Science must be true. Put facts + sources in "sources".
- Never stage directions in lines (no "cut", "scene", "Stage 1:").

TIME EXPRESSIONS (times depend on the voice, so never use seconds): "L3.start", "L3.end", "L3.mid",
optionally +/- seconds: "L3.end+0.2", "L0.mid-0.1". "END" = end of video (about 1.5 s after the last line).

SCENES (pick one): "street" (Chuck on a sidewalk, tall apartment building on the right, 6 floors, each floor 520 px
high, neighbors in windows), "space" (starfield, big planet surface at the bottom; scene_options.planet: earth|moon|
mars|jupiter|sun; optional scene_options.far: a second planet in the sky), "ocean" (water surface at h=0, boat on the right
at x=700, h<0 is underwater with bubbles), "park" (grass, tree on the right, bench on the left).
Keep Chuck and the dog both visible and apart (at least 250 px between them). Only use a scene where the situation
is physically possible (gas giants like Jupiter have no surface: use a flying/falling story instead).
Aim for 20-35 seconds: 6-10 lines in total.
Coordinates: x from 120 (left) to 960 (right). h = height in pixels above the ground/water surface (0 = standing,
520 = one floor up in street, negative = underwater in ocean). The camera follows Chuck automatically.

CHUCK POSES: idle, talk, grin, shocked, scared, jump, float (bobbing), flail (waving arms in the air), freeze (stuck,
looking down), lookdown, run, wave, proud, dizzy.   DOG POSES: sit, run, float, scared.
Each keyframe: {"t": "<time>", "x": number, "h": number, "pose": "...", "rot": degrees (optional), "flip": true/false
(optional, faces left)}. Movement between keyframes is smooth. Add a keyframe whenever the pose or position changes.

EXTRAS:
- "gravity": {"off": "<time>", "on": "<time>"} coffee floats out of the cup while gravity is off (street/park only).
- "countdown": {"from": 5, "start": "<time>", "end": "<time>"} big numbers counting down to 0 (0 is red).
- "numbers": [{"t0": "<time>", "t1": "<time>", "text": "9.8 m/s²"}] big on-screen number for a fact (max 10 chars).
- "fx": [{"t": "<time>", "type": "boing|whoosh|freeze|gulp|tick|pop|splash"}] sound effects (3-6 per episode).
- "shake": [{"t0": "<time>", "t1": "<time>"}] camera shake.   "flash": [{"t0": "<time>", "t1": "<time>"}] white flash.
- "music_stop": "<time>" music stops suddenly (comic moment).
- "cup": false if Chuck should not hold his coffee.

Return JSON:
{"topic": "...", "title_card": "<line 0 text>",
 "lines": [{"caption": "text shown (digits ok)", "say": "text for the voice (numbers as words, '...' = pause)", "pause": 0.3}],
 "scene": "...", "scene_options": {...},
 "chuck": [keyframes], "dog": [keyframes],
 "gravity": {...} (optional), "countdown": {...} (optional), "numbers": [...], "fx": [...], "shake": [...], "flash": [...],
 "music_stop": "..." (optional), "cup": true,
 "youtube": {"title": "the question, max 70 chars", "description": "2 short sentences", "tags": ["..."]},
 "sources": ["fact - source"]}
lines[0].caption must equal title_card."""

EXAMPLE = {
    "topic": "gravity off for 5 seconds", "title_card": "What if gravity switched off for five seconds?",
    "lines": [
        {"caption": "What if gravity switched off for five seconds?", "say": "What if gravity switched off... for five seconds?", "pause": 0.35},
        {"caption": "Whatever you do, don't jump!", "say": "Whatever you do... don't jump!", "pause": 0.25},
        {"caption": "Chuck jumps.", "say": "Chuck jumps.", "pause": 0.45},
        {"caption": "Five seconds later, he's four floors up.", "say": "Five seconds later... he's four floors up.", "pause": 0.35},
        {"caption": "And gravity comes back.", "say": "And gravity... comes back.", "pause": 0.0}],
    "scene": "street", "scene_options": {},
    "chuck": [{"t": "L0.start", "x": 330, "h": 0, "pose": "idle"}, {"t": "L0.end", "x": 330, "h": 0, "pose": "shocked"},
              {"t": "L1.end", "x": 330, "h": 0, "pose": "grin"}, {"t": "L2.start+0.1", "x": 330, "h": -10, "pose": "jump"},
              {"t": "L2.start+0.6", "x": 350, "h": 260, "pose": "flail"}, {"t": "L4.mid", "x": 380, "h": 1980, "pose": "flail"},
              {"t": "L4.mid+0.25", "x": 380, "h": 2000, "pose": "freeze"}, {"t": "END", "x": 380, "h": 2000, "pose": "freeze"}],
    "dog": [{"t": "L0.start", "x": 760, "h": -30, "pose": "sit", "flip": True}, {"t": "L0.mid", "x": 760, "h": -30, "pose": "sit", "flip": True},
            {"t": "L1.end", "x": 640, "h": 240, "pose": "float", "rot": -25, "flip": True},
            {"t": "L4.mid", "x": 220, "h": 2520, "pose": "float", "rot": -35, "flip": True},
            {"t": "END", "x": 220, "h": 2520, "pose": "scared", "rot": -35, "flip": True}],
    "gravity": {"off": "L0.mid", "on": "L4.mid"}, "countdown": {"from": 5, "start": "L0.mid", "end": "L4.mid"},
    "numbers": [], "fx": [{"t": "L2.start", "type": "whoosh"}, {"t": "L2.start+0.1", "type": "boing"},
                          {"t": "L4.mid", "type": "freeze"}, {"t": "L4.mid+0.5", "type": "gulp"}],
    "shake": [], "flash": [], "music_stop": "L4.mid", "cup": True,
    "youtube": {"title": "What if gravity switched off for 5 seconds?", "description": "Chuck jumps. Bad idea.", "tags": ["whatif", "physics"]},
    "sources": ["Objects keep their upward velocity without gravity (Newton's first law)."],
}


def _ask(profile: dict, recent: list[str], topic: str | None, error: str | None = None) -> dict:
    avoid = "\n".join(f"- {t}" for t in recent[-40:]) or "- (none)"
    rules = "\n".join(f"- {r}" for r in profile.get("story_rules", []))
    ask = f"Episode topic: {topic}" if topic else ("Pick a fresh what-if question. Ideas: " + "; ".join(profile.get("topics_seed", [])))
    user = (f"CHANNEL RULES:\n{rules}\n\nALREADY USED (do not repeat):\n{avoid}\n\n{ask}\n\n"
            f"EXAMPLE EPISODE (format reference, do not copy the topic):\n{json.dumps(EXAMPLE)}")
    if error:
        user += f"\n\nYOUR PREVIOUS ANSWER WAS REJECTED: {error}\nFix it and return the full JSON again."
    return openai_api.chat_json(GUIDE, user, model=profile.get("writer_model"))


_TIME = re.compile(r"^(?:L(\d+)\.(start|end|mid)|END)\s*([+-]\s*\d+(?:\.\d+)?)?$")


def check_time(expr, n_lines: int) -> None:
    m = _TIME.match(str(expr).strip())
    if not m:
        raise ValueError(f"Neispravan izraz vremena: {expr!r} (koristi npr. 'L2.end+0.2' ili 'END')")
    if m.group(1) is not None and int(m.group(1)) >= n_lines:
        raise ValueError(f"Vrijeme {expr!r} pokazuje na nepostojeću rečenicu (ima ih {n_lines})")


def validate(spec: dict) -> dict:
    lines = [l for l in spec.get("lines", []) if str(l.get("caption", "")).strip()]
    if len(lines) < 4:
        raise ValueError("Premalo rečenica (treba 5-10)")
    spec["lines"] = lines[:11]
    n = len(spec["lines"])
    spec["title_card"] = spec["lines"][0]["caption"]
    if spec.get("scene") not in SCENES:
        raise ValueError(f"scene mora biti jedno od {SCENES}")
    for who, poses in (("chuck", POSES), ("dog", DOG_POSES)):
        keys = spec.get(who) or []
        if len(keys) < 2:
            raise ValueError(f"{who} treba bar 2 keyframea")
        for k in keys:
            check_time(k.get("t"), n)
            if k.get("pose") not in poses:
                raise ValueError(f"{who}: nepoznata poza {k.get('pose')!r}, dozvoljeno {poses}")
            k["x"] = float(min(max(float(k.get("x", 540)), 80), 1000))
            k["h"] = float(min(max(float(k.get("h", 0)), -3000), 6000))
            if spec["scene"] != "ocean":  # kroz tlo se ne može (osim malog čučnja pred skok)
                k["h"] = max(k["h"], -30 if who == "dog" else -15)
    for key in ("gravity", "countdown"):
        if spec.get(key):
            for f in ("off", "on") if key == "gravity" else ("start", "end"):
                check_time(spec[key].get(f), n)
    for lst, fields in (("numbers", ("t0", "t1")), ("shake", ("t0", "t1")), ("flash", ("t0", "t1")), ("fx", ("t",))):
        spec[lst] = [x for x in (spec.get(lst) or []) if isinstance(x, dict)]
        for x in spec[lst]:
            for f in fields:
                check_time(x.get(f), n)
    spec["fx"] = [f for f in spec["fx"] if f.get("type") in FX][:8]
    if spec.get("music_stop"):
        check_time(spec["music_stop"], n)
    for l in spec["lines"]:
        l["say"] = str(l.get("say") or l["caption"])
        l["pause"] = min(max(float(l.get("pause", 0.3)), 0.0), 1.0)
    spec["lines"][-1]["pause"] = 0.0
    yt = spec.get("youtube") or {}
    spec["youtube"] = {"title": str(yt.get("title") or spec["title_card"])[:100],
                       "description": str(yt.get("description", "")), "tags": [str(t) for t in yt.get("tags", [])][:15]}
    spec["sources"] = [str(s) for s in spec.get("sources", [])]
    return spec


def write(profile: dict, recent: list[str], topic: str | None) -> dict:
    err = None
    for _ in range(3):
        raw = _ask(profile, recent, topic, err)
        try:
            return validate(raw)
        except (ValueError, TypeError, KeyError) as e:
            err = str(e)
    raise ValueError(f"AI nije napisao ispravnu animaciju: {err}")


# ---------------- iz scenarija u kadrove engine-a ----------------

def resolve(expr, spans: list[tuple[float, float]], end: float) -> float:
    m = _TIME.match(str(expr).strip())
    if m.group(1) is None:
        base = end
    else:
        a, b = spans[int(m.group(1))]
        base = {"start": a, "end": b, "mid": (a + b) / 2}[m.group(2)]
    off = float(m.group(3).replace(" ", "")) if m.group(3) else 0.0
    return round(min(max(base + off, 0.0), end), 3)


def captions(lines: list[dict], spans) -> list[dict]:
    out = []
    for l, (a, b) in zip(lines, spans):
        groups, cur = [], []
        for w in l["caption"].split():
            cur.append(w)
            if len(" ".join(cur)) >= 12 or w[-1] in ",.?!:;":
                groups.append(" ".join(cur))
                cur = []
        if cur:
            groups.append(" ".join(cur))
        tot = sum(len(g) + 2 for g in groups) or 1
        x = a
        for g in groups:
            d = (b - a) * (len(g) + 2) / tot
            out.append({"t0": round(x, 3), "t1": round(x + d, 3), "text": g.replace("&", "&amp;").replace("<", "")})
            x += d
    return out


def build_ep(spec: dict, spans, end: float) -> dict:
    R = lambda e: resolve(e, spans, end)  # noqa: E731

    def keys(lst, dog=False):
        out = sorted(({"t": R(k["t"]), "x": k["x"], "y": GY - k["h"] + (30 if dog else 20), "pose": k["pose"],
                       "rot": float(k.get("rot", 0)), "flip": bool(k.get("flip", False))} for k in lst), key=lambda k: k["t"])
        if out[0]["t"] > 0:
            out.insert(0, dict(out[0], t=0.0))
        return out

    ep = {"duration": end, "scene": spec["scene"], "scene_options": spec.get("scene_options") or {},
          "captionY": 1600, "cup": spec.get("cup", True) is not False,
          "actors": [{"id": "dog", "type": "dog", "track": keys(spec["dog"], True)},
                     {"id": "chuck", "type": "chuck", "track": keys(spec["chuck"])}],
          "captions": captions(spec["lines"], spans)}
    if spec["scene"] == "street":
        ep["building"] = {"x": 560, "floors": 6, "sign": True, "windows": [
            {"who": "granny"}, {"who": "cat", "float": True}, {"who": "chef"}, {"who": "kid"}, {"who": "granny"}, {"who": "cat"}]}
        ep["props"] = [{"type": "car", "x": -120, "y": GY - 10}]
    else:
        ep["sign"] = {"x": 840, "y": GY - 130}
    if spec.get("gravity"):
        ep["gravity"] = {"off": R(spec["gravity"]["off"]), "on": R(spec["gravity"]["on"])}
    nums = []
    if spec.get("countdown"):
        cd = spec["countdown"]
        start, stop, frm = R(cd["start"]), R(cd["end"]), int(cd.get("from", 5))
        frm = min(max(frm, 1), 10)
        step = max(0.2, (stop - start) / frm)
        nums += [{"t0": start + i * step, "t1": start + (i + 1) * step, "text": str(frm - i)} for i in range(frm)]
        nums.append({"t0": stop, "t1": end, "text": "0", "color": "red"})
    nums += [{"t0": R(n["t0"]), "t1": R(n["t1"]), "text": str(n.get("text", ""))[:10]} for n in spec.get("numbers", [])]
    ep["numbers"] = nums
    ep["shake"] = [{"t0": R(s["t0"]), "t1": R(s["t1"])} for s in spec.get("shake", [])]
    ep["flash"] = [{"t0": R(s["t0"]), "t1": R(s["t1"])} for s in spec.get("flash", [])]
    ep["sfx"] = [{"type": f["type"], "t": R(f["t"])} for f in spec.get("fx", [])]
    ep["sfx"] += [{"type": "tick", "t": n["t0"], "high": n.get("color") == "red"} for n in nums if spec.get("countdown")]
    if spec.get("music_stop"):
        ep["musicStop"] = R(spec["music_stop"])
    return ep


# ---------------- zvuk (muzika i efekti kodom) ----------------

def mix_audio(ep: dict, voice_wav: str, out_wav: str) -> None:
    subprocess.run(["python", str(HERE / "sfx.py"), "-"], input=json.dumps({"ep": ep, "voice": voice_wav, "out": out_wav}),
                   text=True, check=True, capture_output=True)


# ---------------- render ----------------

def render(ep: dict, audio_wav: str, out_mp4: str, thumb: str, chrome: str | None = None) -> None:
    from playwright.sync_api import sync_playwright
    fps = 30
    page = HERE.parent / "anim" / "_page.html"
    html = f"""<!doctype html><html><head><style>
@font-face {{ font-family: MontBlack; src: url('file://{HERE}/MontBlack.ttf'); }}
@font-face {{ font-family: MontEB; src: url('file://{HERE}/MontEB.ttf'); }}
@font-face {{ font-family: Archivo; src: url('file://{HERE}/ArchivoBlack.ttf'); }}
html,body {{ margin:0; background:#000; }} svg {{ display:block; }}
</style></head><body><svg id="stage" width="1080" height="1920" viewBox="0 0 1080 1920" xmlns="http://www.w3.org/2000/svg"></svg>
<script>window.EP = {json.dumps(ep)};</script><script src="file://{HERE}/engine.js"></script></body></html>"""
    tmp = Path(out_mp4).with_suffix(".html")
    tmp.write_text(html)
    n = int(ep["duration"] * fps)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "mjpeg",
                           "-i", "-", "-i", audio_wav, "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                           "-pix_fmt", "yuv420p", "-af", "loudnorm=I=-14:TP=-1.5", "-c:a", "aac", "-b:a", "160k",
                           "-shortest", "-movflags", "+faststart", out_mp4], stdin=subprocess.PIPE)
    with sync_playwright() as p:
        kw = {"executable_path": chrome} if chrome else {}
        b = p.chromium.launch(args=["--allow-file-access-from-files", "--no-sandbox"], **kw)
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        pg.goto(f"file://{tmp}")
        pg.evaluate("document.fonts.ready")
        try:
            for f in range(n):
                pg.evaluate(f"window.seek({f / fps})")
                shot = pg.screenshot(type="jpeg", quality=90)
                ff.stdin.write(shot)
                if f == int(fps * 1.0):
                    Path(thumb).write_bytes(shot)
            errs = pg.evaluate("window.__errors || []")
        finally:
            b.close()
            ff.stdin.close()
            ff.wait()
    tmp.unlink(missing_ok=True)
    if errs:
        raise RuntimeError(f"Greška u animaciji: {errs[:2]}")
    if ff.returncode != 0:
        raise RuntimeError("ffmpeg nije uspio (animacija)")
