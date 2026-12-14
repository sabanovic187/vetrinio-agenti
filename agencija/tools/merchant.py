"""Google Merchant Center (Merchant API, samo čitanje): stanje proizvoda i problemi koje Google prijavljuje.

Povezivanje (jednom): scripts/povezi_drustvene.py google  ->  refresh token u tabeli integrations.
Env: GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, MERCHANT_ID (Merchant Center ID, npr. 5932349088).
Scope: https://www.googleapis.com/auth/content (Merchant API traži ovaj scope; mi ga koristimo samo za čitanje,
sve izmjene proizvoda idu preko Shopifyja i tvog odobrenja).
"""
from __future__ import annotations

import collections
import re
import time

import httpx

from .. import config
from . import social

API = "https://merchantapi.googleapis.com/products/v1"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/content"


class MerchantError(RuntimeError):
    pass


def _token(c: httpx.Client) -> str:
    tok = social.get_integration("google")
    if not tok or not tok.get("refresh_token"):
        raise MerchantError("Google Merchant Center nije povezan. Pokreni: docker compose exec agents python "
                            "scripts/povezi_drustvene.py google")
    if tok.get("access_token") and tok.get("expires_at", 0) - time.time() > 120:
        return tok["access_token"]
    r = c.post(TOKEN_URL, data={"client_id": config.env("GOOGLE_CLIENT_ID"), "client_secret": config.env("GOOGLE_CLIENT_SECRET"),
                                "refresh_token": tok["refresh_token"], "grant_type": "refresh_token"})
    if r.status_code >= 400:
        raise MerchantError(f"Google token nije obnovljen: {r.text[:200]}")
    body = r.json()
    tok = {**tok, "access_token": body["access_token"], "expires_at": time.time() + int(body.get("expires_in", 3600))}
    social.save_integration("google", tok)
    return tok["access_token"]


def shopify_product_gid(offer_id: str) -> str | None:
    """Shopify Google kanal koristi offerId 'shopify_<ZEMLJA>_<productId>_<variantId>'."""
    m = re.match(r"shopify_[A-Za-z]{2}_(\d+)_(\d+)", offer_id or "")
    return f"gid://shopify/Product/{m.group(1)}" if m else None


def list_products(max_pages: int = 20, http: httpx.Client | None = None) -> list[dict]:
    mid = config.env("MERCHANT_ID")
    if not mid:
        raise MerchantError("MERCHANT_ID nije podešen u .env.")
    c = http or httpx.Client(timeout=60)
    headers = {"Authorization": f"Bearer {_token(c)}"}
    out, page = [], None
    for _ in range(max_pages):
        params = {"pageSize": 1000}
        if page:
            params["pageToken"] = page
        r = c.get(f"{API}/accounts/{mid}/products", headers=headers, params=params)
        if r.status_code >= 400:
            raise MerchantError(f"Merchant API greška {r.status_code}: {r.text[:300]}")
        body = r.json()
        out += body.get("products") or []
        page = body.get("nextPageToken")
        if not page:
            break
    return out


def summarize(products: list[dict], limit: int = 50) -> dict:
    """Sažetak za agente: koliko je odobreno/odbijeno, najčešći problemi i lista proizvoda s problemima."""
    approved = disapproved = pending = 0
    by_code: collections.Counter = collections.Counter()
    items = []
    for p in products:
        st = p.get("productStatus") or {}
        dests = st.get("destinationStatuses") or []
        if any(d.get("disapprovedCountries") for d in dests):
            disapproved += 1
        elif any(d.get("approvedCountries") for d in dests):
            approved += 1
        else:
            pending += 1
        issues = st.get("itemLevelIssues") or []
        if not issues:
            continue
        for i in issues:
            by_code[(i.get("code"), i.get("severity"))] += 1
        if len(items) < limit:
            attrs = p.get("productAttributes") or p.get("attributes") or {}
            items.append({
                "offer_id": p.get("offerId"), "shopify_product_id": shopify_product_gid(p.get("offerId", "")),
                "title": attrs.get("title"),
                "issues": [{"code": i.get("code"), "severity": i.get("severity"), "attribute": i.get("attribute"),
                            "description": i.get("description"), "detail": i.get("detail")} for i in issues][:6]})
    return {"total": len(products), "approved": approved, "disapproved": disapproved, "pending": pending,
            "top_issues": [{"code": c, "severity": s, "count": n} for (c, s), n in by_code.most_common(15)],
            "products_with_issues": items}


def issues(limit: int = 50) -> dict:
    return summarize(list_products(), limit)
