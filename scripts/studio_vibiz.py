"""Studijske slike preko Vibiz Product Studija (isti stil kao probe koje je vlasnik odobrio 16.12.).

Za svaki artikal: Vibiz napravi studijsku sliku iz glavne slike artikla, AI provjeri da je proizvod isti,
nova slika se doda u Shopify kao PRVA slika artikla. Originali zasad ostaju iza nje (brišu se kasnije,
kad vlasnik pregleda rezultat: --cleanup).

    docker compose exec agents python scripts/studio_vibiz.py --limit 3            # proba na 3 artikla
    docker compose exec -d agents sh -c "python scripts/studio_vibiz.py > /media/studio_vibiz.log 2>&1"
    docker compose exec agents python scripts/studio_vibiz.py --cleanup             # skini stare glavne slike

Troši 1 Vibiz kredit po artiklu; staje kad krediti padnu ispod --reserve (zadano 20, ostaje za objave).
"""
from __future__ import annotations

import argparse
import time

from agencija import config, telegram
from agencija.tools import shopify, social, vibiz

STUDIO_NOTES = (
    "House style for the whole Vetrinio catalog: photographed in our own studio. Warm light-grey seamless paper "
    "backdrop, product standing or lying on a light natural oak tabletop, soft large window light from the left, "
    "gentle realistic contact shadow. Product must stay exactly as in the reference (shape, colors, details, "
    "number of pieces). If the reference shows several color variants, show only the first one. No text, no props.")
CATEGORIES = ("pets", "home", "electronics", "fitness", "cosmetics", "fashion", "jewellery", "toys", "baby", "arts-crafts")
DONE_KEY = "studio_vibiz"

COLL_Q = """query($q: String!, $n: Int!) {
  collections(first: 1, query: $q) { nodes { title products(first: $n, sortKey: COLLECTION_DEFAULT) { nodes {
    id title status productType
    featuredMedia { id ... on MediaImage { image { url } } }
  } } } }
}"""
ADD_MEDIA_Q = """mutation($id: ID!, $media: [CreateMediaInput!]) {
  productUpdate(product: {id: $id}, media: $media) {
    product { media(first: 30) { nodes { id alt } } }
    userErrors { field message }
  }
}"""
REORDER_Q = """mutation($id: ID!, $moves: [MoveInput!]!) {
  productReorderMedia(id: $id, moves: $moves) { job { id } mediaUserErrors { field message } }
}"""
DETACH_Q = """mutation($files: [FileUpdateInput!]!) {
  fileUpdate(files: $files) { files { id } userErrors { field message } }
}"""

CHECK_TOOL = {"name": "provjera", "description": "Da li je proizvod na novoj slici isti kao na originalu",
              "input_schema": {"type": "object", "required": ["same"], "properties": {
                  "same": {"type": "boolean"}, "why": {"type": "string"}}}}


def _img_block(url: str) -> dict:
    """Skini sliku na serveru i pošalji je modelu kao JPEG (URL-ovi .webp sa CDN-a zna da ne prođu)."""
    import base64
    import io

    import httpx
    from PIL import Image
    r = httpx.get(url, timeout=60, follow_redirects=True)
    r.raise_for_status()
    im = Image.open(io.BytesIO(r.content)).convert("RGB")
    im.thumbnail((900, 900))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                        "data": base64.b64encode(buf.getvalue()).decode()}}


def same_product(original: str, studio: str, title: str) -> tuple[bool | None, str]:
    """True/False = presuda; None = provjera nije dala odgovor (tada slika prolazi, ali se prijavi)."""
    import anthropic
    from agencija.llm_tools import call_tool
    content = [
        {"type": "text", "text": f"Artikal: {title}. Slika 1 je original dobavljača, slika 2 je nova studijska fotografija. "
                                 "Da li slika 2 prikazuje ISTI proizvod: isti oblik, boje, materijal, uzorak i dijelove? "
                                 "Druga pozadina, ugao i izostavljena osoba ili namještaj oko proizvoda su u redu. Ako original "
                                 "pokazuje više boja ili modela (varijante), dovoljno je da slika 2 tačno prikazuje jednu od njih. "
                                 "false samo ako je proizvod izmišljen, promijenjenog oblika ili s izmišljenim tekstom/logom. "
                                 "Uvijek napiši kratko obrazloženje u `why`."},
        _img_block(original), _img_block(studio)]
    for _ in range(2):
        res = call_tool(anthropic.Anthropic(), model=config.settings()["models"]["routine"], tool=CHECK_TOOL,
                        max_tokens=400, messages=[{"role": "user", "content": content}])
        if "same" in res:
            return bool(res["same"]), res.get("why", "")
    return None, "AI provjera nije odgovorila"


def pick(brand: str, per_category: int) -> list[dict]:
    out = []
    for h in CATEGORIES:
        nodes = shopify.graphql(brand, COLL_Q, {"q": f"handle:{h}", "n": per_category + 5})["collections"]["nodes"]
        if not nodes:
            continue
        prods = [p for p in nodes[0]["products"]["nodes"] if p["status"] == "ACTIVE"
                 and ((p.get("featuredMedia") or {}).get("image") or {}).get("url")]
        for p in prods[:per_category]:
            out.append({**p, "category": nodes[0]["title"]})
    # isprepleti kategorije da i djelimičan rad pokrije sve
    by: dict[str, list] = {}
    for p in out:
        by.setdefault(p["category"], []).append(p)
    mixed = []
    while any(by.values()):
        for k in list(by):
            if by[k]:
                mixed.append(by[k].pop(0))
    return mixed


def generate(s: vibiz.Session, p: dict) -> str:
    res = s.call("vibiz_generate_product_shot", {
        "productTitle": p["title"][:200], "productImageUrl": p["featuredMedia"]["image"]["url"],
        "productType": p.get("productType") or p["category"], "recipeId": "packshot_catalog.three_quarter",
        "aspectRatio": "1:1", "userNotes": STUDIO_NOTES})
    run = res.get("runId")
    if not run:
        raise vibiz.VibizError(f"Vibiz nije pokrenuo generisanje: {str(res)[:200]}")
    return run


def wait(s: vibiz.Session, run: str, timeout: float = 300) -> str:
    end = time.time() + timeout
    while time.time() < end:
        st = s.call("vibiz_generation_status", {"runId": run}, target=False)
        if st.get("status") == "completed" and st.get("imageUrl"):
            return st["imageUrl"]
        if st.get("status") in ("failed", "error", "canceled"):
            raise vibiz.VibizError(f"generisanje nije uspjelo: {st.get('statusMessage')}")
        time.sleep(6)
    raise vibiz.VibizError("generisanje traje predugo")


def attach_first(brand: str, product_id: str, url: str, title: str) -> str:
    alt = f"{title} – Vetrinio studio"[:500]
    r = shopify.graphql(brand, ADD_MEDIA_Q, {"id": product_id, "media": [
        {"originalSource": url, "mediaContentType": "IMAGE", "alt": alt}]})["productUpdate"]
    if r["userErrors"]:
        raise shopify.ShopifyError(str(r["userErrors"]))
    media = r["product"]["media"]["nodes"]
    new = next((m["id"] for m in reversed(media) if m.get("alt") == alt), media[-1]["id"])
    shopify.graphql(brand, REORDER_Q, {"id": product_id, "moves": [{"id": new, "newPosition": "0"}]})
    return new


def credits(s: vibiz.Session) -> float:
    return float(vibiz.billing(s).get("credits") or 0)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-category", type=int, default=20)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--reserve", type=float, default=20)
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--accept", nargs="*", metavar="NASLOV",
                    help="postavi već napravljene odbijene slike (bez kredita); bez naslova = sve odbijene")
    ap.add_argument("--cleanup", action="store_true", help="skini stare glavne slike kod urađenih artikala")
    a = ap.parse_args()
    brand = config.brand_slugs()[0]
    state = social.get_integration(DONE_KEY) or {"done": {}}
    done: dict = state.setdefault("done", {})

    if a.cleanup:
        n = 0
        for pid, rec in done.items():
            if rec.get("old_media") and not rec.get("cleaned"):
                shopify.graphql(brand, DETACH_Q, {"files": [{"id": rec["old_media"], "referencesToRemove": [pid]}]})
                rec["cleaned"] = True
                n += 1
        social.save_integration(DONE_KEY, state)
        print(f"Skinuto starih glavnih slika: {n}")
        return

    if a.accept is not None:
        n = 0
        for pid, rec in done.items():
            if not rec.get("rejected"):
                continue
            prod = shopify.graphql(brand, """query($id: ID!) { product(id: $id) { title
                featuredMedia { id } } }""", {"id": pid})["product"]
            if a.accept and not any(t.lower() in prod["title"].lower() for t in a.accept):
                continue
            new_id = attach_first(brand, pid, rec["rejected"], prod["title"])
            done[pid] = {"studio": rec["rejected"], "media": new_id, "old_media": prod["featuredMedia"]["id"]}
            n += 1
            print("Postavljeno:", prod["title"])
        social.save_integration(DONE_KEY, state)
        print(f"Postavljeno ranije odbijenih slika: {n}")
        return

    todo = [p for p in pick(brand, a.per_category) if p["id"] not in done]
    if a.limit:
        todo = todo[:a.limit]
    print(f"Artikala za studijsku sliku: {len(todo)}")
    made, rejected, errors, preview, unsure = 0, [], [], [], []
    with vibiz.Session(timeout=180) as s:
        for i in range(0, len(todo), a.batch):
            left = credits(s)
            if left - a.batch < a.reserve:
                print(f"Stajem: ostalo {left:.0f} kredita (rezerva {a.reserve:.0f}).")
                break
            batch = todo[i:i + a.batch]
            runs = []
            for p in batch:
                try:
                    runs.append((p, generate(s, p)))
                except vibiz.VibizError as e:
                    errors.append(f"{p['title'][:40]}: {e}")
            for p, run in runs:
                try:
                    url = wait(s, run)
                    ok, why = same_product(p["featuredMedia"]["image"]["url"], url, p["title"])
                    if ok is None:
                        unsure.append(p["title"][:50])
                    if ok is False:
                        rejected.append(f"{p['title'][:50]}: {why[:100]}")
                        done[p["id"]] = {"rejected": url, "why": why[:200]}
                        continue
                    new_id = attach_first(brand, p["id"], url, p["title"])
                    done[p["id"]] = {"studio": url, "media": new_id, "old_media": p["featuredMedia"]["id"]}
                    made += 1
                    if len(preview) < 10:
                        preview.append(url)
                    print(f"[{made}] {p['category']}: {p['title'][:60]}")
                except Exception as e:  # noqa: BLE001  jedan artikal ne smije zaustaviti ostale
                    errors.append(f"{p['title'][:40]}: {type(e).__name__}: {str(e)[:120]}")
            social.save_integration(DONE_KEY, state)
            if made and made % 40 < a.batch:
                telegram.send(f"📸 Studijske slike (Vibiz): {made} gotovo.", silent=True)
        left = credits(s)

    msg = (f"📸 <b>Studijske slike (Vibiz)</b>\nNova glavna slika: {made} artikala\n"
           f"Odbijeno na AI provjeri (proizvod nije isti): {len(rejected)}\nGreške: {len(errors)}\n"
           f"Vibiz kredita ostalo: {left:.0f}\nOriginali su zasad iza nove slike; kad pregledaš, pokreni --cleanup.")
    if unsure:
        msg += "\n\nBez AI presude (postavljeno, pogledaj):\n" + telegram.esc("\n".join(unsure[:10]))
    if rejected:
        msg += "\n\nOdbijeno:\n" + telegram.esc("\n".join(rejected[:10]))
    if errors:
        msg += "\n\nGreške:\n" + telegram.esc("\n".join(errors[:5]))
    print(msg)
    telegram.send(msg, silent=True)
    if preview:
        try:
            telegram.send_photos(preview[:10], "Nove glavne slike (Vetrinio studio)")
        except Exception as e:  # noqa: BLE001  pregled slika nije bitan za sam posao
            print("Slike na Telegram nisu poslane:", e)


if __name__ == "__main__":
    main()
