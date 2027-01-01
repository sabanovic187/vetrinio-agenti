"""Montaža: slike s laganim pokretom kamere, naslovna kartica, titlovi, zvuk. Izlaz: mp4 1080x1920."""
from __future__ import annotations

import re
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import config

W, H, FPS = 1080, 1920, 30
FB = str(config.FONTS / "MontBlack.ttf")
MOVES = [(1.00, 1.10, 0, -0.02), (1.08, 1.00, 0.03, 0), (1.00, 1.14, 0, 0.02), (1.02, 1.12, -0.02, 0),
         (1.10, 1.00, -0.02, 0.01), (1.00, 1.10, 0.02, 0.0), (1.04, 1.00, 0, 0), (1.00, 1.14, 0, 0.02)]


def _ease(x: float) -> float:
    return x * x * (3 - 2 * x)


def _prep(path: str) -> Image.Image:
    """Slika bilo koje veličine -> 1620x2880 (9:16, 1.5x) izrezom po sredini."""
    im = Image.open(path).convert("RGB")
    tw, th = 1620, 2880
    s = max(tw / im.width, th / im.height)
    im = im.resize((int(im.width * s + 0.5), int(im.height * s + 0.5)), Image.LANCZOS)
    x, y = (im.width - tw) // 2, (im.height - th) // 2
    return im.crop((x, y, x + tw, y + th))


def _wrap(text: str, font, maxw: int) -> list[str]:
    out, cur = [], ""
    for w in text.split():
        test = (cur + " " + w).strip()
        if font.getlength(test) > maxw and cur:
            out.append(cur)
            cur = w
        else:
            cur = test
    return out + [cur]


def _title_img(text: str) -> Image.Image:
    f = ImageFont.truetype(FB, 64)
    rows = _wrap(text, f, 860)
    lh = 86
    im = Image.new("RGBA", (W, lh * len(rows) + 60), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for r, row in enumerate(rows):
        tw = f.getlength(row)
        x0 = (W - tw) / 2
        d.rounded_rectangle([x0 - 26, 20 + r * lh - 8, x0 + tw + 26, 20 + r * lh + lh - 4], radius=20, fill=(255, 255, 255))
        d.text((x0, 20 + r * lh), row, font=f, fill=(0, 0, 0))
    return im


def _chunks(lines: list[dict]) -> list[tuple[float, float, str]]:
    """Titlovi po 1-3 riječi, vrijeme raspoređeno po dužini."""
    out = []
    for ln in lines:
        groups, cur = [], []
        for w in ln["caption"].split():
            cur.append(w)
            if len(" ".join(cur)) >= 11 or len(cur) == 3 or re.search(r"[.,…:;!?”\"]$", w):
                groups.append(cur)
                cur = []
        if cur:
            groups.append(cur)
        total = sum(len(" ".join(g)) + 2 for g in groups) or 1
        t, dur = ln["start"], ln["end"] - ln["start"]
        for g in groups:
            d = dur * (len(" ".join(g)) + 2) / total
            out.append((t, t + d, " ".join(g)))
            t += d
    return out


def render(scene_paths: list[str], title_card: str, lines: list[dict], voice_wav: str, out_mp4: str,
           thumb_path: str, sound: dict | None = None) -> float:
    """lines: [{caption, scene, start, end}] gdje je prva stavka naslovna kartica (scene 0)."""
    sound = sound or {}
    scenes = [_prep(p) for p in scene_paths]
    SW, SH = scenes[0].size
    total = lines[-1]["end"] + 0.15
    segs = []
    for ln in lines:
        if segs and segs[-1]["scene"] == ln["scene"]:
            segs[-1]["end"] = ln["end"]
        else:
            segs.append({"scene": ln["scene"], "start": ln["start"] if segs else 0.0, "end": ln["end"]})
    for a, b in zip(segs, segs[1:]):
        a["end"] = b["start"]
    segs[-1]["end"] = total

    title = _title_img(title_card)
    title_end = lines[0]["end"] + 0.5
    chunks = _chunks(lines[1:])
    fcap = ImageFont.truetype(FB, 92)
    cache: dict[str, Image.Image] = {}

    def cap_img(text: str) -> Image.Image:
        if text not in cache:
            t = text.upper()
            bb = fcap.getbbox(t, stroke_width=10)
            im = Image.new("RGBA", (bb[2] - bb[0] + 40, bb[3] - bb[1] + 40), (0, 0, 0, 0))
            ImageDraw.Draw(im).text((20 - bb[0], 20 - bb[1]), t, font=fcap, fill=(255, 255, 255),
                                    stroke_width=10, stroke_fill=(0, 0, 0))
            cache[text] = im
        return cache[text]

    kws = [k.lower() for k in sound.get("static_on_keywords", [])]
    glitches = [(ln["end"] - 0.7, ln["end"] + 0.15) for ln in lines[1:]
                if kws and any(k in ln["caption"].lower() for k in kws)]
    rng = np.random.default_rng(1)

    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                           "-crf", "26", "-maxrate", "6M", "-bufsize", "12M", "-pix_fmt", "yuv420p", out_mp4 + ".v.mp4"], stdin=subprocess.PIPE)
    for f in range(int(total * FPS)):
        t = f / FPS
        k = next((i for i, s in enumerate(segs) if s["start"] <= t < s["end"]), len(segs) - 1)
        s = segs[k]
        p = _ease(min(1, max(0, (t - s["start"]) / max(0.01, s["end"] - s["start"]))))
        z0, z1, dx, dy = MOVES[s["scene"] % len(MOVES)]
        z = z0 + (z1 - z0) * p
        cw, ch = SW / z, SH / z
        cx = min(max(SW / 2 + dx * SW * p, cw / 2), SW - cw / 2)
        cy = min(max(SH / 2 + dy * SH * p, ch / 2), SH - ch / 2)
        im = scenes[min(s["scene"], len(scenes) - 1)].resize((W, H), Image.BILINEAR,
                                                             box=(cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2))
        if k > 0 and t - s["start"] < 0.18:
            im = Image.blend(Image.new("RGB", (W, H)), im, (t - s["start"]) / 0.18)
        if any(a <= t < b for a, b in glitches):
            arr = np.asarray(im).astype("int16") + rng.normal(0, 55, (H, W))[..., None].astype("int16")
            if f % 3 == 0:
                y = int(rng.integers(200, H - 200))
                arr[y:y + 40] = np.roll(arr[y:y + 40], int(rng.integers(-60, 60)), axis=1)
            im = Image.fromarray(np.clip(arr, 0, 255).astype("uint8"))
        if t < title_end:
            im.paste(title, (0, 300), title)
        for a, b, text in chunks:
            if a <= t < b:
                c = cap_img(text)
                kk = min(1, (t - a) / 0.08)
                sc = 0.85 + 0.15 * kk
                cc = c.resize((int(c.width * sc), int(c.height * sc)), Image.BILINEAR) if sc < 1 else c
                im.paste(cc, ((W - cc.width) // 2, 1560 - cc.height // 2), cc)
                break
        if f == int(1.0 * FPS):
            im.save(thumb_path, quality=88)
        ff.stdin.write(im.tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError("ffmpeg (video) nije uspio")

    # zvuk: glas + ambijent + krčanje na ključnim riječima
    cr = "".join(f"+between(t,{a:.2f},{b:.2f})" for a, b in glitches) or "+0"
    amb = sound.get("ambience", "drone")
    drone_vol = {"drone": 0.55, "soft": 0.18}.get(amb, 0.0)
    filt = (f"[1:a]lowpass=f=180,volume={drone_vol}[drone];"
            f"[2:a]highpass=f=1500,volume='0{cr}':eval=frame[static];"
            f"[0:a]volume=1.6,aecho=0.8:0.5:60:0.12[v];"
            f"[v][drone][static]amix=inputs=3:normalize=0:duration=first,loudnorm=I=-15:TP=-1.5[a]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", voice_wav,
                    "-f", "lavfi", "-t", str(total), "-i", "anoisesrc=color=brown:amplitude=0.18:sample_rate=24000",
                    "-f", "lavfi", "-t", str(total), "-i", "anoisesrc=color=white:amplitude=0.12:sample_rate=24000",
                    "-i", out_mp4 + ".v.mp4", "-filter_complex", filt, "-map", "3:v", "-map", "[a]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out_mp4],
                   check=True)
    import os
    os.remove(out_mp4 + ".v.mp4")
    return total
