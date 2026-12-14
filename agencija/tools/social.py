"""Objavljivanje na Instagram i TikTok (izvršilac za social.publish_post).

Tok: agent predloži objavu -> Kontrolor -> vlasnik odobri na Telegramu -> ovaj modul objavi.

Slike:
  - Instagram i TikTok preuzimaju sliku s javnog URL-a. Slike iz media foldera (AI slike agenata)
    zato prvo dižemo u Shopify Files (CDN), a fotografije proizvoda već jesu na Shopify CDN-u.
  - TikTok prima samo URL-ove s domena verifikovanog u TikTok developer portalu, pa
    cdn.shopify.com adrese prepisujemo na https://<domen prodavnice>/cdn/shop/files/<fajl>.
  - Instagram prima samo JPEG, pa PNG/WebP pretvaramo u JPEG prije dizanja.

Pristupni tokeni čuvaju se u tabeli `integrations` (ne u .env), jer se sami obnavljaju:
  - Instagram: dugotrajni token (60 dana), obnavlja se kad mu ostane manje od 15 dana.
  - TikTok: access token (24 h) + refresh token (365 dana).
Povezivanje (OAuth) radi scripts/povezi_drustvene.py.
"""
from __future__ import annotations

import datetime as dt
import io
import os
import re
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

from .. import config, db
from . import shopify

MEDIA_DIR = Path(os.environ.get("MEDIA_DIR", "/media"))
IG_GRAPH = "https://graph.instagram.com/v23.0"
TT_API = "https://open.tiktokapis.com/v2"
PIN_API = "https://api.pinterest.com/v5"
CDN_FILES = re.compile(r"^https://cdn\.shopify\.com/s/files/[\d/]+/files/(?P<name>[^?]+)")


class SocialError(RuntimeError):
    pass


# --- Tokeni u bazi ---------------------------------------------------------------

def _ensure_table() -> None:
    db.execute("CREATE TABLE IF NOT EXISTS integrations (key TEXT PRIMARY KEY, value JSONB NOT NULL, "
               "updated_at TIMESTAMPTZ NOT NULL DEFAULT now())")


def get_integration(key: str) -> dict | None:
    _ensure_table()
    row = db.one("SELECT value FROM integrations WHERE key = %s", (key,))
    return row["value"] if row else None


def save_integration(key: str, value: dict) -> None:
    _ensure_table()
    db.execute("INSERT INTO integrations (key, value, updated_at) VALUES (%s, %s, now()) "
               "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()", (key, value))


def _now() -> float:
    return time.time()


# --- Slike: javni URL-ovi ------------------------------------------------------------

def _to_jpeg(data: bytes) -> bytes:
    from PIL import Image
    im = Image.open(io.BytesIO(data))
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1])
        im = bg
    else:
        im = im.convert("RGB")
    out = io.BytesIO()
    im.save(out, "JPEG", quality=90)
    return out.getvalue()


STAGED_Q = """mutation($input: [StagedUploadInput!]!) {
  stagedUploadsCreate(input: $input) {
    stagedTargets { url resourceUrl parameters { name value } }
    userErrors { field message }
  }
}"""
FILE_CREATE_Q = """mutation($files: [FileCreateInput!]!) {
  fileCreate(files: $files) { files { id fileStatus } userErrors { field message } }
}"""
FILE_Q = """query($id: ID!) { node(id: $id) { ... on MediaImage { fileStatus image { url } } } }"""
VIDEO_Q = """query($id: ID!) { node(id: $id) { ... on Video { fileStatus sources { url mimeType } } } }"""


def upload_video_to_shopify(brand: str, path: Path, *, wait_s: float = 180) -> str:
    """Diže lokalni MP4 iz media foldera u Shopify Files i vraća javni URL (za Vibiz nacrte)."""
    p = path.resolve()
    if MEDIA_DIR.resolve() not in p.parents or not p.exists():
        raise SocialError("Video mora biti u media folderu.")
    raw = p.read_bytes()
    data = shopify.graphql(brand, STAGED_Q, {"input": [{
        "resource": "VIDEO", "filename": p.name, "mimeType": "video/mp4", "httpMethod": "POST",
        "fileSize": str(len(raw))}]})["stagedUploadsCreate"]
    if data["userErrors"]:
        raise SocialError(f"Shopify upload: {data['userErrors']}")
    t = data["stagedTargets"][0]
    with httpx.Client(timeout=300) as c:
        r = c.post(t["url"], data={x["name"]: x["value"] for x in t["parameters"]},
                   files={"file": (p.name, raw, "video/mp4")})
    if r.status_code >= 400:
        raise SocialError(f"Shopify upload {r.status_code}: {r.text[:300]}")
    created = shopify.graphql(brand, FILE_CREATE_Q, {"files": [{
        "originalSource": t["resourceUrl"], "contentType": "VIDEO", "alt": "Vetrinio social"}]})["fileCreate"]
    if created["userErrors"]:
        raise SocialError(f"Shopify fileCreate: {created['userErrors']}")
    fid = created["files"][0]["id"]
    deadline = _now() + wait_s
    while _now() < deadline:
        node = shopify.graphql(brand, VIDEO_Q, {"id": fid})["node"] or {}
        if node.get("fileStatus") == "READY":
            mp4 = [x["url"] for x in node.get("sources") or [] if "mp4" in (x.get("mimeType") or "")]
            if mp4:
                return mp4[0]
        if node.get("fileStatus") == "FAILED":
            raise SocialError("Shopify nije mogao obraditi video.")
        time.sleep(3)
    raise SocialError("Shopify obrada videa traje predugo; pokušaj ponovo.")


def upload_to_shopify(brand: str, path: Path, *, client: httpx.Client | None = None, wait_s: float = 60) -> str:
    """Diže lokalnu sliku (kao JPEG) u Shopify Files i vraća CDN URL. Treba scope write_files."""
    p = path.resolve()
    if MEDIA_DIR.resolve() not in p.parents:
        raise SocialError("Objavljivati se smiju samo slike iz media foldera ili sa Shopify CDN-a.")
    jpeg = _to_jpeg(p.read_bytes())
    name = p.stem + ".jpg"
    data = shopify.graphql(brand, STAGED_Q, {"input": [{
        "resource": "IMAGE", "filename": name, "mimeType": "image/jpeg", "httpMethod": "POST",
        "fileSize": str(len(jpeg))}]})["stagedUploadsCreate"]
    if data["userErrors"]:
        raise SocialError(f"Shopify upload: {data['userErrors']}")
    t = data["stagedTargets"][0]
    c = client or httpx.Client(timeout=120)
    r = c.post(t["url"], data={x["name"]: x["value"] for x in t["parameters"]},
               files={"file": (name, jpeg, "image/jpeg")})
    if r.status_code >= 400:
        raise SocialError(f"Shopify upload {r.status_code}: {r.text[:300]}")
    created = shopify.graphql(brand, FILE_CREATE_Q, {"files": [{
        "originalSource": t["resourceUrl"], "contentType": "IMAGE", "alt": "Vetrinio social"}]})["fileCreate"]
    if created["userErrors"]:
        raise SocialError(f"Shopify fileCreate: {created['userErrors']}")
    fid = created["files"][0]["id"]
    deadline = _now() + wait_s
    while _now() < deadline:
        node = shopify.graphql(brand, FILE_Q, {"id": fid})["node"] or {}
        if node.get("fileStatus") == "READY" and (node.get("image") or {}).get("url"):
            return node["image"]["url"]
        if node.get("fileStatus") == "FAILED":
            raise SocialError("Shopify nije mogao obraditi sliku.")
        time.sleep(2)
    raise SocialError("Shopify obrada slike traje predugo; pokušaj ponovo.")


def public_url(brand: str, ref: str, *, client: httpx.Client | None = None) -> str:
    """Pretvara referencu slike (Shopify URL ili putanju u media folderu) u javni URL."""
    if ref.startswith(("http://", "https://")):
        host = urlparse(ref).hostname or ""
        shop_domains = {config.brand(brand).get("shop_domain"), config.brand(brand).get("public_domain")}
        if host != "cdn.shopify.com" and host not in shop_domains:
            raise SocialError(f"Slike smiju doći samo sa Shopify CDN-a ili domena prodavnice, ne sa {host}.")
        return ref
    return upload_to_shopify(brand, Path(ref), client=client)


def for_tiktok(brand: str, url: str) -> str:
    """TikTok prima samo verifikovan domen: cdn.shopify.com -> https://<domen>/cdn/shop/files/<fajl>."""
    domain = config.brand(brand).get("public_domain")
    m = CDN_FILES.match(url)
    if m and domain:
        q = urlparse(url).query
        return f"https://{domain}/cdn/shop/files/{m.group('name')}" + (f"?{q}" if q else "")
    return url


def resolve_images(brand: str, payload: dict) -> list[str]:
    """Slike iz payload-a (images) ili iz kreativa (creative_ids -> meta.image_urls / image_paths)."""
    refs: list[str] = list(payload.get("images") or [])
    ids = payload.get("creative_ids") or []
    if not refs and ids:
        rows = db.query("SELECT id, meta FROM creatives WHERE id = ANY(%s) AND (brand = %s OR brand IS NULL)",
                        (list(ids), brand))
        by_id = {r["id"]: r["meta"] or {} for r in rows}
        for cid in ids:
            meta = by_id.get(cid, {})
            refs += list(meta.get("image_urls") or []) + list(meta.get("image_paths") or [])
    if not refs:
        raise SocialError("Objava nema sliku: dodaj 'images' ili kreativu s image_paths/image_urls.")
    return refs[:10]


def resolve_videos(brand: str, payload: dict) -> list[Path]:
    """Videi objave: payload.videos (putanje u media folderu) ili kreative s meta.video_paths."""
    refs: list[str] = list(payload.get("videos") or [])
    ids = payload.get("creative_ids") or []
    if not refs and ids:
        rows = db.query("SELECT id, meta FROM creatives WHERE id = ANY(%s) AND (brand = %s OR brand IS NULL)", (list(ids), brand))
        for r in rows:
            refs += list((r["meta"] or {}).get("video_paths") or [])
    out = []
    for ref in refs:
        p = Path(ref).resolve()
        if MEDIA_DIR.resolve() in p.parents and p.exists():
            out.append(p)
    return out


def caption(payload: dict, limit: int) -> str:
    text = (payload.get("text") or "").strip()
    tags = [t if t.startswith("#") else f"#{t}" for t in (payload.get("hashtags") or [])]
    tag_line = " ".join(t for t in tags if t not in text)
    full = f"{text}\n\n{tag_line}".strip() if tag_line else text
    return full[:limit]


# --- Instagram (Instagram API with Instagram Login) --------------------------------------

def _ig_token(client: httpx.Client) -> dict:
    tok = get_integration("instagram")
    if not tok:
        raise SocialError("Instagram nije povezan. Pokreni: docker compose exec agents python scripts/povezi_drustvene.py instagram")
    if tok.get("expires_at", 0) - _now() < 15 * 86400:
        r = client.get(f"{IG_GRAPH.rsplit('/', 1)[0]}/refresh_access_token",
                       params={"grant_type": "ig_refresh_token", "access_token": tok["access_token"]})
        if r.status_code < 400:
            body = r.json()
            tok = {**tok, "access_token": body["access_token"], "expires_at": _now() + int(body.get("expires_in", 5184000))}
            save_integration("instagram", tok)
    return tok


def _ig(client: httpx.Client, method: str, path: str, token: str, **params) -> dict:
    r = client.request(method, f"{IG_GRAPH}/{path}", params={**params, "access_token": token})
    body = r.json() if r.content else {}
    if r.status_code >= 400 or "error" in body:
        raise SocialError(f"Instagram: {(body.get('error') or {}).get('message', r.text[:300])}")
    return body


def _ig_wait(client: httpx.Client, cid: str, token: str, wait_s: float) -> None:
    deadline = _now() + wait_s
    while _now() < deadline:
        st = _ig(client, "GET", cid, token, fields="status_code").get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise SocialError(f"Instagram nije prihvatio medij (status {st}).")
        time.sleep(3)
    raise SocialError("Instagram obrada medija traje predugo.")


def publish_instagram(brand: str, payload: dict, *, client: httpx.Client | None = None, wait_s: float = 120) -> dict:
    c = client or httpx.Client(timeout=60)
    tok = _ig_token(c)
    token, uid = tok["access_token"], tok["user_id"]
    urls = [public_url(brand, ref, client=c) for ref in resolve_images(brand, payload)]
    text = caption(payload, 2200)
    if len(urls) == 1:
        cid = _ig(c, "POST", f"{uid}/media", token, image_url=urls[0], caption=text)["id"]
    else:
        children = []
        for u in urls:
            child = _ig(c, "POST", f"{uid}/media", token, image_url=u, is_carousel_item="true")["id"]
            _ig_wait(c, child, token, wait_s)
            children.append(child)
        cid = _ig(c, "POST", f"{uid}/media", token, media_type="CAROUSEL", children=",".join(children), caption=text)["id"]
    _ig_wait(c, cid, token, wait_s)
    media_id = _ig(c, "POST", f"{uid}/media_publish", token, creation_id=cid)["id"]
    link = _ig(c, "GET", media_id, token, fields="permalink").get("permalink")
    return {"platform": "instagram", "media_id": media_id, "permalink": link, "images": urls}


# --- TikTok (Content Posting API) ---------------------------------------------------

def _tt_token(client: httpx.Client) -> dict:
    tok = get_integration("tiktok")
    if not tok:
        raise SocialError("TikTok nije povezan. Pokreni: docker compose exec agents python scripts/povezi_drustvene.py tiktok")
    if tok.get("expires_at", 0) - _now() < 600:
        r = client.post(f"{TT_API}/oauth/token/", data={
            "client_key": config.env("TIKTOK_CLIENT_KEY"), "client_secret": config.env("TIKTOK_CLIENT_SECRET"),
            "grant_type": "refresh_token", "refresh_token": tok["refresh_token"]})
        body = r.json()
        if r.status_code >= 400 or "access_token" not in body:
            raise SocialError(f"TikTok obnova tokena nije uspjela: {body.get('error_description') or r.text[:200]}. Ponovo poveži TikTok.")
        tok = {**tok, "access_token": body["access_token"], "refresh_token": body.get("refresh_token", tok["refresh_token"]),
               "expires_at": _now() + int(body.get("expires_in", 86400))}
        save_integration("tiktok", tok)
    return tok


def _tt(client: httpx.Client, path: str, token: str, body: dict) -> dict:
    r = client.post(f"{TT_API}/{path}", json=body,
                    headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"})
    data = r.json() if r.content else {}
    err = data.get("error") or {}
    if r.status_code >= 400 or (err.get("code") not in (None, "ok")):
        raise SocialError(f"TikTok: {err.get('message') or err.get('code') or r.text[:300]}")
    return data.get("data") or {}


def publish_tiktok(brand: str, payload: dict, *, client: httpx.Client | None = None) -> dict:
    """Foto-objava. Način iz TIKTOK_POST_MODE: 'draft' (stiže u TikTok inbox, vlasnik tapne Objavi)
    ili 'direct' (objavljuje odmah; tek kad TikTok odobri aplikaciju za javne objave)."""
    c = client or httpx.Client(timeout=60)
    token = _tt_token(c)["access_token"]
    mode = (config.env("TIKTOK_POST_MODE") or "draft").lower()
    videos = resolve_videos(brand, payload)
    if videos:
        return _tiktok_video(c, token, videos[0], payload, mode)
    urls = [for_tiktok(brand, public_url(brand, ref, client=c)) for ref in resolve_images(brand, payload)]
    text = caption(payload, 4000)
    post_info: dict = {"title": (payload.get("title") or text.split("\n")[0])[:90], "description": text}
    if mode == "direct":
        creator = _tt(c, "post/publish/creator_info/query/", token, {})
        levels = creator.get("privacy_level_options") or ["SELF_ONLY"]
        post_info.update({"privacy_level": "PUBLIC_TO_EVERYONE" if "PUBLIC_TO_EVERYONE" in levels else levels[0],
                          "disable_comment": False, "auto_add_music": True})
    body = {"post_info": post_info, "media_type": "PHOTO",
            "post_mode": "DIRECT_POST" if mode == "direct" else "MEDIA_UPLOAD",
            "source_info": {"source": "PULL_FROM_URL", "photo_cover_index": 0, "photo_images": urls}}
    data = _tt(c, "post/publish/content/init/", token, body)
    return {"platform": "tiktok", "mode": mode, "publish_id": data.get("publish_id"), "images": urls,
            "note": "Objava čeka u TikTok aplikaciji (Inbox / obavijesti): otvori je i tapni Objavi." if mode != "direct" else None}


def _tiktok_video(c: httpx.Client, token: str, path: Path, payload: dict, mode: str) -> dict:
    """Video ide direktnim uploadom (FILE_UPLOAD): nacrt u TikTok inbox ili direktna objava."""
    size = path.stat().st_size
    if size > 64 * 1024 * 1024:
        raise SocialError("Video je veći od 64 MB.")
    source = {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": size, "total_chunk_count": 1}
    if mode == "direct":
        creator = _tt(c, "post/publish/creator_info/query/", token, {})
        levels = creator.get("privacy_level_options") or ["SELF_ONLY"]
        body = {"post_info": {"title": caption(payload, 2000),
                              "privacy_level": "PUBLIC_TO_EVERYONE" if "PUBLIC_TO_EVERYONE" in levels else levels[0],
                              "disable_comment": False, "is_aigc": True},
                "source_info": source}
        data = _tt(c, "post/publish/video/init/", token, body)
    else:
        data = _tt(c, "post/publish/inbox/video/init/", token, {"source_info": source})
    r = c.put(data["upload_url"], content=path.read_bytes(),
              headers={"Content-Type": "video/mp4", "Content-Length": str(size), "Content-Range": f"bytes 0-{size - 1}/{size}"})
    if r.status_code >= 400:
        raise SocialError(f"TikTok upload videa: {r.status_code} {r.text[:200]}")
    return {"platform": "tiktok", "mode": mode, "publish_id": data.get("publish_id"), "video": path.name,
            "note": ("Video čeka u TikTok aplikaciji (Inbox / obavijesti): otvori ga, zalijepi opis i tapni Objavi. "
                     "Opis: " + caption(payload, 300)) if mode != "direct" else None}


# --- Pinterest (API v5) ---------------------------------------------------------------

def _pin_token(client: httpx.Client) -> dict:
    tok = get_integration("pinterest")
    if not tok:
        raise SocialError("Pinterest nije povezan. Pokreni: docker compose exec agents python scripts/povezi_drustvene.py pinterest")
    if tok.get("expires_at", 0) - _now() < 3 * 86400:
        r = client.post(f"{PIN_API}/oauth/token", auth=(config.env("PINTEREST_APP_ID") or "", config.env("PINTEREST_APP_SECRET") or ""),
                        data={"grant_type": "refresh_token", "refresh_token": tok["refresh_token"]})
        body = r.json()
        if r.status_code >= 400 or "access_token" not in body:
            raise SocialError(f"Pinterest obnova tokena nije uspjela: {body.get('message') or r.text[:200]}. Ponovo poveži Pinterest.")
        tok = {**tok, "access_token": body["access_token"], "refresh_token": body.get("refresh_token", tok["refresh_token"]),
               "expires_at": _now() + int(body.get("expires_in", 2592000))}
        save_integration("pinterest", tok)
    return tok


def _pin(client: httpx.Client, method: str, path: str, token: str, **kw) -> dict:
    r = client.request(method, f"{PIN_API}/{path}", headers={"Authorization": f"Bearer {token}"}, **kw)
    body = r.json() if r.content else {}
    if r.status_code >= 400:
        raise SocialError(f"Pinterest: {body.get('message') or r.text[:300]}")
    return body


def _pin_board(client: httpx.Client, token: str, name: str) -> str:
    """Tabla po kategoriji (npr. 'Toys & Kids'); napravi je ako ne postoji."""
    boards = _pin(client, "GET", "boards", token, params={"page_size": 100}).get("items", [])
    for b in boards:
        if b.get("name", "").lower() == name.lower():
            return b["id"]
    return _pin(client, "POST", "boards", token, json={"name": name, "privacy": "PUBLIC"})["id"]


BOARD_NAMES = {"elektronika": "Tech & Gadgets", "kozmetika": "Beauty & Care", "fashion": "Fashion Finds",
               "home": "Home & Living", "pets": "Pet Lovers", "baby": "Baby Essentials", "toys": "Toys & Kids",
               "fitness": "Fitness & Active", "jewelry": "Jewelry & Accessories"}


def publish_pinterest(brand: str, payload: dict, *, client: httpx.Client | None = None) -> dict:
    """Jedan pin po objavi (prva slika), s linkom na proizvod ili prodavnicu."""
    c = client or httpx.Client(timeout=60)
    token = _pin_token(c)["access_token"]
    url = public_url(brand, resolve_images(brand, payload)[0], client=c)
    board = payload.get("board") or BOARD_NAMES.get(payload.get("category") or "", "Vetrinio Finds")
    link = payload.get("link") or f"https://{config.brand(brand).get('public_domain') or config.brand(brand)['shop_domain']}/"
    if urlparse(link).hostname not in {config.brand(brand).get("public_domain"), config.brand(brand).get("shop_domain")}:
        raise SocialError("Pin smije voditi samo na našu prodavnicu.")
    text = (payload.get("text") or "").strip()
    body = {"board_id": _pin_board(c, token, board), "link": link,
            "title": (payload.get("title") or text.split("\n")[0])[:100],
            "description": caption(payload, 500),
            "alt_text": (payload.get("alt_text") or payload.get("title") or "")[:500],
            "media_source": {"source_type": "image_url", "url": url}}
    pin = _pin(c, "POST", "pins", token, json=body)
    return {"platform": "pinterest", "pin_id": pin.get("id"), "permalink": f"https://www.pinterest.com/pin/{pin.get('id')}/",
            "board": board, "images": [url]}


# --- Ulaz za izvršioca ---------------------------------------------------------------

PUBLISHERS = {"instagram": publish_instagram, "tiktok": publish_tiktok, "pinterest": publish_pinterest}


def scheduled_in_future(payload: dict, now: dt.datetime | None = None) -> bool:
    s = payload.get("scheduled_at")
    if not s:
        return False
    try:
        when = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return False
    if when.tzinfo is None:
        from zoneinfo import ZoneInfo
        when = when.replace(tzinfo=ZoneInfo(config.settings().get("timezone", "Europe/Sarajevo")))
    return when > (now or dt.datetime.now(dt.timezone.utc)) + dt.timedelta(minutes=5)


AI_LABEL = "Image created with AI."


def _with_ai_label(brand: str, payload: dict) -> dict:
    """Ako objava koristi AI sliku/video, opis dobija oznaku (naši uslovi korištenja i AI Act)."""
    ids = payload.get("creative_ids") or []
    if not ids or AI_LABEL.lower() in (payload.get("text") or "").lower():
        return payload
    rows = db.query("SELECT meta FROM creatives WHERE id = ANY(%s)", (list(ids),))
    ai = any((r["meta"] or {}).get("ai_generated") or (r["meta"] or {}).get("model") for r in rows)
    if not ai:
        return payload
    return {**payload, "text": ((payload.get("text") or "").rstrip() + "\n" + AI_LABEL).strip()}


def publish(brand: str, payload: dict) -> dict:
    payload = _with_ai_label(brand, payload)
    platforms = payload.get("platforms") or [payload.get("platform")]
    results, errors = [], []
    for p in platforms:
        fn = PUBLISHERS.get((p or "").lower())
        if fn is None:
            errors.append(f"{p}: platforma još nije povezana")
            continue
        try:
            results.append(fn(brand, payload))
        except SocialError as e:
            errors.append(f"{p}: {e}")
    if not results:
        raise SocialError("; ".join(errors) or "Nema platforme za objavu.")
    return {"published": results, "errors": errors}
