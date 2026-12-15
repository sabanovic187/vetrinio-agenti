"""Studijske slike proizvoda: isti izgled za cijelu prodavnicu.

Za svaki proizvod:
  1. AI (jeftin model, male sličice) razvrsta slike: product | model | size_chart | drop
  2. product/model: rembg izreže proizvod, stavi ga na istu toplu svijetlu pozadinu s mekom sjenkom (1600x1600)
     i ZAMIJENI sadržaj iste Shopify slike (fileUpdate originalSource): ID, redoslijed i veze s varijantama ostaju.
  3. size_chart: ostaje kakva jeste i ide na kraj.
  4. drop (kolaž, reklamni tekst, duplikat): skida se s proizvoda, osim ako je vezana za varijantu.
Prije bilo kakve promjene original se sačuva na serveru (/media/studio_backup/<id>/), pa se može vratiti.
Naziv, cijena, opis i kategorije se NE diraju.
"""
from __future__ import annotations

import io
import json
import os
import re
import time
from pathlib import Path

import httpx
from PIL import Image, ImageFilter

from .. import config
from . import shopify

BG = tuple(int(config.env("STUDIO_BG", "F2EEE9")[i:i + 2], 16) for i in (0, 2, 4))
SIZE = int(config.env("STUDIO_SIZE", "1600"))
FILL = float(config.env("STUDIO_FILL", "0.80"))      # koliko prostora proizvod zauzima
MODEL = config.env("STUDIO_REMBG_MODEL", "isnet-general-use")
BACKUP = Path(config.env("STUDIO_BACKUP_DIR", "/media/studio_backup"))
PREVIEW = Path(config.env("STUDIO_PREVIEW_DIR", "/media/studio_preview"))
os.environ.setdefault("U2NET_HOME", config.env("U2NET_HOME", "/media/u2net"))


class StudioError(RuntimeError):
    pass


# --- Shopify -----------------------------------------------------------------------------

PRODUCT_Q = """query($id: ID!) {
  product(id: $id) {
    id title handle
    media(first: 30) { nodes { id mediaContentType alt ... on MediaImage { status image { url width height } } } }
    variants(first: 100) { nodes { id media(first: 5) { nodes { id } } } }
  }
}"""
PICK_Q = """query($q: String!, $n: Int!) {
  products(first: $n, query: $q, sortKey: BEST_SELLING) { nodes { id title } }
}"""
STAGED_Q = """mutation($input: [StagedUploadInput!]!) {
  stagedUploadsCreate(input: $input) { stagedTargets { url resourceUrl parameters { name value } } userErrors { field message } }
}"""
FILE_UPDATE_Q = """mutation($files: [FileUpdateInput!]!) {
  fileUpdate(files: $files) { files { id fileStatus } userErrors { field message code } }
}"""
FILE_STATUS_Q = """query($id: ID!) { node(id: $id) { ... on MediaImage { status image { url } } } }"""
REORDER_Q = """mutation($id: ID!, $moves: [MoveInput!]!) {
  productReorderMedia(id: $id, moves: $moves) { job { id } mediaUserErrors { field message } }
}"""


def load_product(brand: str, product_id: str) -> dict:
    p = shopify.graphql(brand, PRODUCT_Q, {"id": product_id})["product"]
    if not p:
        raise StudioError(f"Proizvod {product_id} ne postoji.")
    images = [m for m in p["media"]["nodes"] if m["mediaContentType"] == "IMAGE" and (m.get("image") or {}).get("url")]
    linked = {m["id"] for v in p["variants"]["nodes"] for m in v["media"]["nodes"]}
    return {"id": p["id"], "title": p["title"], "handle": p["handle"], "images": images, "variant_media": linked}


def pick_pilot(brand: str, per_category: int = 1, handles: tuple[str, ...] = (
        "pets", "fashion", "cosmetics", "home", "electronics", "fitness", "jewellery", "toys", "baby", "arts-crafts")) -> list[str]:
    ids = []
    for h in handles:
        cols = shopify.graphql(brand, """query($q: String!) { collections(first: 1, query: $q) { nodes { id } } }""",
                               {"q": f"handle:{h}"})["collections"]["nodes"]
        if not cols:
            continue
        cid = cols[0]["id"].split("/")[-1]
        nodes = shopify.graphql(brand, PICK_Q, {"q": f"collection_id:{cid} status:active", "n": per_category})["products"]["nodes"]
        ids += [n["id"] for n in nodes]
    return ids


def _thumb(url: str, w: int = 400) -> str:
    return url + ("&" if "?" in url else "?") + f"width={w}"


# --- Razvrstavanje -----------------------------------------------------------------------------

CLASSIFY_TOOL = {"name": "razvrstaj", "description": "Vrsta svake slike proizvoda", "input_schema": {
    "type": "object", "required": ["images"], "properties": {"images": {"type": "array", "items": {
        "type": "object", "required": ["index", "kind"], "properties": {
            "index": {"type": "integer"},
            "kind": {"type": "string", "enum": ["product", "model", "size_chart", "drop"]},
            "why": {"type": "string"}}}}}}}

CLASSIFY_TEXT = (
    "Slike jednog proizvoda iz internet prodavnice: \"{title}\". Za SVAKU sliku odredi vrstu:\n"
    "- product: proizvod (ili set koji se prodaje zajedno) jasno vidljiv, bez velikog reklamnog teksta preko njega; "
    "može imati pozadinu ili ambijent.\n"
    "- model: proizvod nosi ili drži osoba (odjeća, nakit, perike); izrezat će se osoba s proizvodom.\n"
    "- size_chart: tabela veličina, mjere, dimenzije s brojkama, upute za mjerenje.\n"
    "- drop: kolaž više slika, reklamna grafika s puno teksta, ikonice prednosti, certifikati, slika koja prikazuje "
    "nešto što nije ovaj proizvod, ili gotovo isti duplikat prethodne slike.\n"
    "Budi strog: tekst koji prekriva proizvod ili više manjih slika u jednoj = drop. Tabela s brojkama = size_chart.")


def classify(product: dict, client=None) -> list[dict]:
    import anthropic
    from agencija.llm_tools import call_tool
    imgs = product["images"][:20]
    if not imgs:
        return []
    content: list = [{"type": "text", "text": CLASSIFY_TEXT.format(title=product["title"])}]
    for i, m in enumerate(imgs):
        content += [{"type": "text", "text": f"Slika {i}:"},
                    {"type": "image", "source": {"type": "url", "url": _thumb(m["image"]["url"])}}]
    res = call_tool(client or anthropic.Anthropic(), model=config.env("STUDIO_VISION_MODEL") or config.settings()["models"]["routine"],
                    tool=CLASSIFY_TOOL, max_tokens=900, messages=[{"role": "user", "content": content}])
    kinds = {int(x.get("index", -1)): x.get("kind", "product") for x in res.get("images") or []}
    return [{**m, "kind": kinds.get(i, "product")} for i, m in enumerate(imgs)]


# --- Slika ------------------------------------------------------------------------------------------

_session = None


def _rembg(img: Image.Image) -> Image.Image:
    global _session
    from rembg import new_session, remove
    if _session is None:
        _session = new_session(MODEL)
    return remove(img, session=_session, post_process_mask=True)


def cutout_ok(cut: Image.Image) -> tuple[bool, str]:
    """Provjera da izrezivanje nije pokvarilo proizvod."""
    a = cut.getchannel("A")
    w, h = a.size
    hist = a.histogram()
    solid = sum(hist[128:]) / (w * h)
    if solid < 0.03:
        return False, "izrezano premalo (proizvod se stopio s pozadinom)"
    if solid > 0.93:
        return False, "pozadina nije prepoznata"
    bbox = a.point(lambda v: 255 if v > 128 else 0).getbbox()
    if not bbox:
        return False, "prazno"
    edges = sum([bbox[0] <= 1, bbox[1] <= 1, bbox[2] >= w - 1, bbox[3] >= h - 1])
    if edges >= 3:
        return False, "proizvod je odsječen ivicama originalne slike"
    return True, ""


def compose(cut: Image.Image, size: int = SIZE, bg: tuple = BG, fill: float = FILL) -> Image.Image:
    """Proizvod na jednoobraznoj pozadini, centriran, s mekom sjenkom ispod."""
    a = cut.getchannel("A")
    bbox = a.point(lambda v: 255 if v > 10 else 0).getbbox() or (0, 0, *cut.size)
    obj = cut.crop(bbox)
    scale = min(size * fill / obj.width, size * fill / obj.height)
    obj = obj.resize((max(1, round(obj.width * scale)), max(1, round(obj.height * scale))), Image.LANCZOS)
    canvas = Image.new("RGB", (size, size), bg)
    x = (size - obj.width) // 2
    y = (size - obj.height) // 2 + round(size * 0.02)
    # sjenka na tlu: zamućena elipsa ispod proizvoda
    sh = Image.new("L", (size, size), 0)
    from PIL import ImageDraw
    d = ImageDraw.Draw(sh)
    sw, shh = obj.width * 0.42, max(8, obj.height * 0.035)
    cx, cy = size / 2, y + obj.height - shh * 0.3
    d.ellipse((cx - sw, cy - shh, cx + sw, cy + shh), fill=70)
    sh = sh.filter(ImageFilter.GaussianBlur(size * 0.018))
    dark = Image.new("RGB", (size, size), tuple(max(0, c - 70) for c in bg))
    canvas = Image.composite(dark, canvas, sh)
    # kontaktna sjenka po obliku proizvoda
    contact = Image.new("L", (size, size), 0)
    contact.paste(obj.getchannel("A").point(lambda v: v * 0.25), (x + round(size * 0.006), y + round(size * 0.01)))
    contact = contact.filter(ImageFilter.GaussianBlur(size * 0.008))
    canvas = Image.composite(dark, canvas, contact)
    canvas.paste(obj, (x, y), obj)
    return canvas


def studio_image(raw: bytes) -> tuple[bytes | None, str]:
    src = Image.open(io.BytesIO(raw))
    src.load()
    src = src.convert("RGBA")
    if max(src.size) > 2000:
        src.thumbnail((2000, 2000), Image.LANCZOS)
    cut = _rembg(src)
    ok, why = cutout_ok(cut)
    if not ok:
        return None, why
    buf = io.BytesIO()
    compose(cut).save(buf, "JPEG", quality=90, optimize=False)
    return buf.getvalue(), ""


# --- Upload / zamjena --------------------------------------------------------------------------------

def _staged(brand: str, name: str, data: bytes) -> str:
    t = shopify.graphql(brand, STAGED_Q, {"input": [{"resource": "IMAGE", "filename": name, "mimeType": "image/jpeg",
                                                      "httpMethod": "POST", "fileSize": str(len(data))}]})["stagedUploadsCreate"]
    if t["userErrors"]:
        raise StudioError(f"Shopify upload: {t['userErrors']}")
    tgt = t["stagedTargets"][0]
    r = httpx.post(tgt["url"], data={x["name"]: x["value"] for x in tgt["parameters"]},
                   files={"file": (name, data, "image/jpeg")}, timeout=120)
    if r.status_code >= 400:
        raise StudioError(f"Shopify upload {r.status_code}")
    return tgt["resourceUrl"]


def _wait_ready(brand: str, media_id: str, wait_s: float = 90) -> None:
    end = time.time() + wait_s
    while time.time() < end:
        n = shopify.graphql(brand, FILE_STATUS_Q, {"id": media_id})["node"] or {}
        if n.get("status") == "READY":
            return
        if n.get("status") == "FAILED":
            raise StudioError("Shopify nije mogao obraditi sliku.")
        time.sleep(2)


def replace_image(brand: str, media_id: str, data: bytes, name: str, alt: str) -> None:
    src = _staged(brand, name, data)
    res = shopify.graphql(brand, FILE_UPDATE_Q, {"files": [{"id": media_id, "originalSource": src, "alt": alt}]})["fileUpdate"]
    if res["userErrors"]:
        raise StudioError(f"fileUpdate: {res['userErrors']}")
    _wait_ready(brand, media_id)


def remove_from_product(brand: str, media_id: str, product_id: str) -> None:
    res = shopify.graphql(brand, FILE_UPDATE_Q, {"files": [{"id": media_id, "referencesToRemove": [product_id]}]})["fileUpdate"]
    if res["userErrors"]:
        raise StudioError(f"skidanje slike: {res['userErrors']}")


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:50] or "product"


# --- Glavni tok ----------------------------------------------------------------------------------------

def backup(product: dict, client: httpx.Client) -> Path:
    d = BACKUP / product["id"].split("/")[-1]
    d.mkdir(parents=True, exist_ok=True)
    meta = {"id": product["id"], "title": product["title"], "handle": product["handle"], "saved_at": time.time(),
            "images": []}
    for i, m in enumerate(product["images"]):
        f = d / f"{i:02d}_{m['id'].split('/')[-1]}.img"
        if not f.exists():
            f.write_bytes(client.get(m["image"]["url"], timeout=60).content)
        meta["images"].append({"index": i, "media_id": m["id"], "url": m["image"]["url"], "alt": m.get("alt"), "file": f.name})
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    return d


def process_product(brand: str, product_id: str, *, dry_run: bool = False, preview: bool = True, client=None) -> dict:
    p = load_product(brand, product_id)
    rep = {"id": p["id"], "title": p["title"], "handle": p["handle"], "replaced": 0, "dropped": 0, "kept": 0,
           "size_charts": 0, "skipped": [], "previews": []}
    if not p["images"]:
        rep["skipped"].append("nema slika")
        return rep
    imgs = classify(p, client)
    if all(m["kind"] in ("drop", "size_chart") for m in imgs):
        # nikad ne ostavljaj artikal bez slike proizvoda: tada se sve "drop" slike pokušavaju pretvoriti
        imgs = [{**m, "kind": "product" if m["kind"] == "drop" else m["kind"]} for m in imgs]
    with httpx.Client(follow_redirects=True) as http:
        bdir = backup(p, http)
        done_any = False
        for i, m in enumerate(imgs):
            kind = m["kind"]
            linked = m["id"] in p["variant_media"]
            if kind == "size_chart":
                rep["size_charts"] += 1
                continue
            if kind == "drop":
                if linked:
                    kind = "product"      # slika varijante se nikad ne briše: pokušaj je pretvoriti
                else:
                    if not dry_run:
                        remove_from_product(brand, m["id"], p["id"])
                    rep["dropped"] += 1
                    continue
            raw = (bdir / f"{i:02d}_{m['id'].split('/')[-1]}.img").read_bytes()
            out, why = studio_image(raw)
            if out is None:
                rep["kept"] += 1
                rep["skipped"].append(f"slika {i + 1}: {why}")
                continue
            if preview and len(rep["previews"]) < 2:
                PREVIEW.mkdir(parents=True, exist_ok=True)
                pv = PREVIEW / f"{_slug(p['handle'])}_{i}.jpg"
                side_by_side(raw, out).save(pv, "JPEG", quality=85)
                rep["previews"].append(str(pv))
            if not dry_run:
                replace_image(brand, m["id"], out, f"{_slug(p['handle'])}-studio-{i + 1}.jpg", m.get("alt") or p["title"])
            rep["replaced"] += 1
            done_any = True
        # tabele veličina na kraj
        charts = [m["id"] for m in imgs if m["kind"] == "size_chart"]
        if charts and not dry_run and done_any:
            moves = [{"id": mid, "newPosition": str(len(imgs) - 1 - k)} for k, mid in enumerate(reversed(charts))]
            shopify.graphql(brand, REORDER_Q, {"id": p["id"], "moves": moves})
    return rep


def side_by_side(raw: bytes, out: bytes, h: int = 600) -> Image.Image:
    a = Image.open(io.BytesIO(raw)).convert("RGB")
    b = Image.open(io.BytesIO(out)).convert("RGB")
    a = a.resize((round(a.width * h / a.height), h))
    b = b.resize((h, h))
    c = Image.new("RGB", (a.width + b.width + 20, h), (255, 255, 255))
    c.paste(a, (0, 0))
    c.paste(b, (a.width + 20, 0))
    return c


def restore(brand: str, product_id: str) -> dict:
    """Vraća originalne slike iz rezervne kopije (iste slike dobijaju stari sadržaj; skinute se vraćaju)."""
    d = BACKUP / product_id.split("/")[-1]
    meta = json.loads((d / "meta.json").read_text())
    pid = meta["id"]
    restored = 0
    for im in meta["images"]:
        data = (d / im["file"]).read_bytes()
        jpg = io.BytesIO()
        Image.open(io.BytesIO(data)).convert("RGB").save(jpg, "JPEG", quality=92)
        src = _staged(brand, f"original-{im['index'] + 1}.jpg", jpg.getvalue())
        files = {"id": im["media_id"], "originalSource": src, "referencesToAdd": [pid]}
        res = shopify.graphql(brand, FILE_UPDATE_Q, {"files": [files]})["fileUpdate"]
        if res["userErrors"]:
            # slika možda više ne postoji: samo je vrati na proizvod
            shopify.graphql(brand, FILE_UPDATE_Q, {"files": [{"id": im["media_id"], "referencesToAdd": [pid]}]})
        restored += 1
    return {"id": pid, "restored": restored}
