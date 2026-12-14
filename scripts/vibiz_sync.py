"""Prenos Shopify kataloga u Vibiz.

    docker compose exec agents python scripts/vibiz_sync.py --dry-run     (samo prebroji, ništa ne mijenja)
    docker compose exec agents python scripts/vibiz_sync.py --limit 10    (proba s 10 novih artikala)
    docker compose exec agents python scripts/vibiz_sync.py               (svi artikli, ~10-15 min)

Shopify se samo ČITA. U Vibizu se dodaju artikli koji fale i ispravljaju cijene koje se razlikuju od Shopify-a.
"""
from __future__ import annotations

import argparse
import json

from agencija import config
from agencija.tools import shopify, vibiz

ap = argparse.ArgumentParser()
ap.add_argument("--dry-run", action="store_true")
ap.add_argument("--limit", type=int)
ap.add_argument("--brand", default=None)
a = ap.parse_args()

brand = a.brand or config.brand_slugs()[0]
products = shopify.catalog_for_vibiz(brand)
print(f"Shopify: {len(products)} aktivnih artikala sa slikom. Šaljem u Vibiz...")
print(json.dumps(vibiz.sync_catalog(products, dry_run=a.dry_run, limit=a.limit), ensure_ascii=False, indent=2))
