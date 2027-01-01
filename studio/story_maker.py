"""Jezive priče: priča (gotova ili AI + strogi urednik) -> slike -> pregled slika -> glas -> montaža (studio/story)."""
from __future__ import annotations

import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import animate, openai_api
from .story_ideas import FX, LIGHTS, MOVES, READY, by_title, next_ready

HERE = Path(__file__).resolve().parent / "story"
MODEL, FPS, MAX_LEN, PASS = "gpt-5.5", 30, 52.0, 8.0
STYLE = ("Dark moody cartoon illustration, graphic novel look, flat cel shading, midnight blues and sickly greens with one warm accent, "
         "one strong light source so that the main subject is clearly lit and easy to read on a small phone screen, not underexposed, "
         "one clear focal point, eerie but not gory, vertical composition with the main subject in the middle and nothing important in the bottom quarter, "
         "no text, no letters, no numbers, no watermark")


def check(s: dict) -> dict:
    """Provjeri priču (gotovu ili AI) i vrati čistu kopiju. ValueError na engleskom jer ide nazad AI-ju."""
    bad, lines, shots = [], [], []
    for l in s.get("lines") or []:
        say = " ".join(str(l.get("say") or "").split())
        if say:
            lines.append({"say": say, "gap": min(1., max(.1, float(l.get("gap") or .25)))})
    words = sum(len(l["say"].split()) for l in lines)
    if not 10 <= len(lines) <= 22:
        bad.append(f"need 10-22 lines, got {len(lines)}")
    if not 85 <= words <= 145:
        bad.append(f"need 85-145 words in total, got {words}")
    for i, l in enumerate(lines):
        if len(l["say"].split()) > 24:
            bad.append(f"line {i} is too long, split it")
        if any(ch.isdigit() for ch in l["say"]):
            bad.append(f"line {i}: write numbers as words")
    if lines and not lines[0]["say"].endswith("?"):
        bad.append("line 0 must be the question on the title card")
    prev = (-1, "")
    for i, x in enumerate(s.get("shots") or []):
        try:
            at = animate.check_ref("0" if i == 0 else x.get("at"), lines, f"shot {i}")
        except ValueError as e:
            bad.append(str(e)); continue
        n = int(at.split(".")[0])
        if i and n < prev[0] or (n == prev[0] and "." not in at):
            bad.append(f"shot {i}: 'at' must be later than the shot before")
        prev = (n, at)
        tags = [str(t) for t in x.get("fx") or []]
        if x.get("move") not in MOVES:
            bad.append(f"shot {i}: move must be one of {', '.join(MOVES)}")
        wrong = [t for t in tags if t not in FX + LIGHTS + ("hush",)]
        if wrong:
            bad.append(f"shot {i}: unknown fx {wrong}")
        if len(str(x.get("prompt") or "")) < 25:
            bad.append(f"shot {i}: describe the picture")
        shots.append({"at": at, "move": x.get("move"), "fx": tags, "prompt": str(x.get("prompt") or "").strip()})
    if not 9 <= len(shots) <= 16:
        bad.append(f"need 9-16 shots, got {len(shots)}")
    for k in ("topic", "title", "look"):
        if not str(s.get(k) or "").strip():
            bad.append(f"missing {k}")
    if s.get("narrator") not in ("man", "woman"):
        bad.append('narrator must be "man" or "woman", the person who says "I" in the story and is seen in the pictures')
    if bad:
        raise ValueError("; ".join(bad))
    return {"topic": str(s["topic"])[:120], "title": str(s["title"])[:90], "narrator": s["narrator"], "look": str(s["look"]), "lines": lines, "shots": shots}


GUIDE = f"""You write one original scary story for a 45-55 second vertical video. One narrator, first person, calm voice, past tense.

What makes these stories work:
- ONE simple idea that a tired viewer understands on the first listen. Every sentence follows from the one before.
- Plain spoken English, sentences of 3-14 words. No poetic language, no vague lines like "something was wrong".
- Start normal and warm, let the narrator find a harmless explanation, then take it away.
- The twist is a concrete fact that changes what the viewer saw before. It must make sense when you think about it again.
- The last line is the scariest and shortest. Stop right there, explain nothing.
- Fiction only, original. No gore, no violence, no self-harm, no harm to children, no real people or places, no known films or creepypastas.

JSON: {{"topic": "...", "title": "video title, max 70 characters",
"narrator": "man or woman: who says I in this story. The voice and the pictures follow it",
"look": "how the people and the place look, used for every picture (hair, clothes, age, room). One sentence per person that starts with the same words you use in the prompts, like \"The wife has ...\"",
"lines": [{{"say": "sentence, numbers as words", "gap": 0.25}}],
"shots": [{{"at": "0", "move": "push", "fx": ["buzz"], "prompt": "what the picture shows"}}]}}
- line 0 is the question on the title card (8-13 words, ends with ?). 12-20 lines, 95-135 words in total. gap is silence after the line: 0.25, or 0.6 before something important.
- 11-15 shots. "at" = index of the line where the picture appears, or "4.word" to cut on a word inside line 4. A new picture every 3-5 seconds.
- Every picture is DIFFERENT: change subject, place and distance (room, face, object, view from above, corridor). Never two similar pictures in a row. The picture shows exactly what the line says, and never shows the twist too early. No readable text or numbers in pictures.
- move: {', '.join(MOVES)}. crash = sudden reveal, at most four. fx (0-2 per shot): {', '.join(FX)}; light effects {', '.join(LIGHTS)}; "hush" = music stops, for the two or three most tense moments. Use sting only for the big scares."""


def _example(e: dict) -> str:
    return json.dumps({k: e[k] for k in ("topic", "title", "narrator", "look", "lines", "shots")}, ensure_ascii=False)


def write_story(prof: dict, recent: list[str], topic: str | None) -> dict:
    """AI priča: 6 ideja -> najbolja -> tekst -> urednik koji je čuje prvi put -> ispravka."""
    model = prof.get("writer_model") or MODEL
    used = "\n".join(f"- {t}" for t in (recent + [e["topic"] for e in READY])[-80:])
    system = GUIDE + "\n\nTWO EXAMPLES OF THE QUALITY YOU MUST REACH:\n" + "\n\n".join(_example(e) for e in READY[1:3])
    ask = (f"The story is about: {topic}." if topic else
           "First invent 6 very different story ideas with their twist, then write only the one with the clearest and scariest twist.")
    user, best, note = f"ALREADY USED, do not repeat these ideas or twists:\n{used}\n\n{ask}", None, ""
    for _ in range(4):
        raw = openai_api.chat_json(system, user + note, model=model, timeout=400)
        try:
            s = check(raw)
        except (ValueError, TypeError, AttributeError) as e:
            note = f"\n\nYour last answer was rejected: {e}\nIt was: {json.dumps(raw, ensure_ascii=False)[:6000]}\nReturn the full corrected JSON."
            continue
        v = openai_api.chat_json(
            "You are a strict editor of scary short videos. You hear the story once, like a viewer on a phone. Answer with JSON only.",
            "\n".join(l["say"] for l in s["lines"]) + '\n\nReturn {"retell": "what happened, in two sentences", "twist_makes_sense": true, '
            '"confusing": ["lines that are unclear, illogical or off topic"], "boring": ["weak lines"], "score": 0-10, "fix": "what to change"}. '
            "8 = you would send it to a friend. Be honest, most stories are a 5 or 6.", model=model, timeout=300)
        score = float(v.get("score") or 0) - (0 if v.get("twist_makes_sense") else 3) - .5 * len(v.get("confusing") or [])
        if best is None or score > best[0]:
            best = (score, s)
        if score >= PASS:
            break
        note = (f"\n\nYour last story:\n{json.dumps(raw, ensure_ascii=False)[:6000]}\nThe editor gave it {score}: {json.dumps(v, ensure_ascii=False)[:2500]}"
                "\nFix it, or write a better one. Return the full JSON.")
    if not best:
        raise RuntimeError("AI nije uspio napisati ispravnu priču")
    return {**best[1], "score": best[0]}


def write(prof: dict, recent: list[str], topic: str | None = None) -> dict:
    ready = by_title(topic) if topic else next_ready(recent)
    s = {**check(ready), "score": 10, "source": "zaliha"} if ready else {**write_story(prof, recent, topic), "source": "ai"}
    yt = prof.get("youtube") or {}
    s["youtube"] = {"title": s["title"], "description": (s["lines"][0]["say"] + "\n\n" + str(yt.get("description_footer") or "")).strip(),
                    "tags": ["scary stories", "horror stories", "creepy", "animated horror", "storytime", "shorts"]}
    s["title_card"] = s["lines"][0]["say"]
    return s


SAME = {"father": "man", "husband": "man", "mother": "woman", "wife": "woman", "receptionist": "woman", "daughter": "girl", "son": "boy"}


def _look(s: dict, prompt: str) -> str:
    """Opis samo onih ljudi koji su na toj slici; inače slikar nacrta i one kojih tu ne smije biti."""
    out, here = [], prompt.lower()
    for part in re.split(r"(?<=\.)\s+", s["look"].strip()):
        m = re.match(r"(?:the|his|her|my|an?)\s+(.{2,40}?)\s+(is|are|has|have|wears?)\b(.*)", part.lower())
        who = m[1] if m else ""
        kind = re.search(r"\b(man|woman|girl|boy)\b", m[3]) if m else None
        person = bool(kind) or bool(re.search(r"\b(man|woman|girl|boy|cat|dog|people|brother|sister|friend|grandma|grandpa|neighbor|%s)\b" % "|".join(SAME), who))
        if not person:
            out.append(part); continue
        names = {who, SAME.get(who.split()[-1], "")} | ({kind[1]} if kind and not re.search("old|brother|sister|friend|neighbor", who) else set())
        names |= {"men"} if "man" in names or "brother" in who else set()
        if "crayon drawing" not in here[:40] and any(n and re.search(rf"\b{re.escape(n)}\b", here) for n in names):
            out.append(part)
    return " ".join(out)


def prompts(s: dict) -> list[str]:
    return [f"{x['prompt']}. Show only what is described here, add no other people. Reference for how things look: {_look(s, x['prompt'])} STYLE: {STYLE}" for x in s["shots"]]


def review(s: dict, paths: list[str], folder: Path, model: str | None = None) -> dict[int, str]:
    """AI gleda sve slike odjednom i vraća {broj kadra: novi opis} za one koje ne odgovaraju priči."""
    from PIL import Image, ImageDraw
    o = Image.new("RGB", (4 * 330, (len(paths) + 3) // 4 * 495))
    for i, p in enumerate(paths):
        o.paste(Image.open(p).convert("RGB").resize((330, 495)), (i % 4 * 330, i // 4 * 495))
        d = ImageDraw.Draw(o)
        d.rectangle([i % 4 * 330, i // 4 * 495, i % 4 * 330 + 44, i // 4 * 495 + 26], fill="white")
        d.text((i % 4 * 330 + 8, i // 4 * 495 + 6), str(i), fill="black")
    o.save(folder / "pictures.jpg", quality=85)
    want = "\n".join(f"{i}: {x['prompt']}  (narrator: {s['lines'][int(x['at'].split('.')[0])]['say']})" for i, x in enumerate(s["shots"]))
    v = openai_api.chat_json(
        "You check illustrations for a scary story video before it is published. Answer with JSON only.",
        f"The sheet shows numbered pictures. What each one must show:\n{want}\n\nPeople and place: {s['look']}\nThe narrator is a {narrator(s)}. When the narrator is in a picture it must be that {narrator(s)}.\n\n"
        "List only pictures with a REAL problem a viewer would notice: the important thing is missing or wrong (wrong count, wrong person, twist not visible), "
        "an extra person who should not be there, the same person looks clearly different, broken anatomy, readable gibberish text, too dark to understand, gore. Small differences are fine.\n"
        'Return {"bad": [{"n": 3, "why": "...", "prompt": "full new description of that picture that avoids the problem"}]}, at most 5, or {"bad": []}.',
        model=model or MODEL, images=[str(folder / "pictures.jpg")], timeout=300)
    out = {}
    for b in (v.get("bad") or [])[:5]:
        try:
            n = int(b["n"])
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= n < len(paths) and len(str(b.get("prompt") or "")) > 25:
            out[n] = str(b["prompt"])
    return out


def _lift(path: str) -> float:
    """Pretamna slika se malo posvijetli da se vidi na telefonu."""
    import numpy as np
    from PIL import Image
    m = float(np.asarray(Image.open(path).convert("L").resize((64, 96))).mean())
    return round(min(1.7, max(1., 62 / max(20., m))), 2)


def build_ep(s: dict, paths: list[str], words: list, spans: list, dur: float) -> dict:
    def T(ref):
        n, _, w = ref.partition(".")
        n = int(n)
        if not w:
            return 0. if n == 0 else max(0., spans[n][0] - .08)
        if w == "end":
            return spans[n][1]
        return next((x[1] for x in words if x[3] == n and animate._norm(x[0]) == animate._norm(w)), spans[n][0])
    shots = [{"t0": T(x["at"]), "img": str(p), "move": x["move"], "lift": _lift(p), "fx": x["fx"],
              "light": next((t for t in x["fx"] if t in LIGHTS), "").replace("glitch", "static")} for x, p in zip(s["shots"], paths)]
    for a, b in zip(shots, shots[1:] + [None]):
        a["t1"] = b["t0"] if b else dur
    fx = [{"t": x["t0"] + .02 + .15 * k, "name": f} for x in shots for k, f in enumerate([t for t in x["fx"] if t in FX])]
    hush = []
    for i, x in enumerate(shots):
        if "hush" in x["fx"]:
            hush.append([x["t0"], x["t1"]])
    return {"shots": shots, "fx": fx, "hush": hush, "words": [w for w in words if w[3] > 0], "dur": dur,
            "card": s["lines"][0]["say"], "card_end": max(.5, spans[1][0] - .1)}


def narrator(s: dict) -> str:
    """Glas prati priču: pripovjedač je muškarac ili žena."""
    return s["narrator"] if s.get("narrator") in ("man", "woman") else "woman"


def render(ep: dict, folder: Path, out_mp4: Path, thumb: Path) -> None:
    p = animate.save_ep(ep, folder)
    n, jobs = int(ep["dur"] * FPS), max(1, min(6, os.cpu_count() or 2))
    cuts = [n * i // jobs for i in range(jobs + 1)]
    segs = [folder / f"seg{i}.mp4" for i in range(jobs)]
    with ThreadPoolExecutor(jobs + 1) as ex:
        fs = [ex.submit(animate._sub, [HERE / "engine.py", "part", p, a, b, x], 3000) for a, b, x in zip(cuts, cuts[1:], segs)]
        fs.append(ex.submit(animate._sub, [HERE / "sound.py", p, folder / "voice.wav", folder / "mix.wav"], 600))
        for f in fs:
            f.result()
    (folder / "segs.txt").write_text("".join(f"file '{x.name}'\n" for x in segs))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(folder / "segs.txt"), "-i", str(folder / "mix.wav"),
                    "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5,aresample=48000", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_mp4)],
                   check=True, capture_output=True, timeout=600)
    animate._sub([HERE / "engine.py", "still", p, thumb, 1.0], 120)
    for x in [*segs, folder / "segs.txt"]:
        x.unlink(missing_ok=True)
