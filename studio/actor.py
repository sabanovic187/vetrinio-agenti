"""Naracija s emocijom: režiser (AI) da uputu za svaku rečenicu, glumac (gpt-audio) je odglumi, a kod osigura pauze:
tačka = jasna stanka, zarez = kratka. Ako OpenAI glas ne radi, čita Kokoro (bez glume, ali s istim pauzama)."""
from __future__ import annotations

import difflib
import io
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import animate, config, openai_api

MODEL = "gpt-audio-1.5"
VOICES = {"man": ("cedar", "ash", "echo"), "woman": ("marin", "coral", "shimmer"), "chuck": ("ash", "verse", "echo")}
KOKORO = {"man": ("am_michael", .95), "woman": ("af_heart", .92), "chuck": ("am_puck", 1.12)}
STYLE = {
    "story": "A real person telling one friend, late at night, the scariest thing that ever happened to them. Close to the microphone, intimate, natural, "
             "never like an announcer. Normal conversational speed, never drawn out; only the two or three scariest lines are slow. It starts warm and ordinary, sometimes with a small laugh. Then doubt, then real fear in the voice, breath getting shorter. "
             "The last line is almost a whisper, slow and frozen.",
    "chuck": "A very funny, lively storyteller who loves science and explains it to a friend so that even a child understands. Fast and playful, clearly quicker than normal conversation, big changes in "
             "energy: real curiosity in questions, excitement when it goes well, mock seriousness before things go wrong, completely dry and flat on the punchline. "
             "The key number or fact is said slower and clearer than the rest.",
}
PAUSE = {",": .2, ";": .28, ":": .28, ".": .42, "!": .42, "?": .5}   # najmanja tišina poslije znaka, u sekundama
BREAK = {"story": .62, "chuck": .5}                                                         # kraj cjeline (" /" u scenariju)
MAX_SILENCE = {"story": .95, "chuck": .7}                            # duža tišina unutar snimka se skrati


def _plain(s: str) -> list[str]:
    return re.sub(r"[^a-z0-9 ]", "", s.lower().replace("-", " ").replace("’", "'").replace("'", "")).split()


def notes(lines: list[dict], kind: str, model: str = "gpt-5.5") -> list[str]:
    """Režiser: kratka glumačka uputa za svaku rečenicu."""
    try:
        v = openai_api.chat_json(
            "You are a voice director for short videos. Answer with JSON only.",
            f"PERFORMANCE STYLE: {STYLE[kind]}\n\nSCRIPT:\n" + "\n".join(f"{i}: {l['say']}" for i, l in enumerate(lines)) +
            '\n\nFor every line write one acting note of at most 16 words: the emotion, the speed or volume, and which word to stress. '
            'Neighbouring lines must not all sound the same. Return {"notes": ["note for line 0", "..."]}, exactly one per line.', model=model, timeout=240)
        out = [" ".join(str(x).split())[:160] for x in v["notes"]]
        if len(out) == len(lines):
            return out
    except Exception as e:  # noqa: BLE001
        print("režiser glasa preskočen:", e, flush=True)
    return [""] * len(lines)


def groups(lines: list[dict]) -> list[list[int]]:
    """Rečenice koje se glume u jednom dahu: do veće pauze, najviše ~40 riječi."""
    out, cur, n = [], [], 0
    for i, l in enumerate(lines):
        k = len(l["say"].split())
        if cur and n + k > 40:
            out.append(cur); cur, n = [], 0
        cur.append(i); n += k
        if l["gap"] >= .4:
            out.append(cur); cur, n = [], 0
    return out + ([cur] if cur else [])


def _act(text: str, whole: str, note: str, kind: str, voice: str):
    """Jedan snimak. Model zna promijeniti riječi, zato se prepis poredi s tekstom i po potrebi ponavlja."""
    import soundfile as sf
    system = (f"You are a professional voice actor recording a narration. You are not an assistant and you never talk to anyone.\nPERFORMANCE STYLE: {STYLE[kind]}\n"
              f"The whole story, only so that you understand the moment:\n{whole}\n\n"
              "Perform ONLY the text between <read> and </read>, word for word, once. Add no words, sounds, greetings or comments. "
              "Respect punctuation: a clear stop with falling tone at every full stop, a short breath at every comma, a real question at every question mark. "
              "Never say the acting notes aloud.")
    last = ""
    for n in range(4):
        a = openai_api.speech(MODEL, voice, system, f"ACTING NOTES:\n{note or 'follow the performance style'}\n\n<read>{text}</read>")
        last = a["transcript"]
        near = difflib.SequenceMatcher(None, _plain(last), _plain(text)).ratio()
        if near == 1 or (n == 3 and near >= .9):      # sitnica u prepisu (npr. OK / okay) ne ruši cijeli snimak
            x, sr = sf.read(io.BytesIO(a["wav"]), dtype="float32")
            x = x if x.ndim == 1 else x.mean(1)
            if .5 * len(_trim(x, sr)) / sr < len(_plain(text)) < 7 * len(x) / sr:   # šapat smije biti spor
                return x, sr
            last += " (čudna dužina snimka)"
    raise RuntimeError(f"glas nije pročitao tekst tačno: {last[:120]}")


def _takes(lines, gr, kind, who, folder) -> tuple[list, int, str]:
    import numpy as np
    whole, err = "\n".join(l["say"] for l in lines), None
    ns = notes(lines, kind)
    for voice in VOICES[who]:
        try:
            with ThreadPoolExecutor(3) as ex:
                got = list(ex.map(lambda g: _act(" ".join(lines[i]["say"] for i in g), whole, "\n".join(f"- \"{lines[i]['say']}\": {ns[i]}" for i in g if ns[i]), kind, voice), gr))
            return [np.asarray(x) for x, _ in got], got[0][1], f"{MODEL} {voice}"
        except openai_api.OpenAIError as e:
            err = e
            if "voice" not in str(e).lower():
                break
        except RuntimeError as e:      # jedna rečenica nije uspjela: probaj drugi glas istog pola
            err = e
    print("glumac ne radi, čita Kokoro:", err, flush=True)
    from . import voice as kv
    k, (v, sp) = kv._kokoro(), KOKORO[who]
    out = []
    for g in gr:
        a, sr = k.create(" ".join(lines[i]["say"] for i in g), voice=v, speed=sp, lang="en-us")
        out.append(np.asarray(a, dtype=np.float32).squeeze())
    return out, sr, f"kokoro {v} ({str(err)[:160]})"


def _trim(x, sr):
    import numpy as np
    th = max(.004, .02 * float(np.abs(x).max()))
    nz = np.where(np.abs(x) > th)[0]
    return x[max(0, nz[0] - int(.02 * sr)): nz[-1] + int(.09 * sr)] if len(nz) else x


STALL = .26     # duža tišina bez znaka usred rečenice zvuči kao zapinjanje
REAL = .11      # kraća tišina je obično dio riječi (zatvoren p, t, k), a ne pauza; tu se nikad ne siječe


def _quiet(x, sr, a, b):
    """(početak, kraj, najtiša tačka) prave pauze između sekundi a i b, ili None ako glas tu ne zastaje."""
    import numpy as np
    w = int(.01 * sr)
    i0, i1 = max(0, int(a * sr) // w), min(len(x) // w, int(b * sr) // w + 1)
    if i1 <= i0:
        return None
    e = np.sqrt((x[i0 * w:i1 * w].reshape(-1, w) ** 2).mean(1))
    low = e < max(.0015, .018 * float(np.abs(x).max()))
    best, s = (0, 0), None
    for i, q in enumerate([*low, False]):
        if q and s is None:
            s = i
        if not q and s is not None:
            best = max(best, (i - s, s)); s = None
    n, s = best
    if n * w / sr < REAL:
        return None
    k = s + n // 4 + int(e[s + n // 4:s + n - n // 4].argmin())      # sredina tišine, daleko od ruba riječi
    return (i0 + s) * w / sr, (i0 + s + n) * w / sr, (i0 + k + .5) * w / sr


def space(x, sr, words: list, want: list[float], longest: float = 1.15):
    """Namjesti tišinu poslije svake riječi koja završava znakom. words = [[riječ, start, kraj]], want = najmanja pauza (0 = ne diraj).
    Mijenja se samo tišina koja već postoji: gdje glas ne zastaje, ništa se ne ubacuje (inače se riječ presiječe)."""
    import numpy as np
    fade = int(.006 * sr)
    words = [list(w) for w in words]
    parts, out, pos, shift = [], [], 0, 0.
    for i, (w, a, b) in enumerate(words):
        out.append([w, a + shift, b + shift])
        if i + 1 == len(words):
            continue
        # Whisper zna pomjeriti granicu riječi, pa se pauza traži od sredine ove do pred kraj sljedeće riječi
        c, d = words[i + 1][1:]
        found = _quiet(x, sr, max(pos / sr, a + .4 * (b - a)), max(c + .12, d - .12 if d - c > .45 else c))
        if not found or (not want[i] and found[1] - found[0] < STALL):
            continue
        q0, q1, mid = found
        out[-1][2] = max(out[-1][1] + .05, q0 + shift + .03)
        words[i + 1][1] = min(max(c if c > q0 + .05 else q1, q1 - .03), d - .05)
        have, cut = q1 - q0, int(mid * sr)
        delta = want[i] - have if have < want[i] else min(0., (longest if want[i] else .14) - have)      # zastoj usred rečenice se skrati
        if delta > .015:
            p = x[pos:cut].copy()
            if len(p) > fade:
                p[-fade:] *= np.linspace(1, 0, fade)
            x[cut:cut + fade] *= np.linspace(0, 1, len(x[cut:cut + fade]))
            parts += [p, np.zeros(int(delta * sr), dtype=np.float32)]
            pos = cut
            shift += int(delta * sr) / sr
        elif delta < -.015:
            k, m = int(-delta * sr), int((q0 + q1) / 2 * sr)
            parts.append(x[pos:m - k // 2])
            pos = m - k // 2 + k
            shift -= k / sr
    parts.append(x[pos:])
    return np.concatenate(parts), out


def record(lines: list[dict], folder: Path, who: str, max_len: float, lead: float = .08, tail: float = 1.5) -> tuple[list, list, float, str]:
    """who: man / woman / chuck. Vraća (riječi, rečenice, dužina, koji glas)."""
    import numpy as np
    import soundfile as sf
    kind, gr = ("chuck" if who == "chuck" else "story"), groups(lines)
    takes, sr, source = _takes(lines, gr, kind, who, folder)
    if sr != 24000:          # words.py računa na 24 kHz
        from scipy.signal import resample_poly
        takes, sr = [resample_poly(x, 24000, sr).astype(np.float32) for x in takes], 24000
    takes = [_trim(x.copy(), sr) for x in takes]
    loud = [float(np.sqrt((x[np.abs(x) > .01] ** 2).mean())) if (np.abs(x) > .01).any() else .05 for x in takes]
    mid = float(np.median(loud))
    meta = []
    for n, (x, r, g) in enumerate(zip(takes, loud, gr)):
        x *= min(2., max(.5, (mid / r) ** .6))      # šapat ostaje tiši, ali se čuje
        p = folder / f"take{n:02d}.wav"
        sf.write(p, x, sr)
        meta.append([" ".join(lines[i]["say"] for i in g), str(p)])
    (folder / "w_in.json").write_text(json.dumps({"lines": meta}), encoding="utf-8")
    animate._sub([animate.HERE / "words.py", folder / "w_in.json", folder / "w_out.json", config.MODELS / "whisper"], 600)
    per = json.loads((folder / "w_out.json").read_text())
    t, words, wav = lead, [], [np.zeros(int(lead * sr), dtype=np.float32)]
    for n, (x, ws, g) in enumerate(zip(takes, per, gr)):
        own = [i for i in g for _ in lines[i]["say"].split()]
        want = [PAUSE.get(w[0].rstrip("\"'”)")[-1:], 0) for w in ws]
        want = [.6 if w[0].endswith("...") else z for w, z in zip(ws, want)]
        y, ws = space(x, sr, ws, want, MAX_SILENCE[kind])
        y = _trim(y, sr)
        words += [[w, round(t + a, 3), round(t + max(b, a + .05), 3), i] for (w, a, b), i in zip(ws, own)]
        gap = tail if n == len(gr) - 1 else (BREAK[kind] if lines[g[-1]]["gap"] >= .4 else PAUSE["."])
        wav += [y, np.zeros(int(gap * sr), dtype=np.float32)]
        t += len(y) / sr + int(gap * sr) / sr
    full = np.concatenate(wav)
    dur, out = len(full) / sr, folder / "voice.wav"
    k = min(1.2, dur / max_len)
    if k > 1.005:            # malo predugo: ubrzaj cijeli snimak, visina glasa ostaje ista
        sf.write(folder / "voice_raw.wav", full, sr)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(folder / "voice_raw.wav"), "-af", f"atempo={k:.4f}", str(out)], check=True, timeout=120)
        words = [[w, round(a / k, 3), round(b / k, 3), i] for w, a, b, i in words]
        dur = sf.info(out).duration
    else:
        sf.write(out, full, sr)
    if dur > max_len + 12:
        raise RuntimeError(f"Tekst je predug ({dur:.0f} s)")
    for f in folder.glob("take[0-9][0-9].wav"):
        f.unlink()
    spans = [[min(w[1] for w in words if w[3] == i), max(w[2] for w in words if w[3] == i)] for i in range(len(lines))]
    return words, spans, round(dur, 3), source
