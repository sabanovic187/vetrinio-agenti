"""Shopify Admin GraphQL API.

Pristup: app iz Shopify Dev Dashboarda + 'client credentials' token, koji se
automatski obnavlja. Čitanje rade agenti direktno; pisanje radi samo izvršilac
(actions.py) nakon Kontrolora i odobrenja.

NAPOMENA: mutacije su napisane za Admin API 2026-07. U Fazi 1 ih provjeravamo
protiv prave prodavnice (i Shopify Dev MCP-a) prije nego što ih uključimo.
"""
from __future__ import annotations

import datetime as dt
import time
from decimal import Decimal

import httpx

from .. import config

_tokens: dict[str, tuple[str, float]] = {}


class ShopifyError(RuntimeError):
    pass


def _creds(brand: str) -> tuple[str, str, str]:
    b = config.brand(brand)
    prefix = b["env_prefix"]
    cid, secret = config.env(f"{prefix}_CLIENT_ID"), config.env(f"{prefix}_CLIENT_SECRET")
    if not (cid and secret) or "TODO" in b["shop_domain"]:
        raise ShopifyError(f"Shopify za brend '{brand}' još nije povezan (domen ili {prefix}_CLIENT_ID/SECRET).")
    return b["shop_domain"], cid, secret


def _token(brand: str, force: bool = False) -> str:
    cached = _tokens.get(brand)
    if cached and not force and cached[1] > time.time() + 60:
        return cached[0]
    shop, cid, secret = _creds(brand)
    r = httpx.post(f"https://{shop}/admin/oauth/access_token", timeout=30, data={
        "grant_type": "client_credentials", "client_id": cid, "client_secret": secret})
    r.raise_for_status()
    data = r.json()
    ttl = float(data.get("expires_in") or 3600)
    _tokens[brand] = (data["access_token"], time.time() + ttl)
    return data["access_token"]


def graphql(brand: str, query: str, variables: dict | None = None) -> dict:
    shop, _, _ = _creds(brand)
    version = config.env("SHOPIFY_API_VERSION", "2026-07")
    url = f"https://{shop}/admin/api/{version}/graphql.json"
    for attempt in range(2):
        r = httpx.post(url, timeout=60, json={"query": query, "variables": variables or {}},
                       headers={"X-Shopify-Access-Token": _token(brand, force=attempt > 0)})
        if r.status_code == 401 and attempt == 0:
            continue
        r.raise_for_status()
        body = r.json()
        if body.get("errors"):
            raise ShopifyError(str(body["errors"]))
        return body["data"]
    raise ShopifyError("Shopify autorizacija nije uspjela.")


# --- Čitanje (dostupno agentima) -------------------------------------------

ORDERS_Q = """
query($q: String!, $after: String) {
  orders(first: 250, query: $q, after: $after, sortKey: CREATED_AT) {
    pageInfo { hasNextPage endCursor }
    edges { node {
      id name createdAt cancelledAt
      totalPriceSet { shopMoney { amount currencyCode } }
      totalDiscountsSet { shopMoney { amount } }
      customer { id numberOfOrders }
      lineItems(first: 50) { edges { node {
        title quantity sku
        originalTotalSet { shopMoney { amount } }
        product { id productType tags }
      } } }
    } }
  }
}"""


def orders_between(brand: str, start: dt.date, end: dt.date) -> list[dict]:
    q = f"created_at:>={start.isoformat()} created_at:<{end.isoformat()}"
    out, after = [], None
    while True:
        data = graphql(brand, ORDERS_Q, {"q": q, "after": after})["orders"]
        out += [e["node"] for e in data["edges"]]
        if not data["pageInfo"]["hasNextPage"]:
            return out
        after = data["pageInfo"]["endCursor"]


def kpi_for_day(brand: str, day: dt.date) -> dict:
    orders = [o for o in orders_between(brand, day, day + dt.timedelta(days=1)) if not o.get("cancelledAt")]
    revenue = sum(Decimal(o["totalPriceSet"]["shopMoney"]["amount"]) for o in orders)
    new_customers = sum(1 for o in orders if (o.get("customer") or {}).get("numberOfOrders") in ("1", 1))
    units: dict[str, int] = {}
    for o in orders:
        for e in o["lineItems"]["edges"]:
            n = e["node"]
            units[n["title"]] = units.get(n["title"], 0) + int(n["quantity"])
    top = sorted(units.items(), key=lambda kv: -kv[1])[:5]
    return {
        "by_category": by_category(orders),
        "day": day.isoformat(),
        "orders": len(orders),
        "revenue": float(revenue),
        "aov": float(revenue / len(orders)) if orders else 0.0,
        "new_customers": new_customers,
        "top_products": [{"title": t, "units": u} for t, u in top],
    }


PRODUCTS_Q = """
query($q: String, $after: String) {
  products(first: 100, query: $q, after: $after) {
    pageInfo { hasNextPage endCursor }
    edges { node {
      id title handle status productType vendor tags totalInventory
      seo { title description }
      variants(first: 20) { edges { node { id title sku price compareAtPrice inventoryQuantity } } }
    } }
  }
}"""


def list_products(brand: str, search: str | None = None, limit: int = 200) -> list[dict]:
    out, after = [], None
    while len(out) < limit:
        data = graphql(brand, PRODUCTS_Q, {"q": search, "after": after})["products"]
        out += [e["node"] for e in data["edges"]]
        if not data["pageInfo"]["hasNextPage"]:
            break
        after = data["pageInfo"]["endCursor"]
    return out[:limit]


def get_product(brand: str, product_id: str) -> dict:
    q = """query($id: ID!) { product(id: $id) {
        id title handle descriptionHtml productType vendor tags status
        seo { title description } onlineStoreUrl
        media(first: 10) { nodes { ... on MediaImage { image { url altText } } } }
        variants(first: 50) { edges { node { id title sku price compareAtPrice inventoryQuantity } } } } }"""
    p = graphql(brand, q, {"id": product_id})["product"]
    if p and isinstance(p.get("media"), dict):
        p["image_urls"] = [n["image"]["url"] for n in p.pop("media")["nodes"] if (n or {}).get("image")]
    return p


def by_category(orders: list[dict]) -> dict:
    """Prihod, jedinice i narudžbe po kategoriji (kategorija po Product type ili tagu, vidi settings.yaml)."""
    from ..rotation import category_of
    cats = config.settings().get("categories", {})
    out: dict[str, dict] = {}
    for o in orders:
        seen = set()
        for e in o["lineItems"]["edges"]:
            n = e["node"]
            cat = category_of(n.get("product") or {}, cats) or "nerazvrstano"
            row = out.setdefault(cat, {"revenue": 0.0, "units": 0, "orders": 0})
            row["revenue"] += float((n.get("originalTotalSet") or {}).get("shopMoney", {}).get("amount", 0))
            row["units"] += int(n["quantity"])
            if cat not in seen:
                row["orders"] += 1
                seen.add(cat)
    return {k: {**v, "revenue": round(v["revenue"], 2)} for k, v in out.items()}


# --- Pisanje (SAMO izvršilac, nakon odobrenja) ------------------------------

def update_product(brand: str, product_id: str, *, seo_title: str | None = None, seo_description: str | None = None,
                   description_html: str | None = None, tags: list[str] | None = None) -> dict:
    product: dict = {"id": product_id}
    if seo_title is not None or seo_description is not None:
        product["seo"] = {k: v for k, v in {"title": seo_title, "description": seo_description}.items() if v is not None}
    if description_html is not None:
        product["descriptionHtml"] = description_html
    if tags is not None:
        product["tags"] = tags
    m = """mutation($product: ProductUpdateInput!) { productUpdate(product: $product) {
        product { id title } userErrors { field message } } }"""
    res = graphql(brand, m, {"product": product})["productUpdate"]
    if res["userErrors"]:
        raise ShopifyError(str(res["userErrors"]))
    return res["product"]


def create_discount_code(brand: str, *, title: str, code: str, percent: float, starts_at: str,
                         ends_at: str | None = None, once_per_customer: bool = True,
                         collection_ids: list[str] | None = None) -> dict:
    items = {"collections": {"add": collection_ids}} if collection_ids else {"all": True}
    m = """mutation($d: DiscountCodeBasicInput!) { discountCodeBasicCreate(basicCodeDiscount: $d) {
        codeDiscountNode { id } userErrors { field message } } }"""
    d = {
        "title": title, "code": code, "startsAt": starts_at, "endsAt": ends_at,
        "context": {"all": "ALL"},
        "customerGets": {"value": {"percentage": round(percent / 100, 4)}, "items": items},
        "appliesOncePerCustomer": once_per_customer,
    }
    res = graphql(brand, m, {"d": d})["discountCodeBasicCreate"]
    if res["userErrors"]:
        raise ShopifyError(str(res["userErrors"]))
    return res["codeDiscountNode"]


# --- Katalog za Vibiz (samo čitanje) ------------------------------------------------

CATALOG_Q = """
query($after: String) {
  products(first: 100, after: $after, query: "status:active") {
    pageInfo { hasNextPage endCursor }
    nodes {
      id title handle
      priceRangeV2 { minVariantPrice { amount } maxVariantPrice { amount } }
      featuredMedia { preview { image { url } } }
      collections(first: 5) { nodes { handle title } }
    }
  }
}"""

CATEGORY_NAMES = {"baby": "Baby", "fashion": "Fashion", "cosmetics": "Cosmetics & beauty", "toys": "Toys",
                  "home": "Home", "arts-crafts": "Arts & crafts", "electronics": "Electronics", "fitness": "Fitness",
                  "jewellery": "Jewellery", "pets": "Pets"}


def catalog_for_vibiz(brand: str) -> list[dict]:
    """Svi aktivni proizvodi: id, naziv, handle, najniža/najviša cijena, glavna slika, kategorija."""
    out, after = [], None
    while True:
        data = graphql(brand, CATALOG_Q, {"after": after})["products"]
        for n in data["nodes"]:
            img = (((n.get("featuredMedia") or {}).get("preview") or {}).get("image") or {}).get("url")
            if not img:
                continue
            cat = next((CATEGORY_NAMES[c["handle"]] for c in n["collections"]["nodes"] if c["handle"] in CATEGORY_NAMES), None)
            pr = n["priceRangeV2"]
            out.append({"id": n["id"], "title": n["title"], "handle": n["handle"], "image": img, "category": cat,
                        "price_min": pr["minVariantPrice"]["amount"], "price_max": pr["maxVariantPrice"]["amount"]})
        if not data["pageInfo"]["hasNextPage"]:
            return out
        after = data["pageInfo"]["endCursor"]



# --- Sažeci za agente (manje tokena) ------------------------------------------------

def _strip_html(html: str) -> str:
    import re
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()


def product_brief(p: dict) -> dict:
    """Jedan red po proizvodu: bez varijanti i SEO teksta."""
    prices = [float(e["node"]["price"]) for e in (p.get("variants") or {}).get("edges", []) if e["node"].get("price")]
    return {"id": p["id"], "title": p["title"], "handle": p.get("handle"), "status": p.get("status"),
            "type": p.get("productType"), "stock": p.get("totalInventory"),
            "price_min": min(prices) if prices else None, "price_max": max(prices) if prices else None,
            "variants": len(prices)}


def products_for_agent(brand: str, search: str | None = None, limit: int = 20) -> dict:
    limit = max(1, min(int(limit or 20), 30))
    items = [product_brief(p) for p in list_products(brand, search, limit)]
    return {"count": len(items), "products": items,
            "note": "Sažetak (najviše 30). Za opis, slike i varijante jednog proizvoda koristi shopify_product."}


def product_for_agent(brand: str, product_id: str) -> dict:
    p = dict(get_product(brand, product_id) or {})
    if not p:
        return {"error": "Proizvod ne postoji."}
    p["description"] = _strip_html(p.pop("descriptionHtml", ""))[:3000]
    vs = [e["node"] for e in (p.pop("variants", None) or {}).get("edges", [])]
    p["variants"] = [{"id": v["id"], "title": v["title"], "price": v["price"], "stock": v.get("inventoryQuantity")}
                     for v in vs[:15]]
    if len(vs) > 15:
        p["variants_more"] = len(vs) - 15
    p["image_urls"] = (p.get("image_urls") or [])[:6]
    return p
