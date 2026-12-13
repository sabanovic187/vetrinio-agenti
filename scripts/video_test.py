"""Slijepi test AI videa preko fal.ai.

Za svaki test-proizvod:
  1. iz prave fotografije napravi scenu (proizvod u stvarnom okruženju, uspravno 9:16),
  2. tu scenu oživi kroz nekoliko video modela,
  3. sve pošalje vlasniku na Telegram pod oznakama A, B, C… (bez imena modela).
Ključ (koja oznaka je koji model i koliko je koštao) ide u /out/kljuc.json i vlasniku tek na kraju,
kao skrivena (spoiler) poruka, da prvo gleda bez predrasuda.

Pokretanje na serveru:
    mkdir -p ~/videotest && docker compose run --rm -v ~/videotest:/out agents python scripts/video_test.py

Treba FAL_KEY u .env. Tvrdi limit troška: VIDEO_TEST_MAX_USD (default 15).
"""
from __future__ import annotations

import json
import os
import random
import string
import sys
import time
from pathlib import Path

import httpx

from agencija import config, telegram
from agencija.tools import shopify

FAL = "https://queue.fal.run"
OUT = Path(os.environ.get("VIDEO_TEST_OUT", "/out"))
MAX_USD = float(os.environ.get("VIDEO_TEST_MAX_USD", "15"))

PRODUCTS = [
    {
        "id": "gid://shopify/Product/15526002360571",   # kožne gležnjače sa šlicom
        "scene": ("Place this exact black leather ankle boot, completely unchanged in shape, heel height, zip, "
                  "stitching and color, standing on a wet cobblestone street in an old European city at golden "
                  "hour, autumn leaves on the ground, warm bokeh lights behind. Photorealistic product photo, "
                  "vertical 9:16 composition, boot fills the lower middle third, no text, no logos, no people."),
        "motion": ("Slow cinematic orbit around the leather ankle boot, a few autumn leaves drift past, warm "
                   "golden light flickers softly. The boot stays exactly the same: same shape, heel, zip, "
                   "stitching and color. No text. No people."),
    },
    {
        "handle": "baby-wood-montessori-toys-colorful-camera-kaleidoscope-toys-rainbow-wooden-toys-for-children-early-educational-game",
        "scene": ("Place this exact wooden toy camera, completely unchanged in shape, colors and details, on a "
                  "light oak children's play table in a bright Scandinavian kids' room, soft morning window "
                  "light, a few wooden blocks blurred in the background. Photorealistic product photo, vertical "
                  "9:16 composition, toy in the center, no text, no logos, no faces."),
        "motion": ("A small child's hand gently picks up the wooden toy camera and lifts it towards the window "
                   "light, slow push-in, soft natural light, cosy mood. The toy keeps exactly the same shape, "
                   "colors and details. No text. No faces."),
    },
]

# Scena (uređivanje slike). Prvi koji postoji se koristi.
SCENE_MODELS = ["fal-ai/nano-banana-pro/edit", "fal-ai/nano-banana/edit"]

# Video modeli u testu: (endpoint, procjena $ po klipu)
VIDEO_MODELS = [
    ("fal-ai/veo3.1/fast/image-to-video", 1.2),
    ("fal-ai/kling-video/v3/pro/image-to-video", 0.9),
    ("bytedance/seedance-2.0/image-to-video", 1.6),
]


def die(msg: str) -> None:
    print(f"\nGREŠKA: {msg}")
    sys.exit(1)


def headers() -> dict:
    key = config.env("FAL_KEY")
    if not key:
        die("FAL_KEY nije u .env. Dodaj ga pa pokreni ponovo.")
    return {"Authorization": f"Key {key}", "Content-Type": "application/json"}


def schema(endpoint: str, c: httpx.Client) -> dict:
    """Ulazna polja modela iz fal OpenAPI šeme (da ne nagađamo nazive polja)."""
    r = c.get("https://fal.ai/api/openapi/queue/openapi.json", params={"endpoint_id": endpoint})
    if r.status_code != 200:
        return {}
    comps = r.json().get("components", {}).get("schemas", {})
    for name, s in comps.items():
        if name.endswith("Input") and "properties" in s:
            return s
    return {}


def pick_enum(prop: dict, wanted: list[str]) -> str | None:
    vals = prop.get("enum") or []
    if not vals and "anyOf" in prop:
        for a in prop["anyOf"]:
            vals += a.get("enum", [])
    for w in wanted:
        if w in vals:
            return w
    return vals[0] if vals else None


def run(endpoint: str, args: dict, c: httpx.Client, timeout: int = 900) -> dict:
    r = c.post(f"{FAL}/{endpoint}", json=args, headers=headers())
    if r.status_code >= 400:
        raise RuntimeError(f"{endpoint}: {r.status_code} {r.text[:300]}")
    j = r.json()
    status_url, response_url = j["status_url"], j["response_url"]
    t0 = time.time()
    while time.time() - t0 < timeout:
        s = c.get(status_url, headers=headers()).json()
        st = s.get("status")
        if st == "COMPLETED":
            res = c.get(response_url, headers=headers())
            if res.status_code >= 400:
                raise RuntimeError(f"{endpoint}: {res.status_code} {res.text[:300]}")
            return res.json()
        if st in ("FAILED", "ERROR"):
            raise RuntimeError(f"{endpoint}: {s}")
        print(f"   … {endpoint.split('/')[-2] if '/' in endpoint else endpoint}: {st} ({int(time.time() - t0)} s)", flush=True)
        time.sleep(8)
    raise RuntimeError(f"{endpoint}: isteklo vrijeme")


def product_image(p: dict) -> tuple[str, str]:
    pid = p.get("id")
    if not pid:
        q = '{ products(first: 1, query: "handle:%s") { nodes { id } } }' % p["handle"]
        nodes = shopify.graphql("store", q)["products"]["nodes"]
        pid = nodes[0]["id"] if nodes else None
        if not pid:
            die(f"Ne mogu naći proizvod {p['handle']}")
    prod = shopify.get_product("store", pid)
    urls = prod.get("image_urls") or []
    if not urls:
        die(f"Proizvod {prod.get('title')} nema slike")
    return prod["title"], urls[0]


def make_scene(img: str, prompt: str, c: httpx.Client) -> tuple[str, str]:
    for ep in SCENE_MODELS:
        sch = schema(ep, c)
        if not sch:
            continue
        props = sch["properties"]
        args = {"prompt": prompt}
        if "image_urls" in props:
            args["image_urls"] = [img]
        else:
            args["image_url"] = img
        if "aspect_ratio" in props:
            ar = pick_enum(props["aspect_ratio"], ["9:16"])
            if ar:
                args["aspect_ratio"] = ar
        if "num_images" in props:
            args["num_images"] = 1
        res = run(ep, args, c)
        imgs = res.get("images") or ([res["image"]] if res.get("image") else [])
        if imgs:
            return ep, imgs[0]["url"]
    die("Nijedan model za scenu nije dostupan.")


def make_video(ep: str, scene_url: str, prompt: str, c: httpx.Client) -> str:
    sch = schema(ep, c)
    props = sch.get("properties", {})
    args: dict = {"prompt": prompt}
    img_field = next((f for f in ("image_url", "start_image_url", "first_frame_url") if f in props), "image_url")
    args[img_field] = scene_url
    if "aspect_ratio" in props:
        ar = pick_enum(props["aspect_ratio"], ["9:16", "auto"])
        if ar:
            args["aspect_ratio"] = ar
    if "duration" in props:
        d = pick_enum(props["duration"], ["8s", "8", "6s", "6", "5s", "5"])
        if d:
            args["duration"] = d
    if "resolution" in props:
        res = pick_enum(props["resolution"], ["1080p", "720p"])
        if res:
            args["resolution"] = res
    if "generate_audio" in props:
        args["generate_audio"] = True
    res = run(ep, args, c)
    v = res.get("video") or {}
    if not v.get("url"):
        raise RuntimeError(f"{ep}: nema videa u odgovoru {str(res)[:200]}")
    return v["url"]


def download(url: str, path: Path, c: httpx.Client) -> Path:
    with c.stream("GET", url) as r:
        r.raise_for_status()
        with open(path, "wb") as f:
            for chunk in r.iter_bytes():
                f.write(chunk)
    return path


def tg_video(path: Path, caption: str) -> None:
    token, chat = config.env("TELEGRAM_BOT_TOKEN"), config.env("TELEGRAM_OWNER_CHAT_ID")
    with open(path, "rb") as f:
        httpx.post(f"https://api.telegram.org/bot{token}/sendVideo", timeout=300,
                   data={"chat_id": chat, "caption": caption, "supports_streaming": "true", "disable_notification": "true"},
                   files={"video": (path.name, f, "video/mp4")}).raise_for_status()


def tg_photo(url: str, caption: str) -> None:
    token, chat = config.env("TELEGRAM_BOT_TOKEN"), config.env("TELEGRAM_OWNER_CHAT_ID")
    httpx.post(f"https://api.telegram.org/bot{token}/sendPhoto", timeout=120,
               data={"chat_id": chat, "photo": url, "caption": caption, "disable_notification": "true"}).raise_for_status()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    est = len(PRODUCTS) * (0.1 + sum(p for _, p in VIDEO_MODELS))
    print(f"Procjena troška: oko {est:.1f} $ (limit {MAX_USD:.0f} $)")
    if est > MAX_USD:
        die("Procjena je iznad limita; povećaj VIDEO_TEST_MAX_USD ili smanji broj modela.")
    key = {}
    letters = iter(string.ascii_uppercase)
    telegram.send("🎬 <b>Slijepi test videa</b> počinje. Stiže nekoliko videa označenih slovima. "
                  "Pogledaj ih i reci koji ti je najbolji. Imena modela dolaze na kraju, skrivena.")
    with httpx.Client(timeout=120, follow_redirects=True) as c:
        for p in PRODUCTS:
            title, img = product_image(p)
            print(f"\n== {title}\n   slika: {img}")
            scene_ep, scene_url = make_scene(img, p["scene"], c)
            print(f"   scena: {scene_url}")
            tg_photo(scene_url, f"Scena za: {title}")
            jobs = VIDEO_MODELS[:]
            random.shuffle(jobs)
            for ep, price in jobs:
                L = next(letters)
                try:
                    url = make_video(ep, scene_url, p["motion"], c)
                    path = download(url, OUT / f"{L}.mp4", c)
                    tg_video(path, f"Video {L} · {title}")
                    key[L] = {"model": ep, "product": title, "procjena_usd": price, "url": url}
                    print(f"   ✔ {L}: gotovo")
                except Exception as e:  # noqa: BLE001
                    key[L] = {"model": ep, "product": title, "greska": str(e)[:300]}
                    print(f"   ✘ {L}: {e}")
            key[f"scena:{title}"] = {"model": scene_ep, "url": scene_url, "original": img}
    (OUT / "kljuc.json").write_text(json.dumps(key, ensure_ascii=False, indent=1))
    lines = [f"{k}: {v['model'].split('/')[1] if '/' in v['model'] else v['model']}" + (" (greška)" if "greska" in v else "")
             for k, v in key.items() if len(k) == 1]
    telegram.send("🔑 Ključ (tapni da otkriješ tek kad izabereš favorita):\n<tg-spoiler>" + "\n".join(lines) + "</tg-spoiler>")
    print("\nGOTOVO. Videi su na Telegramu i u ~/videotest; ključ je u ~/videotest/kljuc.json")


if __name__ == "__main__":
    main()
