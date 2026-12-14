"""Video proizvoda: prava fotografija -> scena 9:16 -> AI video -> provjera vjernosti -> Shopify.

Odluke iz slijepog testa (13.12.2026):
  - glavni model Seedance 2.0, rezerva Veo 3.1 Fast; Kling ne koristimo (gnječio proizvod);
  - scena se uvijek reže na tačno 9:16 PRIJE videa (razvlačenje je gnječilo proizvod);
  - nikakvi izmišljeni detalji (svjetla, dugmad, dijelovi): AI upoređuje kadrove s originalom i odbacuje;
  - proizvodi koji se prodaju u paru (obuća, naušnice, čarape, rukavice) moraju biti prikazani kao par,
    i to samo ako postoji fotografija para (ne smije se izmišljati drugi komad).
"""
from __future__ import annotations

import base64
import datetime as dt
import io
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

import httpx

from .. import config, db
from . import shopify, social

FAL = "https://queue.fal.run"
SCENE_MODELS = ["fal-ai/nano-banana-pro/edit", "fal-ai/nano-banana/edit"]
# (endpoint, USD po sekundi videa za 720p) – fal.ai cjenovnik, decembar 2026; 1080p je ~2,25x skuplje pa ga ne koristimo
VIDEO_MODELS = [("bytedance/seedance-2.0/image-to-video", 0.31), ("fal-ai/veo3.1/fast/image-to-video", 0.40)]
CLIP_SECONDS = 5
RESOLUTION = "720p"
SCENE_COST = 0.15
W, H = 1080, 1920

PAIR_WORDS = ("shoe", "boot", "heel", "sandal", "sneaker", "slipper", "loafer", "pump", "clog", "trainer",
              "earring", "sock", "glove", "mitten", "cufflink")
FRAMING = ("The whole product stays fully visible and roughly the same size in frame for the entire video. "
           "No zoom-in, no macro close-up, the camera never moves into or through the product, its lens or any "
           "opening. Gentle, slow camera movement only.")
NO_INVENT = ("Do not add, remove or change anything on the product: no added lights, glow, LEDs, screens, buttons, "
             "logos, text, straps, parts or colors that are not in the original photo. Keep its exact shape, "
             "proportions, size, color, material and every detail.")


class VideoError(RuntimeError):
    pass


# --- Budžet ---------------------------------------------------------------------

def _month_key() -> str:
    return "fal_spend:" + dt.date.today().strftime("%Y-%m")


def _day_key() -> str:
    return "fal_spend_day:" + dt.date.today().isoformat()


def spent_this_month() -> float:
    v = social.get_integration(_month_key()) or {}
    return float(v.get("usd", 0))


def spent_today() -> float:
    v = social.get_integration(_day_key()) or {}
    return float(v.get("usd", 0))


def clips_today() -> int:
    v = social.get_integration(_day_key()) or {}
    return int(v.get("clips", 0))


def _add_spend(usd: float, clip: bool = False) -> None:
    for key in (_month_key(), _day_key()):
        v = social.get_integration(key) or {"usd": 0, "clips": 0}
        v["usd"] = round(float(v.get("usd", 0)) + usd, 2)
        if clip:
            v["clips"] = int(v.get("clips", 0)) + 1
        social.save_integration(key, v)


def videos_today() -> int:
    row = db.one("SELECT count(*) AS n FROM creatives WHERE kind = 'video' AND created_at >= current_date "
                 "AND coalesce(meta->>'model', '') <> 'slideshow'")
    return int(row["n"])


def clip_cost(price_per_s: float) -> float:
    return round(price_per_s * CLIP_SECONDS, 2)


def check_budget(planned: float, *, clip: bool = False) -> None:
    """Tvrdi limiti. Broje se SVI plaćeni pokušaji (i odbijeni), ne samo uspješni videi."""
    limit = float(config.env("VIDEO_MONTHLY_USD") or 40)
    daily_usd = float(config.env("VIDEO_DAILY_USD") or 6)
    daily_videos = int(config.env("VIDEO_DAILY_MAX") or 2)
    daily_clips = int(config.env("VIDEO_DAILY_CLIPS") or 4)
    if spent_this_month() + planned > limit:
        raise VideoError(f"Mjesečni limit za AI video ({limit:.0f} $) bi bio prekoračen; potrošeno {spent_this_month():.2f} $.")
    if spent_today() + planned > daily_usd:
        raise VideoError(f"Dnevni limit za AI video ({daily_usd:.0f} $) bi bio prekoračen; danas potrošeno {spent_today():.2f} $. "
                         "Napravi foto-objavu od pravih fotografija ili video sutra.")
    if videos_today() >= daily_videos:
        raise VideoError(f"Dnevni limit ({daily_videos} videa) je dostignut. Napravi video sutra.")
    if clip and clips_today() >= daily_clips:
        raise VideoError(f"Dnevni limit pokušaja ({daily_clips}) je dostignut, uključujući odbijene videe. Probaj sutra.")


# --- fal.ai -----------------------------------------------------------------------

def _headers() -> dict:
    key = config.env("FAL_KEY")
    if not key:
        raise VideoError("FAL_KEY nije podešen.")
    return {"Authorization": f"Key {key}", "Content-Type": "application/json"}


def fal_schema(endpoint: str, c: httpx.Client) -> dict:
    r = c.get("https://fal.ai/api/openapi/queue/openapi.json", params={"endpoint_id": endpoint})
    if r.status_code != 200:
        return {}
    for name, s in r.json().get("components", {}).get("schemas", {}).items():
        if name.endswith("Input") and "properties" in s:
            return s["properties"]
    return {}


def pick_enum(prop: dict, wanted: list[str]) -> str | None:
    vals = list(prop.get("enum") or [])
    for a in prop.get("anyOf", []):
        vals += a.get("enum", [])
    for w in wanted:
        if w in vals:
            return w
    return None


def fal_run(endpoint: str, args: dict, c: httpx.Client, timeout: int = 900) -> dict:
    r = c.post(f"{FAL}/{endpoint}", json=args, headers=_headers())
    if r.status_code >= 400:
        raise VideoError(f"{endpoint}: {r.status_code} {r.text[:300]}")
    j = r.json()
    t0 = time.time()
    while time.time() - t0 < timeout:
        s = c.get(j["status_url"], headers=_headers()).json()
        if s.get("status") == "COMPLETED":
            res = c.get(j["response_url"], headers=_headers())
            if res.status_code >= 400:
                raise VideoError(f"{endpoint}: {res.status_code} {res.text[:300]}")
            return res.json()
        if s.get("status") in ("FAILED", "ERROR"):
            raise VideoError(f"{endpoint}: {s}")
        time.sleep(6)
    raise VideoError(f"{endpoint}: isteklo vrijeme")


# --- Koraci -----------------------------------------------------------------------

def is_pair_product(product: dict) -> bool:
    text = f"{product.get('productType', '')} {product.get('title', '')}".lower()
    return any(w in text for w in PAIR_WORDS)


def _vision(content: list, tool: dict, client=None) -> dict:
    import anthropic
    cl = client or anthropic.Anthropic()
    from agencija.llm_tools import call_tool
    return call_tool(cl, model=config.model_for("visual"), tool=tool, max_tokens=800,
                     messages=[{"role": "user", "content": content}])


def pick_image(product: dict, client=None) -> str:
    """Najbolja fotografija: čist prikaz proizvoda; za parove fotografija na kojoj su oba komada."""
    urls = (product.get("image_urls") or [])[:8]
    if not urls:
        raise VideoError("Proizvod nema fotografija.")
    pair = is_pair_product(product)
    content: list = [{"type": "text", "text": (
        f"Proizvod: {product.get('title')}. Izaberi fotografiju koja najjasnije i najvjernije prikazuje proizvod "
        f"(bez kolaža, tabela veličina i teksta preko slike)."
        + (" Proizvod se prodaje U PARU: izaberi fotografiju na kojoj se vide OBA komada (lijevi i desni). "
           "Ako takve nema, vrati pair_found=false." if pair else ""))}]
    for i, u in enumerate(urls):
        content += [{"type": "text", "text": f"Slika {i}:"}, {"type": "image", "source": {"type": "url", "url": u}}]
    tool = {"name": "izbor", "description": "Izbor fotografije", "input_schema": {"type": "object", "required": ["index"],
            "properties": {"index": {"type": "integer"}, "pair_found": {"type": "boolean"}, "why": {"type": "string"},
                           "details": {"type": "string", "description": (
                               "In English, max 60 words: the exact visual details of the product on the chosen photo "
                               "that an image model could get wrong and must keep unchanged: colors, materials, "
                               "opaque vs transparent parts (e.g. a lens disc filling a ring, not a hole), "
                               "number of items, small parts.")}}}}
    res = _vision(content, tool, client)
    pick_image.details = (res.get("details") or "").strip()
    if pair and not res.get("pair_found", False):
        raise VideoError("Proizvod se prodaje u paru, a nijedna fotografija ne prikazuje par. AI ne smije izmišljati "
                         "drugi komad; za ovaj proizvod napravi objavu od pravih fotografija.")
    idx = int(res.get("index", 0))
    return urls[idx if 0 <= idx < len(urls) else 0]


def inspect_images(product: dict, client=None) -> dict:
    """AI pregled fotografija proizvoda: koje su upotrebljive za objavu, a koje su bijela pozadina,
    kolaž/tekst ili prikazuju stvari kojih nema u opisu."""
    import re
    urls = (product.get("image_urls") or [])[:8]
    if not urls:
        return {"images": [], "note": "Proizvod nema fotografija."}
    desc = re.sub(r"<[^>]+>", " ", product.get("descriptionHtml") or "")
    desc = re.sub(r"\s+", " ", desc).strip()[:1500]
    content: list = [{"type": "text", "text": (
        f"Product: {product.get('title')}. Description: {desc}\n"
        "For each photo decide: white_or_plain_background (studio cut-out), collage_or_text (size charts, "
        "text, several panels), extra_items (shows items NOT included per the description, e.g. props sold "
        "separately), lifestyle (real setting), and usable_for_social (lifestyle or attractive, not a plain "
        "cut-out, no collage/text, no misleading extra items).")}]
    for i, u in enumerate(urls):
        content += [{"type": "text", "text": f"Photo {i}:"}, {"type": "image", "source": {"type": "url", "url": u}}]
    tool = {"name": "pregled", "description": "Ocjena fotografija proizvoda", "input_schema": {
        "type": "object", "required": ["images"], "properties": {"images": {"type": "array", "items": {
            "type": "object", "required": ["index", "usable_for_social"], "properties": {
                "index": {"type": "integer"}, "white_or_plain_background": {"type": "boolean"},
                "collage_or_text": {"type": "boolean"}, "extra_items": {"type": "string"},
                "lifestyle": {"type": "boolean"}, "usable_for_social": {"type": "boolean"},
                "note": {"type": "string"}}}}}}}
    res = _vision(content, tool, client)
    out = []
    for it in res.get("images") or []:
        i = it.get("index")
        if isinstance(i, int) and 0 <= i < len(urls):
            out.append({**it, "url": urls[i]})
    return {"images": out, "usable_urls": [x["url"] for x in out if x.get("usable_for_social")]}


def crop_9x16(data: bytes) -> bytes:
    """Izreže (bez razvlačenja) sredinu slike na tačno 9:16 i postavi na 1080x1920."""
    from PIL import Image
    im = Image.open(io.BytesIO(data)).convert("RGB")
    w, h = im.size
    target = 9 / 16
    if w / h > target:            # preširoka: reži bokove
        nw = int(h * target)
        im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    elif w / h < target:          # previsoka: reži gore/dolje
        nh = int(w / target)
        im = im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    im = im.resize((W, H), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=92)
    return out.getvalue()


def pad_9x16(data: bytes) -> bytes:
    """Cijela fotografija (ništa odrezano) na 1080x1920, s mutnom verzijom iste slike kao pozadinom."""
    from PIL import Image, ImageFilter
    im = Image.open(io.BytesIO(data)).convert("RGB")
    bg = im.copy()
    bw, bh = bg.size
    scale = max(W / bw, H / bh)
    bg = bg.resize((int(bw * scale) + 1, int(bh * scale) + 1)).crop((0, 0, W, H)).filter(ImageFilter.GaussianBlur(40))
    fg_scale = min(W / im.width, H / im.height)
    fg = im.resize((int(im.width * fg_scale), int(im.height * fg_scale)), Image.LANCZOS)
    bg.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2))
    out = io.BytesIO()
    bg.save(out, "JPEG", quality=92)
    return out.getvalue()


def scene_check(original_url: str, scene: bytes, details: str, pair: bool, client=None) -> dict:
    """Jeftina provjera PRIJE videa: je li proizvod na sceni isti kao na originalu."""
    content: list = [{"type": "text", "text": (
        "First image: original product photo. Second image: AI-generated scene with the same product. Is the product "
        "in the scene IDENTICAL to the original? Reject if any part was added, removed, recolored, reshaped, made "
        "transparent/hollow or opaque, or cut off by the frame."
        + (f" Key details that must match: {details}" if details else "")
        + (" The product is a pair: both items must be visible." if pair else ""))},
        {"type": "image", "source": {"type": "url", "url": original_url}},
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                     "data": base64.b64encode(scene).decode()}}]
    tool = {"name": "presuda", "description": "Vjernost proizvoda na sceni", "input_schema": {
        "type": "object", "required": ["faithful"], "properties": {
            "faithful": {"type": "boolean"}, "problems": {"type": "array", "items": {"type": "string"}}}}}
    return _vision(content, tool, client)


def make_scene(image_url: str, scene_prompt: str, pair: bool, c: httpx.Client, workdir: Path, brand: str,
               details: str = "", client=None, tries: int = 2) -> tuple[str, list[str]]:
    """Vraća (URL scene, problemi). Ako AI scena dvaput ne prođe provjeru, koristi se prava fotografija."""
    prompt = (f"{scene_prompt} Photorealistic product photo, vertical 9:16 composition with the product fully "
              f"inside the frame and centered. {'Show both items of the pair, exactly as in the photo. ' if pair else ''}"
              f"{('Keep these product details exactly: ' + details + ' ') if details else ''}"
              f"{NO_INVENT} No text, no watermark.")
    problems: list[str] = []
    for ep in SCENE_MODELS:
        props = fal_schema(ep, c)
        if not props:
            continue
        for _ in range(tries):
            args: dict = {"prompt": prompt, "num_images": 1}
            args["image_urls" if "image_urls" in props else "image_url"] = [image_url] if "image_urls" in props else image_url
            if "aspect_ratio" in props and (ar := pick_enum(props["aspect_ratio"], ["9:16"])):
                args["aspect_ratio"] = ar
            check_budget(SCENE_COST)
            _add_spend(SCENE_COST)
            res = fal_run(ep, {k: v for k, v in args.items() if k in props or k in ("prompt",)}, c)
            imgs = res.get("images") or []
            if not imgs:
                continue
            data = crop_9x16(c.get(imgs[0]["url"]).content)
            verdict = scene_check(image_url, data, details, pair, client)
            if verdict.get("faithful"):
                path = workdir / f"scena-{uuid.uuid4().hex[:8]}.jpg"
                path.write_bytes(data)
                return social.upload_to_shopify(brand, path), problems
            problems.append("scena: " + "; ".join(verdict.get("problems") or ["nevjeran proizvod"]))
        break   # model postoji, ali ne daje vjernu scenu: ne trošimo dalje
    # Rezerva: prava fotografija dobavljača, cijela, na mutnoj pozadini (ništa izmišljeno)
    path = workdir / f"original-{uuid.uuid4().hex[:8]}.jpg"
    path.write_bytes(pad_9x16(c.get(image_url).content))
    return social.upload_to_shopify(brand, path), problems


def make_clip(endpoint: str, scene_url: str, motion: str, pair: bool, c: httpx.Client, details: str = "") -> str:
    props = fal_schema(endpoint, c)
    prompt = (f"{motion} {'Both items of the pair stay visible. ' if pair else ''}"
              f"{('The product must keep these details in every frame: ' + details + ' ') if details else ''}{FRAMING} {NO_INVENT} "
              "Smooth, realistic motion, no text on screen.")
    args: dict = {"prompt": prompt}
    args[next((f for f in ("image_url", "start_image_url") if f in props), "image_url")] = scene_url
    for field, wanted in (("aspect_ratio", ["9:16", "auto"]), ("duration", [f"{CLIP_SECONDS}s", str(CLIP_SECONDS), "5s", "5", "6s", "6"]),
                          ("resolution", [RESOLUTION, "720p", "768p"])):
        if field in props and (v := pick_enum(props[field], wanted)):
            args[field] = v
    if "generate_audio" in props:
        args["generate_audio"] = True
    if "negative_prompt" in props:
        args["negative_prompt"] = ("added lights, glow, extra parts, deformed product, stretched, squashed, zoom into the product, "
                                   "macro close-up, camera entering the object, cropped product, text, watermark")
    res = fal_run(endpoint, args, c)
    url = (res.get("video") or {}).get("url")
    if not url:
        raise VideoError(f"{endpoint}: nema videa u odgovoru")
    return url


def frames(video: Path, n: int = 4) -> list[bytes]:
    out = []
    with tempfile.TemporaryDirectory() as td:
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                    str(video)], capture_output=True, text=True, check=True).stdout.strip() or 5)
        for i in range(n):
            t = dur * (i + 0.5) / n
            p = Path(td) / f"f{i}.jpg"
            subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                            "-vf", "scale=540:-2", str(p)], check=True)
            out.append(p.read_bytes())
    return out


def fidelity_check(original_url: str, video: Path, pair: bool, client=None, details: str = "") -> dict:
    content: list = [{"type": "text", "text": (
        "Original product photo first, then frames from an AI product video. Is the product in the video the SAME as "
        "in the original? Reject if anything was added (lights, glow, LEDs, buttons, parts, logos, text), removed, "
        "recolored, reshaped, squashed or stretched, or if the product looks deformed in any frame. Also reject "
        "if the whole product is not fully visible in EVERY frame (camera zoomed into it, cropped it or went inside it)."
        + (f" Key details: {details}" if details else "")
        + (" The product is sold as a pair: reject if the pair is not shown or a third item appears." if pair else ""))},
        {"type": "image", "source": {"type": "url", "url": original_url}}]
    for f in frames(video):
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                    "data": base64.b64encode(f).decode()}})
    tool = {"name": "presuda", "description": "Vjernost proizvoda u videu", "input_schema": {
        "type": "object", "required": ["faithful"], "properties": {
            "faithful": {"type": "boolean"}, "problems": {"type": "array", "items": {"type": "string"}}}}}
    return _vision(content, tool, client)


def upload_video(brand: str, path: Path, c: httpx.Client) -> str | None:
    """Video u Shopify Files (za Instagram/kasnije); TikTok ga dobija direktnim uploadom."""
    try:
        data = shopify.graphql(brand, social.STAGED_Q, {"input": [{
            "resource": "VIDEO", "filename": path.name, "mimeType": "video/mp4", "httpMethod": "POST",
            "fileSize": str(path.stat().st_size)}]})["stagedUploadsCreate"]
        t = data["stagedTargets"][0]
        with open(path, "rb") as f:
            c.post(t["url"], data={x["name"]: x["value"] for x in t["parameters"]},
                   files={"file": (path.name, f, "video/mp4")}).raise_for_status()
        shopify.graphql(brand, social.FILE_CREATE_Q, {"files": [{"originalSource": t["resourceUrl"], "contentType": "VIDEO"}]})
        return t["resourceUrl"]
    except Exception:  # noqa: BLE001
        return None


def produce(brand: str, product_id: str, scene_prompt: str, motion_prompt: str, *, client=None,
            http: httpx.Client | None = None, max_attempts: int = 2) -> dict:
    """Cijeli proces za jedan proizvod. Vraća creative_id i putanju videa (za social.publish_post)."""
    check_budget(SCENE_COST + clip_cost(VIDEO_MODELS[0][1]), clip=True)
    product = shopify.get_product(brand, product_id)
    if not product:
        raise VideoError("Proizvod nije nađen.")
    pair = is_pair_product(product)
    c = http or httpx.Client(timeout=120, follow_redirects=True)
    outdir = social.MEDIA_DIR / "video" / dt.date.today().isoformat()
    outdir.mkdir(parents=True, exist_ok=True)
    pick_image.details = ""
    original = pick_image(product, client)
    details = getattr(pick_image, "details", "")
    scene, problems_all = make_scene(original, scene_prompt, pair, c, outdir, brand, details, client)
    attempt = 0
    for endpoint, price in VIDEO_MODELS:
        for _ in range(2):
            attempt += 1
            if attempt > max_attempts:
                break
            check_budget(clip_cost(price), clip=True)
            _add_spend(clip_cost(price), clip=True)   # upisuje se PRIJE poziva: plaća se i ako ne uspije
            url = make_clip(endpoint, scene, motion_prompt, pair, c, details)
            path = outdir / f"{product.get('handle', 'video')[:40]}-{uuid.uuid4().hex[:6]}.mp4"
            path.write_bytes(c.get(url).content)
            verdict = fidelity_check(original, path, pair, client, details)
            if verdict.get("faithful"):
                shop_url = upload_video(brand, path, c)
                meta = {"video_paths": [str(path)], "image_urls": [scene], "original": original, "model": endpoint,
                        "product_id": product_id, "product_url": f"https://{config.brand(brand).get('public_domain')}/products/{product.get('handle')}",
                        "video_url": shop_url, "attempts": attempt}
                row = db.one("INSERT INTO creatives (brand, agent, kind, language, title, body, meta) VALUES "
                             "(%s,'visual','video','en',%s,%s,%s) RETURNING id",
                             (brand, f"Video: {product.get('title')}", motion_prompt, meta))
                return {"creative_id": row["id"], "video_path": str(path), "scene_url": scene, "model": endpoint,
                        "scene": "prava fotografija" if "/original-" in scene or "original-" in scene.rsplit("/", 1)[-1] else "AI scena",
                        "attempts": attempt, "spent_month_usd": spent_this_month()}
            problems_all.append(f"{endpoint.split('/')[1]}: {'; '.join(verdict.get('problems') or ['nevjeran proizvod'])}")
            path.unlink(missing_ok=True)
    raise VideoError("Nijedan video nije prošao provjeru vjernosti: " + " | ".join(problems_all)[:1500])
