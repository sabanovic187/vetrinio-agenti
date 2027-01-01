"""Chuck Goes First: režija. AI daje scenarij (chuck_writer) i kadrove kao JSON, ovaj modul ih provjerava,
snima glas, računa tačna vremena i pušta crtanje (studio/chuck/engine.py, skia) u više procesa.
AI nikad ne piše kod koji se izvršava, samo bira iz spiska (studio/chuck/vocab.json)."""
from __future__ import annotations

import copy
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent / "chuck"
V = json.loads((HERE / "vocab.json").read_text(encoding="utf-8"))
VOICE, SPEED, FPS = "am_puck", 1.18, 30
LEAD, TAIL, MAX_LEN = 0.08, 1.5, 35.9
FX = ("boing", "whoosh", "pop", "ding", "tick", "thud", "splash", "zap", "whistle", "rumble", "sparkle", "squeak", "gulp",
      "clink", "alarm", "wind", "freeze", "down")
MUSIC = ("bouncy", "sneaky", "floaty", "tense", "epic", "sad", "silence")
WEAR = ("", "helmet", "scuba", "sunglasses", "scarf")
POS = ("left", "center", "right")
EMPTY_SETS = ("lookdown", "earthview")
SHAPE_N = {"ellipse": (4, 4), "rect": (4, 5), "poly": (6, 24), "line": (4, 5), "eyes": (3, 3)}


def _norm(w: str) -> str:
    return re.sub(r"[^a-z0-9]", "", w.lower())


def check_ref(ref, lines, where: str) -> str:
    """'3' = početak 3. rečenice (od 0), '3.end' = kraj, '3.leaving' = trenutak kad se izgovara ta riječ."""
    ref = str(ref).strip()
    m = re.fullmatch(r"L?(\d+)(?:\.(.+))?", ref)
    if not m or int(m[1]) >= len(lines):
        raise ValueError(f"{where}: bad time '{ref}', use line index 0..{len(lines) - 1}, 'N.end' or 'N.word'")
    n, w = int(m[1]), m[2]
    if w and w != "end" and _norm(w) not in [_norm(x) for x in lines[n]["say"].split()]:
        raise ValueError(f"{where}: word '{w}' is not in line {n}: \"{lines[n]['say']}\"")
    return f"{n}.{w}" if w else str(n)


def order(ref: str, lines) -> float:
    n, _, w = ref.partition(".")
    ws = [_norm(x) for x in lines[int(n)]["say"].split()]
    return int(n) + (0 if not w else .99 if w == "end" else ws.index(_norm(w)) / (len(ws) + 1))


def _pick(val, allowed, where, default=None):
    if val in (None, "") and default is not None:
        return default
    if val not in allowed:
        raise ValueError(f"{where}: '{val}' does not exist. Choose one of: {', '.join(str(a) for a in allowed)}")
    return val


def _shapes(raw, where):
    if not isinstance(raw, list) or not 1 <= len(raw) <= 24:
        raise ValueError(f"{where}: shapes must be a list of 1-24 items")
    out = []
    for s in raw:
        k = _pick(s.get("s"), SHAPE_N, where + ".s")
        v = [float(x) for x in s.get("v", [])]
        lo, hi = SHAPE_N[k]
        if not lo <= len(v) <= hi or (k == "poly" and len(v) % 2) or any(abs(x) > 260 for x in v):
            raise ValueError(f"{where}: {k} needs {lo}-{hi} numbers between -200 and 200")
        out.append({"s": k, "c": _pick(s.get("c"), V["colors"], where + ".c", "dark"), "v": v})
    return out


def validate_shots(raw: dict, lines: list[dict]) -> dict:
    """Provjeri režiju; ValueError s jasnom porukom vraća se AI-ju na ispravku."""
    shots, errs = [], []
    for i, s in enumerate(raw.get("shots") or []):
        w = f"shot {i}"
        try:
            st = _pick(s.get("set"), V["sets"], w + ".set")
            ground = V["sets"][st]["ground"]
            o = {"at": "0" if i == 0 else check_ref(s.get("at"), lines, w + ".at"), "set": st,
                 "cam": _pick(s.get("cam"), V["cams"], w + ".cam", "wide"),
                 "move": _pick(s.get("move"), ("push", "pull", "hold", "crash"), w + ".move", "push"),
                 "weather": _pick(s.get("weather"), V["weather"], w + ".weather", "none"),
                 "weightless": bool(s.get("weightless")), "whip": bool(s.get("whip")), "flash": bool(s.get("flash")),
                 "shake": max(0., min(1.5, float(s.get("shake") or 0))), "chuck": None, "dog": None, "props": []}
            ch, dg = s.get("chuck"), s.get("dog")
            if st in EMPTY_SETS:
                ch = dg = None
            if ch:
                keys = []
                for k in (ch.get("keys") or [])[:5]:
                    do = _pick(k.get("do"), V["actions"], w + ".chuck.do", "stand")
                    if do in ("fall", "sink") and ground and not (do == "sink" and st == "ocean"):
                        raise ValueError(f"{w}: '{do}' needs a set without ground (clouds, gasgiant, underground, underwater, space) or use 'drop_in' to land")
                    if do in ("drop_in", "squash", "sit", "push") and not ground:
                        raise ValueError(f"{w}: '{do}' needs a set with ground, '{st}' has none")
                    keys.append({"at": check_ref(k.get("at", o["at"]), lines, w + ".chuck.at"), "do": do,
                                 "mood": _pick(k.get("mood"), V["moods"], w + ".chuck.mood", "happy")})
                if not keys:
                    raise ValueError(f"{w}: chuck needs at least one key")
                keys[0]["at"] = o["at"]
                o["chuck"] = {"pos": _pick(ch.get("pos"), POS, w + ".chuck.pos", "center"), "keys": keys,
                              "wear": _pick(ch.get("wear") or "", WEAR, w + ".chuck.wear"),
                              "hold": _pick(ch.get("hold") or "", ["", *V["props"]], w + ".chuck.hold"),
                              "cont": bool(ch.get("continue") or ch.get("cont"))}
            if dg:
                keys = [{"at": check_ref(k.get("at", o["at"]), lines, w + ".dog.at"),
                         "do": _pick(k.get("do"), V["dog"], w + ".dog.do", "follow")} for k in (dg.get("keys") or [{"do": "follow"}])[:5]]
                keys[0]["at"] = o["at"]
                pos = o["chuck"]["pos"] if o["chuck"] else "none"
                o["dog"] = {"x": {"left": 800, "center": 865, "right": 260, "none": 540}[pos], "keys": keys, "helmet": bool(dg.get("helmet"))}
                if dg.get("fix") is not None:       # ručna režija: tačno mjesto i smjer psa
                    o["dog"].update(x=max(0., min(1080., float(dg["fix"]))), fix=dg["fix"], flip=bool(dg.get("flip")))
            taken = {o["chuck"]["pos"]: "chuck"} if o["chuck"] else {}
            if dg:
                taken["left" if o["dog"]["x"] < 400 else "center" if o["dog"]["x"] < 700 else "right"] = "the dog"
            for j, q in enumerate((s.get("props") or [])[:4]):
                pw = f"{w}.props[{j}]"
                p = {"slot": _pick(q.get("slot"), V["slots"], pw + ".slot", "right"), "size": max(.4, min(2.6, float(q.get("size") or 1))),
                     "do": _pick(q.get("do"), V["moves"], pw + ".do", "still"), "at": check_ref(q.get("at", o["at"]), lines, pw + ".at"),
                     "behind": bool(q.get("behind"))}
                if q.get("shapes"):
                    p["f"], p["shapes"] = "custom", _shapes(q["shapes"], pw + ".shapes")
                else:
                    p["f"] = _pick(q.get("f"), V["props"], pw + ".f")
                if q.get("x") is not None:      # tačno mjesto (ručna režija): x 0-1080, y 0-1920, y 0 = na tlu
                    p["x"], p["y"] = max(-400., min(1500., float(q["x"]))), max(0., min(1900., float(q.get("y") or 0)))
                if q.get("front"):
                    p["front"] = True
                if "x" not in p and p["slot"] in taken and not p["behind"] and p["do"] not in ("fall", "drop", "fly_left", "fly_right", "orbit", "rise"):
                    raise ValueError(f"{pw}: slot '{p['slot']}' is already used by {taken[p['slot']]}. Use another slot, up_left/up/up_right, backdrop, or behind:true")
                if "x" not in p and p["slot"] in POS:
                    taken[p["slot"]] = p["f"]
                o["props"].append(p)
            need = {"close": "chuck", "medium": "chuck", "feet": "chuck", "dog": "dog", "prop": "props"}.get(o["cam"])
            if need and not o[need]:
                raise ValueError(f"{w}: cam '{o['cam']}' needs {need} in the shot")
            if not (o["chuck"] or o["dog"] or o["props"]) and st not in EMPTY_SETS:
                raise ValueError(f"{w}: empty shot, nothing happens")
            shots.append(o)
        except (ValueError, TypeError, AttributeError, KeyError) as e:
            errs.append(str(e))
    if errs:
        raise ValueError("; ".join(errs[:8]))
    if not 8 <= len(shots) <= 18:
        raise ValueError(f"need 9-16 shots, got {len(shots)}")
    pos = [order(s["at"], lines) for s in shots]
    if any(b <= a for a, b in zip(pos, pos[1:])):
        raise ValueError("shots must be in time order and each must start later than the previous one")
    for a, b in zip(pos, pos[1:] + [len(lines)]):
        if b - a > 2.6:
            raise ValueError(f"the shot starting at line {a:.1f} lasts more than two lines, cut it into more shots")
    for i, (a, b) in enumerate(zip(shots, shots[1:])):
        if (a["set"], a["cam"]) == (b["set"], b["cam"]) and json.dumps([a["chuck"] and a["chuck"]["keys"][-1]["do"], a["props"]]) == json.dumps([b["chuck"] and b["chuck"]["keys"][0]["do"], b["props"]]):
            raise ValueError(f"shots {i} and {i + 1} look the same, change camera, place or action")
    if len({s["cam"] for s in shots}) < 3:
        raise ValueError("use at least 3 different cameras")
    nums = []
    for n in (raw.get("numbers") or [])[:8]:
        t = str(n.get("text", "")).strip()
        if not re.search(r"\d", t) or len(t) > 10:
            raise ValueError(f"number '{t}' must contain a digit and have at most 10 characters")
        a = check_ref(n.get("at"), lines, "number.at")
        nums.append({"at": a, "until": check_ref(n.get("until") or a.split(".")[0] + ".end", lines, "number.until"), "text": t, "red": bool(n.get("red"))})
    music = [{"at": check_ref(m.get("at", 0), lines, "music.at"), "style": _pick(m.get("style"), MUSIC, "music.style")} for m in (raw.get("music") or [])[:6]]
    if not music:
        music = [{"at": "0", "style": "bouncy"}]
    music[0]["at"] = "0"
    fx = [{"at": check_ref(f.get("at"), lines, "fx.at"), "name": _pick(f.get("name"), FX, "fx.name")} for f in (raw.get("fx") or [])[:28]]
    if not any(s["set"] in ("street", "room") or any(p["f"] == "sign" for p in s["props"]) for s in shots):
        for s in shots:   # ime kanala uvijek negdje u sceni
            used = {p["slot"] for p in s["props"]} | ({s["chuck"]["pos"]} if s["chuck"] else set())
            free = [x for x in ("up_right", "up_left") if x not in used]
            if free and s["cam"] == "wide" and s["set"] not in EMPTY_SETS:
                s["props"].append({"f": "sign", "slot": free[0], "size": .8, "do": "hover", "at": s["at"], "behind": True})
                break
    return {"shots": shots, "numbers": nums, "music": music, "fx": fx}


def record(lines: list[dict], folder: Path, speed: float = SPEED, voice_name: str = VOICE,
           max_len: float = MAX_LEN) -> tuple[list, list, float]:
    """Glas am_puck + tačno vrijeme riječi. Vraća (riječi, rečenice, dužina). Nikad duže od 36 s."""
    import numpy as np
    import soundfile as sf
    from . import config, voice
    k = voice._kokoro()
    for attempt in range(3):
        parts, meta = [], []
        for i, l in enumerate(lines):
            a, sr = k.create(l["say"], voice=voice_name, speed=speed, lang="en-us")
            a = np.asarray(a, dtype=np.float32).squeeze()
            nz = np.where(np.abs(a) > .01)[0]
            if len(nz):
                a = a[max(0, nz[0] - 240): nz[-1] + 1400]
            sf.write(folder / f"l{i:02d}.wav", a, sr)
            parts.append(a)
            meta.append([l["say"], str(folder / f"l{i:02d}.wav")])
        talk, gaps = sum(len(p) for p in parts) / sr, sum(l["gap"] for l in lines[:-1])
        g = 1.0 if LEAD + talk + gaps + TAIL <= max_len else max(.55, (max_len - LEAD - TAIL - talk) / max(.1, gaps))
        total = LEAD + talk + gaps * g + TAIL
        if total <= max_len:
            break
        speed *= 1.05
    if total > max_len + 1:
        raise RuntimeError(f"Tekst je predug ({total:.0f} s)")
    (folder / "w_in.json").write_text(json.dumps({"lines": meta}), encoding="utf-8")
    _sub([HERE / "words.py", folder / "w_in.json", folder / "w_out.json", config.MODELS / "whisper"], 600)
    per = json.loads((folder / "w_out.json").read_text())
    t, words, spans, wav = LEAD, [], [], [np.zeros(int(LEAD * sr), dtype=np.float32)]
    for i, (a, ws) in enumerate(zip(parts, per)):
        words += [[w, round(t + s, 3), round(t + e, 3), i] for w, s, e in ws]
        spans.append([round(t, 3), round(t + len(a) / sr, 3)])
        gap = TAIL if i == len(parts) - 1 else lines[i]["gap"] * g
        wav += [a, np.zeros(int(gap * sr), dtype=np.float32)]
        t += len(a) / sr + gap
    full = np.concatenate(wav)
    sf.write(folder / "voice.wav", full, sr)
    for f in folder.glob("l[0-9][0-9].wav"):
        f.unlink()
    return words, spans, round(len(full) / sr, 3)


def build_ep(spec: dict, words: list, spans: list, dur: float) -> dict:
    """Vremenske oznake ('3.leaving') -> sekunde."""
    def T(ref):
        n, _, w = str(ref).partition(".")
        n = int(n)
        if not w:
            return 0. if n == 0 else max(0., spans[n][0] - .06)
        if w == "end":
            return spans[n][1]
        return next((x[1] for x in words if x[3] == n and _norm(x[0]) == _norm(w)), spans[n][0])
    d = copy.deepcopy(spec["direction"])
    shots = d["shots"]
    for s in shots:
        s["t0"] = T(s["at"])
    shots[0]["t0"] = 0.
    for a, b in zip(shots, shots[1:]):
        b["t0"] = max(b["t0"], a["t0"] + .55)
    shots = [s for s in shots if s["t0"] < dur - .4]
    prev = None
    for s, n in zip(shots, shots[1:] + [None]):
        s["t1"] = n["t0"] if n else dur
        for who in ("chuck", "dog"):
            if s[who]:
                for k in s[who]["keys"]:
                    k["t"] = max(s["t0"], min(T(k["at"]), s["t1"] - .1))
                s[who]["keys"][0]["t"] = s["t0"]
                s[who]["keys"].sort(key=lambda k: k["t"])
        c, p = s["chuck"], prev and prev["chuck"]
        if c and p and c["cont"] and p["keys"][-1]["do"] == c["keys"][0]["do"]:
            c["keys"][0]["t"] = p["keys"][-1]["t"]   # isti pokret teče preko reza
            g, h = s["dog"], prev["dog"]
            if g and h and g["keys"][0]["do"] == h["keys"][-1]["do"]:
                g["keys"][0]["t"] = h["keys"][-1]["t"]
        for q in s["props"]:
            q["t"] = max(s["t0"], min(T(q["at"]), s["t1"] - .1))
        prev = s
    nums = []
    for n in d["numbers"]:
        a = T(n["at"])
        nums.append({"t0": a, "t1": min(dur, max(a + .4, T(n["until"]) + (.25 if str(n["until"]).endswith("end") else 0))), "text": n["text"], "red": n["red"]})
    nums.sort(key=lambda n: n["t0"])
    for a, b in zip(nums, nums[1:]):
        a["t1"] = min(a["t1"], b["t0"])
    mus = sorted(({"t0": T(m["at"]), "style": m["style"]} for m in d["music"]), key=lambda m: m["t0"])
    for a, b in zip(mus, mus[1:] + [None]):
        a["t1"] = b["t0"] if b else dur - .3
    fx, last = [], -9.
    for f in sorted(({"t": T(f["at"]), "name": f["name"]} for f in d["fx"]), key=lambda f: f["t"]):
        if f["t"] - last >= .8:    # malo efekata, nikad zid zvuka
            fx.append(f)
            last = f["t"]
    return {"shots": shots, "numbers": nums, "music": [m for m in mus if m["t1"] > m["t0"]], "fx": fx, "words": words, "dur": dur}


def _sub(args, timeout):
    r = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"{Path(str(args[0])).name}: {(r.stderr or r.stdout)[-600:]}")
    return r.stdout


def save_ep(ep: dict, folder: Path) -> Path:
    p = folder / "ep.json"
    p.write_text(json.dumps(ep, ensure_ascii=False), encoding="utf-8")
    return p


def sheet(ep: dict, folder: Path) -> Path:
    """Po dvije sličice iz svakog kadra (početak i kraj) za pregled prije renderovanja."""
    out = folder / "sheet.jpg"
    ts = [round(s["t0"] + (s["t1"] - s["t0"]) * k, 2) for s in ep["shots"] for k in (.35, .9)]
    _sub([HERE / "engine.py", "sheet", save_ep(ep, folder), out, *ts], 300)
    return out


def render(ep: dict, folder: Path, out_mp4: Path, thumb: Path) -> None:
    p = save_ep(ep, folder)
    n, jobs = int(ep["dur"] * FPS), max(1, min(7, os.cpu_count() or 2))
    cuts = [n * i // jobs for i in range(jobs + 1)]
    segs = [folder / f"seg{i}.mp4" for i in range(jobs)]
    with ThreadPoolExecutor(jobs + 1) as ex:
        fs = [ex.submit(_sub, [HERE / "engine.py", "part", p, a, b, s], 3000) for a, b, s in zip(cuts, cuts[1:], segs)]
        fs.append(ex.submit(_sub, [HERE / "sound.py", p, folder / "voice.wav", folder / "mix.wav"], 600))
        for f in fs:
            f.result()
    (folder / "segs.txt").write_text("".join(f"file '{s.name}'\n" for s in segs))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(folder / "segs.txt"), "-i", str(folder / "mix.wav"),
                    "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5,aresample=48000", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_mp4)],
                   check=True, capture_output=True, timeout=600)
    _sub([HERE / "engine.py", "still", p, thumb, min(1.2, ep["shots"][0]["t1"] - .1)], 120)
    for s in [*segs, folder / "segs.txt"]:
        s.unlink(missing_ok=True)
