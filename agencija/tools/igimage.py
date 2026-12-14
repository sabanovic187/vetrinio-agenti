"""Instagram slika: AI lifestyle fotografija proizvoda (4:5) + Vetrinio brending traka.

Recept je isproban ručno (14.12.2026, drvena "pop-up" igračka): više pravih fotografija kao referenca,
detaljan opis svakog dijela proizvoda, svijetla skandinavska scena, premium katalog stil.
Razlike u odnosu na ručni recept:
  - traku s logom i vetrinio.com crtamo MI (pravi logo, tačan pravopis), model ne piše nikakav tekst;
  - svaka slika prolazi istu provjeru vjernosti kao scene za video; nevjerna slika se ne koristi.
Kanali: Instagram = ovakve slike; TikTok i Facebook = video (slideshow ili AI video).
"""
from __future__ import annotations

import datetime as dt
import io
import uuid

import httpx

from .. import config, db
from . import shopify, slideshow, social, video

W, H = 1080, 1350          # Instagram 4:5
BAR = 162                  # ~12 % visine
PHOTO_H = H - BAR
IG_SCENE_COST = 0.15

STYLE = ("Premium lifestyle product photography, like a high-end children's and home brand catalogue. "
         "50mm lens, shallow depth of field, true-to-life colours, no filters, no oversaturation. "
         "The product is fully visible, in sharp focus, slightly off-centre, with clear space around it; "
         "nothing of the product touches the image edges. Absolutely no text, letters, logos, watermarks, "
         "price tags or graphics anywhere in the image.")


def _prompt(product: dict, details: str, scene: str, pair: bool) -> str:
    return (
        "Use the attached photos as the exact reference for the product. Create a photorealistic, vertical 4:5 "
        "Instagram image.\n\n"
        f"PRODUCT (must match the reference photos exactly, do not redesign anything): {product.get('title')}. "
        + (f"Key details: {details} " if details else "")
        + ("It is sold as a pair: show both items exactly as in the photos. " if pair else "")
        + "Keep every shape, colour, proportion, material and the number of pieces exactly as in the photos. "
        + video.NO_INVENT + "\n\n"
        f"SCENE: {scene}\n\nSTYLE: {STYLE}")


def _fit(data: bytes) -> bytes:
    """AI sliku (bilo kojeg omjera) izreži bez razvlačenja na 1080x1188 (gornji dio 4:5 iznad trake)."""
    from PIL import Image
    im = Image.open(io.BytesIO(data)).convert("RGB")
    w, h = im.size
    target = W / PHOTO_H
    if w / h > target:
        nw = int(h * target)
        im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    else:
        nh = int(w / target)
        im = im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    im = im.resize((W, PHOTO_H), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=93)
    return out.getvalue()


def brand_bar(photo: bytes) -> bytes:
    """Fotografija gore, navy traka dolje s bijelim logom i koralnim vetrinio.com."""
    from PIL import Image, ImageDraw
    canvas = Image.new("RGB", (W, H), slideshow.NAVY)
    canvas.paste(Image.open(io.BytesIO(photo)).convert("RGB"), (0, 0))
    logo = Image.open(slideshow.ASSETS / "brand" / "vetrinio-logo-white.png").convert("RGBA")
    lw = 330
    logo = logo.resize((lw, int(logo.height * lw / logo.width)), Image.LANCZOS)
    d = ImageDraw.Draw(canvas)
    font = slideshow._font(40, "SemiBold")
    url = "vetrinio.com"
    tw = d.textlength(url, font=font)
    block_h = logo.height + 14 + 44
    top = PHOTO_H + (BAR - block_h) // 2
    canvas.paste(logo, ((W - lw) // 2, top), logo)
    d.text(((W - tw) / 2, top + logo.height + 10), url, font=font, fill=slideshow.CORAL)
    out = io.BytesIO()
    canvas.save(out, "JPEG", quality=93)
    return out.getvalue()


def _reference_urls(product: dict, original: str, limit: int = 4) -> list[str]:
    urls = [original] + [u for u in (product.get("image_urls") or []) if u != original]
    return urls[:limit]


def produce(brand: str, product_id: str, scene: str, *, client=None, http: httpx.Client | None = None,
            tries: int = 2) -> dict:
    """Jedna Instagram slika proizvoda. Trošak ~0,15 $ po pokušaju (najviše 2)."""
    video.check_budget(IG_SCENE_COST)
    product = shopify.get_product(brand, product_id)
    if not product:
        raise video.VideoError("Proizvod nije nađen.")
    pair = video.is_pair_product(product)
    c = http or httpx.Client(timeout=120, follow_redirects=True)
    video.pick_image.details = ""
    original = video.pick_image(product, client)
    details = getattr(video.pick_image, "details", "")
    refs = _reference_urls(product, original)
    prompt = _prompt(product, details, scene, pair)

    problems: list[str] = []
    for ep in video.SCENE_MODELS:
        props = video.fal_schema(ep, c)
        if not props:
            continue
        for _ in range(tries):
            video.check_budget(IG_SCENE_COST)
            video._add_spend(IG_SCENE_COST)
            args: dict = {"prompt": prompt, "num_images": 1}
            if "image_urls" in props:
                args["image_urls"] = refs
            else:
                args["image_url"] = original
            if "aspect_ratio" in props and (ar := video.pick_enum(props["aspect_ratio"], ["4:5", "3:4"])):
                args["aspect_ratio"] = ar
            res = video.fal_run(ep, {k: v for k, v in args.items() if k in props or k == "prompt"}, c)
            imgs = res.get("images") or []
            if not imgs:
                continue
            photo = _fit(c.get(imgs[0]["url"]).content)
            verdict = video.scene_check(original, photo, details, pair, client)
            if verdict.get("faithful"):
                outdir = social.MEDIA_DIR / "instagram" / dt.date.today().isoformat()
                outdir.mkdir(parents=True, exist_ok=True)
                path = outdir / f"{(product.get('handle') or 'ig')[:40]}-{uuid.uuid4().hex[:6]}.jpg"
                path.write_bytes(brand_bar(photo))
                url = social.upload_to_shopify(brand, path)
                meta = {"image_urls": [url], "image_paths": [str(path)], "original": original,
                        "product_id": product_id, "ai_generated": True, "format": "instagram_4x5",
                        "product_url": f"https://{config.brand(brand).get('public_domain')}/products/{product.get('handle')}"}
                row = db.one("INSERT INTO creatives (brand, agent, kind, language, title, body, meta) VALUES "
                             "(%s,'visual','image','en',%s,%s,%s) RETURNING id",
                             (brand, f"Instagram: {product.get('title')}", scene, meta))
                return {"creative_id": row["id"], "image_url": url, "spent_today_usd": video.spent_today()}
            problems.append("; ".join(verdict.get("problems") or ["nevjeran proizvod"]))
        break
    raise video.VideoError("Instagram slika nije prošla provjeru vjernosti: " + " | ".join(problems)[:800]
                           + ". Ne pokušavaj ponovo danas za ovaj proizvod.")
