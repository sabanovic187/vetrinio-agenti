"""Studijske slike proizvoda (vidi agencija/tools/studio.py).

    # 1) proba BEZ promjena u prodavnici: 10 artikala, prije/poslije stiže na Telegram
    docker compose exec agents python scripts/studio_slike.py --pilot

    # 2) ista proba, ali stvarno zamijeni slike na tih 10 artikala
    docker compose exec agents python scripts/studio_slike.py --pilot --apply

    # 3) svi artikli (radi u pozadini oko 3-5 sati; napredak stiže na Telegram, preskače već urađene)
    docker compose exec -d agents sh -c "python scripts/studio_slike.py --all --apply > /media/studio_log.txt 2>&1"

    # vraćanje originala
    docker compose exec agents python scripts/studio_slike.py --restore gid://shopify/Product/123
    docker compose exec agents python scripts/studio_slike.py --restore-all
"""
from __future__ import annotations

import argparse
import json
import time

from agencija import config, telegram
from agencija.tools import shopify, social, studio

ap = argparse.ArgumentParser()
ap.add_argument("--pilot", action="store_true", help="10 artikala, po jedan iz svake kategorije")
ap.add_argument("--all", action="store_true")
ap.add_argument("--product", action="append", default=[])
ap.add_argument("--apply", action="store_true", help="bez ovoga se ništa ne mijenja u prodavnici")
ap.add_argument("--limit", type=int)
ap.add_argument("--restore")
ap.add_argument("--restore-all", action="store_true")
a = ap.parse_args()
brand = config.brand_slugs()[0]
DONE_KEY = "studio_done"


def all_ids() -> list[str]:
    return [p["id"] for p in shopify.catalog_for_vibiz(brand)]


if a.restore or a.restore_all:
    ids = [a.restore] if a.restore else [f"gid://shopify/Product/{d.name}" for d in studio.BACKUP.iterdir() if d.is_dir()]
    for pid in ids:
        print(studio.restore(brand, pid))
    if a.restore_all:
        social.save_integration(DONE_KEY, {"ids": []})
    raise SystemExit(0)

if a.pilot:
    ids = studio.pick_pilot(brand)
elif a.all:
    ids = all_ids()
else:
    ids = a.product
if not ids:
    raise SystemExit("Nema artikala: koristi --pilot, --all ili --product <gid>.")

done = set((social.get_integration(DONE_KEY) or {}).get("ids") or [])
if a.all:
    ids = [i for i in ids if i not in done]
if a.limit:
    ids = ids[:a.limit]

mode = "ZAMJENA" if a.apply else "PROBA (bez promjena)"
print(f"{mode}: {len(ids)} artikala")
if a.all and a.apply:
    telegram.send(f"📸 Studijske slike: krećem na {len(ids)} artikala.", silent=True)

tot = {"replaced": 0, "dropped": 0, "kept": 0, "size_charts": 0, "errors": 0}
problems, previews = [], []
t0 = time.time()
for n, pid in enumerate(ids, 1):
    try:
        rep = studio.process_product(brand, pid, dry_run=not a.apply, preview=a.pilot)
    except Exception as e:  # noqa: BLE001  jedan pokvaren artikal ne smije zaustaviti ostale
        tot["errors"] += 1
        problems.append(f"{pid}: {type(e).__name__}: {str(e)[:120]}")
        print("GREŠKA", pid, e)
        continue
    for k in ("replaced", "dropped", "kept", "size_charts"):
        tot[k] += rep[k]
    if rep["skipped"]:
        problems.append(f"{rep['title'][:50]}: " + "; ".join(rep["skipped"][:3]))
    previews += rep["previews"][:1]
    if a.apply:
        done.add(pid)
        if n % 10 == 0 or n == len(ids):
            social.save_integration(DONE_KEY, {"ids": sorted(done)})
    print(f"[{n}/{len(ids)}] {rep['title'][:60]}: zamijenjeno {rep['replaced']}, skinuto {rep['dropped']}, "
          f"ostavljeno {rep['kept']}, tabela {rep['size_charts']}")
    if a.all and a.apply and n % 100 == 0:
        mins = (time.time() - t0) / 60
        telegram.send(f"📸 Studijske slike: {n}/{len(ids)} gotovo ({mins:.0f} min).", silent=True)

summary = (f"📸 <b>Studijske slike – {mode}</b>\nArtikala: {len(ids)}\nZamijenjeno slika: {tot['replaced']}\n"
           f"Skinuto (kolaži, reklamni tekst): {tot['dropped']}\nOstavljeno original (izrezivanje nije bilo čisto): {tot['kept']}\n"
           f"Tabele veličina zadržane: {tot['size_charts']}\nGreške: {tot['errors']}")
if problems:
    summary += "\n\nZa pregled:\n" + telegram.esc("\n".join(problems[:15]))
print(summary)
try:
    telegram.send(summary, silent=True)
    for i in range(0, len(previews), 10):
        telegram.send_photos(previews[i:i + 10], "Lijevo original, desno studijska verzija" if i == 0 else "")
except Exception as e:  # noqa: BLE001
    print("Telegram:", e)
print(json.dumps(tot))
