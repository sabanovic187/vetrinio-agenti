"""Jeftin video format: AI scene + prava fotografija -> uspravni slideshow (ffmpeg).

Zašto: AI video (Seedance) košta ~1,55 $ po pokušaju i plaća se i kad ga provjera odbije. Slideshow
koristi samo AI slike scena (~0,15 $ svaka, svaka prolazi istu provjeru vjernosti kao kod videa) i jednu
pravu fotografiju proizvoda, a pokret, tekst i završnu karticu pravimo sami u ffmpeg-u (besplatno).

Pravila (iz vodiča marketingskills/video i našeg slijepog testa):
  - proizvod uvijek cijeli u kadru: fotografija ide s marginom, zum najviše ~4 %, nikad u proizvod;
  - tekst nikad ne generiše AI model (ne zna pisati): udicu crtamo mi, krupno, gore, uz tamnu traku;
  - 85 % gleda bez zvuka, zato je udica napisana na ekranu;
  - na kraju kartica s logom i vetrinio.com.
"""
from __future__ import annotations

import datetime as dt
import io
import subprocess
import tempfile
import textwrap
import uuid
from pathlib import Path

import httpx

from .. import config, db
from . import shopify, social, video

W, H, FPS = 1080, 1920, 30
SLIDE_S, FADE_S, END_S = 3.0, 0.5, 1.8
ZOOM_MAX = 1.04
ASSETS = config.ROOT / "assets"
NAVY, CORAL = (27, 42, 69), (255, 107, 74)


def _font(size: int, weight: str = "Bold"):
    from PIL import ImageFont
    f = ImageFont.truetype(str(ASSETS / "fonts" / "DMSans.ttf"), size)
    try:
        f.set_variation_by_name(weight)
    except Exception:  # noqa: BLE001
        pass
    return f


def hook_overlay(text: str) -> bytes:
    """Prozirni PNG 1080x1920 s udicom gore (tamna traka, bijeli krupni tekst)."""
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    font = _font(64)
    lines = textwrap.wrap(text.strip(), width=24)[:3]
    line_h = 80
    box_h = 70 + line_h * len(lines)
    top = 300   # ispod TikTokovih gornjih kartica
    d.rounded_rectangle((60, top, W - 60, top + box_h), 28, fill=(*NAVY, 215))
    y = top + 35
    for ln in lines:
        w = d.textlength(ln, font=font)
        d.text(((W - w) / 2, y), ln, font=font, fill=(255, 255, 255, 255))
        y += line_h
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def end_card(price_text: str | None = None) -> bytes:
    """Završna kartica: navy pozadina, bijeli logo, vetrinio.com (i cijena, ako je data)."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (W, H), NAVY)
    logo = Image.open(ASSETS / "brand" / "vetrinio-logo-white.png").convert("RGBA")
    lw = 760
    logo = logo.resize((lw, int(logo.height * lw / logo.width)), Image.LANCZOS)
    img.paste(logo, ((W - lw) // 2, 700), logo)
    d = ImageDraw.Draw(img)
    y = 700 + logo.height + 90
    for text, size, color in ((price_text, 58, (255, 255, 255)), ("vetrinio.com", 52, CORAL)):
        if not text:
            continue
        f = _font(size, "SemiBold")
        w = d.textlength(text, font=f)
        d.text(((W - w) / 2, y), text, font=f, fill=color)
        y += size + 40
    out = io.BytesIO()
    img.save(out, "JPEG", quality=92)
    return out.getvalue()


def render(frames: list[bytes], hook: str, out_path: Path, price_text: str | None = None) -> Path:
    """Spoji slike (već 1080x1920) u MP4: blagi zum, pretapanje, udica na prvoj slici, završna kartica."""
    if not frames:
        raise video.VideoError("Nema slika za slideshow.")
    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        paths = []
        for i, fr in enumerate(frames + [end_card(price_text)]):
            p = tdp / f"s{i}.jpg"
            p.write_bytes(fr)
            paths.append(p)
        hook_p = tdp / "hook.png"
        hook_p.write_bytes(hook_overlay(hook))

        n = len(paths)
        durs = [SLIDE_S] * (n - 1) + [END_S]
        inputs, filters = [], []
        for i, (p, dur) in enumerate(zip(paths, durs)):
            frames_n = int((dur + FADE_S) * FPS)
            inputs += ["-loop", "1", "-t", f"{dur + FADE_S:.2f}", "-i", str(p)]
            if i < n - 1:   # blagi zum samo na slikama proizvoda; završna kartica miruje
                step = (ZOOM_MAX - 1) / max(frames_n, 1)
                filters.append(
                    f"[{i}:v]scale={W * 2}:{H * 2},zoompan=z='min(1+{step:.6f}*on,{ZOOM_MAX})':d={frames_n}"
                    f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={FPS},setsar=1,format=yuv420p[v{i}]")
            else:
                filters.append(f"[{i}:v]scale={W}:{H},fps={FPS},setsar=1,format=yuv420p[v{i}]")
        inputs += ["-loop", "1", "-i", str(hook_p)]
        # pretapanja
        last, offset = "v0", durs[0]
        for i in range(1, n):
            filters.append(f"[{last}][v{i}]xfade=transition=fade:duration={FADE_S}:offset={offset - FADE_S:.2f}[x{i}]")
            last, offset = f"x{i}", offset + durs[i] - FADE_S
        hook_end = SLIDE_S - 0.3
        filters.append(f"[{last}][{n}:v]overlay=0:0:enable='lt(t,{hook_end:.2f})',format=yuv420p[out]")
        total = sum(durs) - FADE_S * (n - 1)
        cmd = ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filters), "-map", "[out]",
               "-t", f"{total:.2f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_path)]
        subprocess.run(cmd, check=True, capture_output=True)
    return out_path


def _price_text(product: dict) -> str | None:
    """Najniža stvarna cijena varijante (bez precrtanih cijena, zbog Omnibus pravila)."""
    edges = ((product.get("variants") or {}).get("edges") or []) if isinstance(product.get("variants"), dict) else []
    prices = []
    for e in edges:
        try:
            prices.append(float(e["node"]["price"]))
        except (KeyError, TypeError, ValueError):
            pass
    if not prices:
        return None
    lo = min(prices)
    txt = f"{lo:.2f} €".replace(".", ",")
    return ("from " + txt) if len(set(prices)) > 1 else txt


def produce(brand: str, product_id: str, scenes: list[str], hook: str, *, client=None,
            http: httpx.Client | None = None) -> dict:
    """1-2 AI scene (svaka provjerena) + prava fotografija -> slideshow. Trošak ~0,15-0,60 $."""
    scenes = [s for s in (scenes or []) if s.strip()][:2] or ["on a softly lit table in a calm, tidy home"]
    video.check_budget(video.SCENE_COST)
    product = shopify.get_product(brand, product_id)
    if not product:
        raise video.VideoError("Proizvod nije nađen.")
    pair = video.is_pair_product(product)
    c = http or httpx.Client(timeout=120, follow_redirects=True)
    outdir = social.MEDIA_DIR / "video" / dt.date.today().isoformat()
    outdir.mkdir(parents=True, exist_ok=True)
    video.pick_image.details = ""
    original = video.pick_image(product, client)
    details = getattr(video.pick_image, "details", "")

    frames, scene_urls, problems = [], [], []
    for sp in scenes:
        url, probs = video.make_scene(original, sp, pair, c, outdir, brand, details, client, tries=1)
        problems += probs
        if "/original-" in url or "original-" in url.rsplit("/", 1)[-1]:
            continue    # scena nije prošla provjeru: pravu fotografiju dodajemo jednom, na kraju
        frames.append(video.crop_9x16(c.get(url).content))
        scene_urls.append(url)
    if len(frames) < 2:   # prava fotografija (cijela) samo kad nema dovoljno provjerenih scena
        frames.append(video.pad_9x16(c.get(original).content))

    path = outdir / f"{(product.get('handle') or 'slideshow')[:40]}-{uuid.uuid4().hex[:6]}-slides.mp4"
    render(frames, hook, path, _price_text(product))
    meta = {"video_paths": [str(path)], "image_urls": scene_urls, "original": original, "model": "slideshow",
            "product_id": product_id, "hook": hook, "scene_problems": problems,
            "product_url": f"https://{config.brand(brand).get('public_domain')}/products/{product.get('handle')}"}
    row = db.one("INSERT INTO creatives (brand, agent, kind, language, title, body, meta) VALUES "
                 "(%s,'visual','video','en',%s,%s,%s) RETURNING id",
                 (brand, f"Slideshow: {product.get('title')}", hook, meta))
    return {"creative_id": row["id"], "video_path": str(path), "ai_scenes": len(scene_urls),
            "scene_problems": problems, "spent_today_usd": video.spent_today()}
