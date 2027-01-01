"""Crtanje videa od slika: pokret kamere, reflektor, zrno, titl po riječi. Pokreće se kao poseban proces.
python engine.py part ep.json od do out.mp4 | still ep.json out.jpg t | sheet ep.json out.jpg t1 t2 ..."""
import json, math, os, subprocess, sys
import numpy as np, skia
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "chuck"))
from draw import F, captions, chunks2

W, H, FPS = 1080, 1920, 30
ease = lambda x: (lambda y: y * y * (3 - 2 * y))(min(1., max(0., x)))
# (zum od, zum do, pomak x od, do, pomak y od, do) u dijelovima slike
MOVES = {"push": (1.04, 1.2, 0, 0, 0, 0), "pull": (1.24, 1.05, 0, 0, 0, 0), "left": (1.16, 1.18, .06, -.06, 0, 0),
         "right": (1.16, 1.18, -.06, .06, 0, 0), "up": (1.16, 1.16, 0, 0, .06, -.06), "down": (1.16, 1.16, 0, 0, -.06, .06),
         "hold": (1.05, 1.07, 0, 0, 0, 0), "crash": (1.05, 1.4, 0, 0, -.02, -.05), "shake": (1.1, 1.18, 0, 0, 0, 0)}


def load(p):
    ep = json.load(open(p, encoding="utf8"))
    ep["_ch"] = [c for c in chunks2(ep["words"])]
    ep["_im"] = {}
    rng = np.random.default_rng(3)
    ep["_grain"] = []
    for _ in range(5):
        g = np.zeros((480, 270, 4), np.uint8)
        n = rng.normal(0, 1, (480, 270))
        a = np.clip(np.abs(n) * 15, 0, 48).astype(np.uint8)
        g[..., 3] = a
        g[..., :3] = np.where(n > 0, a, 0)[..., None]
        ep["_grain"].append(skia.Image.fromarray(g, colorType=skia.kRGBA_8888_ColorType))
    return ep


def img(ep, path):
    if path not in ep["_im"]:
        if len(ep["_im"]) > 2:
            ep["_im"].clear()
        ep["_im"][path] = skia.Image.open(path)
    return ep["_im"][path]


def card(c, t, text, until):
    k = ease(t / .18) * (1 - ease((t - until + .2) / .2))
    if k <= 0:
        return
    f = skia.Font(F, 66)
    rows, cur = [], ""
    for w in text.split():
        if cur and f.measureText(cur + " " + w) > 820:
            rows.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    rows.append(cur)
    c.save(); c.translate(540, 430); c.scale(.9 + .1 * k, .9 + .1 * k); c.translate(-540, -430)
    for i, r in enumerate(rows):
        w = f.measureText(r); y = 430 + (i - len(rows) / 2) * 92
        c.drawRoundRect(skia.Rect.MakeXYWH(540 - w / 2 - 30, y, w + 60, 98), 22, 22, skia.Paint(Color=skia.ColorSetARGB(int(255 * k), 250, 248, 242), AntiAlias=True))
    for i, r in enumerate(rows):
        w = f.measureText(r); y = 430 + (i - len(rows) / 2) * 92
        c.drawString(r, 540 - w / 2, y + 72, f, skia.Paint(Color=skia.ColorSetARGB(int(255 * k), 18, 16, 22), AntiAlias=True))
    c.restore()


def frame(c, ep, t):
    s = next((x for x in ep["shots"] if x["t0"] <= t < x["t1"]), ep["shots"][-1])
    u, L = t - s["t0"], max(.3, s["t1"] - s["t0"])
    p = min(1., u / L)
    z0, z1, x0, x1, y0, y1 = MOVES[s["move"]]
    k = ease(u / .28) * .8 + .2 * p if s["move"] == "crash" else .25 * ease(p) + .75 * p
    z = z0 + (z1 - z0) * k
    dx = (x0 + (x1 - x0) * k) * W + 5 * math.sin(t * .9) + 3 * math.sin(t * 2.3)
    dy = (y0 + (y1 - y0) * k) * H + 5 * math.cos(t * 1.1)
    if s["move"] == "shake" or (s["move"] == "crash" and u < .4):
        a = 9 if s["move"] == "shake" else 16 * (1 - u / .4)
        dx += a * math.sin(t * 61); dy += a * math.cos(t * 53)
    im = img(ep, s["img"])
    b = max(W / im.width(), H / im.height()) * z
    mx, my = max(0, im.width() * b / 2 - W / 2 - 1), max(0, im.height() * b / 2 - H / 2 - 1)
    dx, dy = max(-mx, min(mx, dx)), max(-my, min(my, dy))
    c.clear(skia.ColorBLACK)
    c.save(); c.translate(W / 2 + dx, H / 2 + dy); c.scale(b, b)
    flick = 1 + .025 * math.sin(t * 7.3) * math.sin(t * 2.1)
    if s["light"] == "flicker":
        flick -= .55 * (math.sin(t * 31) * math.sin(t * 13.7) > .45)
    lift = s.get("lift", 1.) * flick
    cf = skia.ColorFilters.Matrix([lift, 0, 0, 0, 0, 0, lift, 0, 0, 0, 0, 0, lift, 0, 0, 0, 0, 0, 1, 0])
    c.drawImage(im, -im.width() / 2, -im.height() / 2, skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear), skia.Paint(ColorFilter=cf))
    c.restore()
    c.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Shader=skia.GradientShader.MakeRadial((W / 2, 860), 1250, [0x00000000, 0x00000000, 0x99000008], [0, .55, 1])))
    i = int(t * 12)
    c.save(); c.scale(4, 4); c.drawImage(ep["_grain"][i % 5], 0, 0); c.restore()
    if s["light"] == "static":
        rng = np.random.default_rng(int(t * 30))
        for _ in range(26):
            y = rng.integers(0, H); h = int(rng.integers(2, 26))
            c.drawRect(skia.Rect.MakeXYWH(0, float(y), W, h), skia.Paint(Color=skia.ColorSetARGB(int(rng.integers(14, 70)), 210, 235, 230)))
    if u < .07 and s["t0"] > 0 and s["move"] == "crash":
        c.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Color=skia.ColorSetARGB(int(190 * (1 - u / .07)), 255, 255, 255)))
    if t < ep["card_end"]:
        card(c, t, ep["card"], ep["card_end"])
    else:
        captions(c, t, ep["_ch"])
    left = ep["dur"] - t
    if left < .25:
        c.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Color=skia.ColorSetARGB(int(255 * (1 - left / .25)), 0, 0, 0)))


def main():
    mode, ep = sys.argv[1], load(sys.argv[2])
    sf = skia.Surface(W, H)
    if mode == "part":
        a, b, out = int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                               "-preset", "veryfast", "-crf", "21", "-maxrate", "9M", "-bufsize", "18M", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
        for f in range(a, b):
            frame(sf.getCanvas(), ep, f / FPS)
            ff.stdin.write(sf.toarray(colorType=skia.kRGBA_8888_ColorType).tobytes())
        ff.stdin.close()
        sys.exit(ff.wait())
    ts = [float(x) for x in sys.argv[4:]]
    from PIL import Image
    shots = []
    for t in ts:
        frame(sf.getCanvas(), ep, t)
        shots.append(Image.fromarray(sf.toarray(colorType=skia.kRGBA_8888_ColorType)).convert("RGB"))
    if mode == "still":
        shots[0].save(sys.argv[3], quality=90)
    else:
        n = 6
        o = Image.new("RGB", (n * 270, (len(shots) + n - 1) // n * 480))
        for i, x in enumerate(shots):
            o.paste(x.resize((270, 480)), (i % n * 270, i // n * 480))
        o.save(sys.argv[3], quality=88)


if __name__ == "__main__":
    main()
