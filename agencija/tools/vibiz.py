"""Vibiz (vibiz.ai) preko njihovog MCP servera.

Prijava: OAuth 2.1 s PKCE (MCP standard). Vlasnik se prijavi JEDNOM:
    docker compose exec agents python scripts/povezi_drustvene.py vibiz
Tokeni idu u tabelu integrations (ključ 'vibiz') i sami se obnavljaju.

MCP klijent je namjerno napisan ručno (JSON-RPC preko HTTP-a, odgovor kao JSON ili SSE),
da ne zavisimo od verzije `mcp` paketa koja se često mijenja.

Šta agencija radi s Vibizom:
  - sync_catalog(): prenosi sve Shopify proizvode u Vibiz katalog (naziv, tačna cijena, slika, link)
  - draft_post(): social agent ostavlja nacrt objave u Vibiz kalendaru; vlasnik odobrava u Vibizu
Objavljivanje uvijek odobrava vlasnik (Vibiz to sam traži).
"""
from __future__ import annotations

import base64
import hashlib
import itertools
import json
import re
import secrets
import time
from urllib.parse import urlencode, urlparse

import httpx

from .. import config

MCP_URL = config.env("VIBIZ_MCP_URL", "https://mcp.vibiz.ai/mcp?toolsets=social,workspace,creatives")
SLUG = config.env("VIBIZ_SLUG", "vetrinio-s-workspace-1797248935331947337")
REDIRECT = config.env("VIBIZ_REDIRECT_URI", "http://localhost:8765/callback")
KEY = "vibiz"
UA = {"User-Agent": "vetrinio-agenti/1.0"}


class VibizError(RuntimeError):
    pass


def _store():
    from . import social
    return social


# --- OAuth -------------------------------------------------------------------------

def _base(url: str) -> str:
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}"


def _resource() -> str:
    p = urlparse(MCP_URL)
    return f"{p.scheme}://{p.netloc}{p.path}"


def discover(c: httpx.Client) -> dict:
    """Pronađe OAuth server (RFC 9728 + RFC 8414)."""
    as_url = _base(MCP_URL)
    p = urlparse(MCP_URL)
    for u in (f"{_base(MCP_URL)}/.well-known/oauth-protected-resource{p.path}",
              f"{_base(MCP_URL)}/.well-known/oauth-protected-resource"):
        r = c.get(u, headers=UA)
        if r.status_code == 200 and r.json().get("authorization_servers"):
            as_url = r.json()["authorization_servers"][0].rstrip("/")
            break
    ap = urlparse(as_url)
    path = ap.path.rstrip("/")
    root = f"{ap.scheme}://{ap.netloc}"
    for u in (f"{root}/.well-known/oauth-authorization-server{path}", f"{root}/.well-known/openid-configuration{path}",
              f"{as_url}/.well-known/oauth-authorization-server", f"{as_url}/.well-known/openid-configuration"):
        r = c.get(u, headers=UA)
        if r.status_code == 200 and r.json().get("token_endpoint"):
            return r.json()
    raise VibizError(f"Ne mogu pronaći Vibiz OAuth server (probao {as_url}).")


def register(c: httpx.Client, meta: dict) -> dict:
    if not meta.get("registration_endpoint"):
        cid = config.env("VIBIZ_CLIENT_ID")
        if not cid:
            raise VibizError("Vibiz ne podržava automatsku registraciju; dodaj VIBIZ_CLIENT_ID u .env.")
        return {"client_id": cid, "client_secret": config.env("VIBIZ_CLIENT_SECRET")}
    r = c.post(meta["registration_endpoint"], headers=UA, json={
        "client_name": "Vetrinio agencija", "redirect_uris": [REDIRECT],
        "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
        "token_endpoint_auth_method": "none"})
    if r.status_code >= 300:
        raise VibizError(f"Registracija klijenta odbijena: {r.status_code} {r.text[:300]}")
    return r.json()


def start_login(c: httpx.Client) -> dict:
    """Vrati {url, state, verifier, meta, client} za prvi korak prijave."""
    meta = discover(c)
    client = register(c, meta)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    q = {"response_type": "code", "client_id": client["client_id"], "redirect_uri": REDIRECT,
         "code_challenge": challenge, "code_challenge_method": "S256", "state": state, "resource": _resource()}
    scopes = meta.get("scopes_supported")
    if scopes:
        q["scope"] = " ".join(s for s in scopes if s in ("openid", "profile", "email", "offline_access", "mcp")) or " ".join(scopes)
    return {"url": f"{meta['authorization_endpoint']}?{urlencode(q)}", "state": state, "verifier": verifier,
            "meta": meta, "client": client}


def _save_tokens(tok: dict, meta: dict, client: dict, old: dict | None = None) -> dict:
    if "access_token" not in tok:
        raise VibizError(f"Vibiz nije dao token: {json.dumps(tok)[:300]}")
    val = {"access_token": tok["access_token"],
           "refresh_token": tok.get("refresh_token") or (old or {}).get("refresh_token"),
           "expires_at": time.time() + int(tok.get("expires_in", 3600)),
           "token_endpoint": meta["token_endpoint"], "client_id": client["client_id"],
           "client_secret": client.get("client_secret")}
    _store().save_integration(KEY, val)
    return val


def finish_login(c: httpx.Client, login: dict, code: str) -> dict:
    data = {"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT,
            "client_id": login["client"]["client_id"], "code_verifier": login["verifier"], "resource": _resource()}
    if login["client"].get("client_secret"):
        data["client_secret"] = login["client"]["client_secret"]
    r = c.post(login["meta"]["token_endpoint"], data=data, headers=UA)
    return _save_tokens(r.json(), login["meta"], login["client"])


def token() -> str:
    it = _store().get_integration(KEY)
    if not it:
        raise VibizError("Vibiz nije povezan. Pokreni: docker compose exec agents python scripts/povezi_drustvene.py vibiz")
    if it["expires_at"] - 120 > time.time():
        return it["access_token"]
    if not it.get("refresh_token"):
        raise VibizError("Vibiz prijava je istekla. Ponovo pokreni povezi_drustvene.py vibiz.")
    data = {"grant_type": "refresh_token", "refresh_token": it["refresh_token"], "client_id": it["client_id"],
            "resource": _resource()}
    if it.get("client_secret"):
        data["client_secret"] = it["client_secret"]
    r = httpx.post(it["token_endpoint"], data=data, headers=UA, timeout=30)
    if r.status_code >= 300:
        raise VibizError(f"Obnova Vibiz tokena nije uspjela ({r.status_code}). Ponovo pokreni povezi_drustvene.py vibiz.")
    return _save_tokens(r.json(), {"token_endpoint": it["token_endpoint"]}, it, old=it)["access_token"]


# --- MCP (JSON-RPC preko HTTP-a) -------------------------------------------------------

def _parse(resp: httpx.Response, want_id: int) -> dict:
    ctype = resp.headers.get("content-type", "")
    msgs = []
    if "text/event-stream" in ctype:
        for block in resp.text.split("\n\n"):
            data = "\n".join(l[5:].lstrip() for l in block.splitlines() if l.startswith("data:"))
            if data:
                try:
                    msgs.append(json.loads(data))
                except ValueError:
                    pass
    elif resp.text.strip():
        body = resp.json()
        msgs = body if isinstance(body, list) else [body]
    for m in msgs:
        if m.get("id") == want_id:
            if "error" in m:
                raise VibizError(f"MCP greška: {m['error'].get('message', m['error'])}")
            return m["result"]
    raise VibizError(f"Vibiz nije vratio odgovor (HTTP {resp.status_code}): {resp.text[:200]}")


class Session:
    """Jedna MCP sesija; koristi se kao `with vibiz.Session() as s: s.call(...)`."""

    def __init__(self, timeout: float = 120):
        self.c = httpx.Client(timeout=timeout)
        self.ids = itertools.count(1)
        self.sid: str | None = None

    def _headers(self) -> dict:
        h = {**UA, "Authorization": f"Bearer {token()}", "Accept": "application/json, text/event-stream",
             "Content-Type": "application/json", "MCP-Protocol-Version": "2025-06-18"}
        if self.sid:
            h["Mcp-Session-Id"] = self.sid
        return h

    def _rpc(self, method: str, params: dict | None = None, notify: bool = False) -> dict | None:
        msg: dict = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        if not notify:
            msg["id"] = next(self.ids)
        for attempt in range(3):
            r = self.c.post(MCP_URL, headers=self._headers(), json=msg)
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(2 + attempt * 5)
                continue
            break
        if r.status_code == 401:
            raise VibizError("Vibiz je odbio prijavu (401). Ponovo pokreni povezi_drustvene.py vibiz.")
        if r.status_code >= 400:
            raise VibizError(f"Vibiz HTTP {r.status_code}: {r.text[:300]}")
        if "mcp-session-id" in r.headers:
            self.sid = r.headers["mcp-session-id"]
        return None if notify else _parse(r, msg["id"])

    def __enter__(self) -> "Session":
        self._rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                 "clientInfo": {"name": "vetrinio-agenti", "version": "1.0"}})
        self._rpc("notifications/initialized", notify=True)
        return self

    def __exit__(self, *exc) -> None:
        self.c.close()

    def tools(self) -> list[str]:
        return [t["name"] for t in self._rpc("tools/list")["tools"]]

    def call(self, tool: str, args: dict, target: bool = True) -> dict:
        full = {"target": {"vibiz": SLUG}, **args} if target else args
        res = self._rpc("tools/call", {"name": tool, "arguments": full})
        text = "\n".join(c.get("text", "") for c in res.get("content", []) if c.get("type") == "text")
        if res.get("isError"):
            raise VibizError(text[:500] or f"{tool} nije uspio")
        if res.get("structuredContent"):
            return res["structuredContent"]
        try:
            return json.loads(text)
        except ValueError:
            return {"text": text}


# --- Katalog -----------------------------------------------------------------------------

def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def offer_from_product(p: dict) -> dict:
    lo, hi = float(p["price_min"]), float(p["price_max"])
    price = f"{lo:.2f} EUR" if lo == hi else f"from {lo:.2f} EUR (up to {hi:.2f} EUR)"
    cat = p.get("category") or "General"
    return {"title": p["title"][:100], "priceCents": int(round(lo * 100)), "priceCurrency": "EUR",
            "imageUrl": p["image"], "scrapeUrl": f"https://vetrinio.com/products/{p['handle']}", "source": "manual",
            "description": f"{cat}. Price {price} on vetrinio.com."[:500]}


def match(offers: list[dict], products: list[dict], known: dict[str, str]) -> tuple[dict[str, dict], list[dict]]:
    """(shopify_id -> postojeća ponuda, proizvodi bez ponude). Prvo po ranije sačuvanoj vezi, pa po nazivu."""
    by_id = {o["id"]: o for o in offers}
    by_title: dict[str, dict] = {}
    for o in offers:
        by_title.setdefault(_norm(o["title"]), o)
    used: set[str] = set()
    found, missing = {}, []
    for p in products:
        o = by_id.get(known.get(p["id"], ""))
        if not o:
            t = _norm(p["title"])
            o = by_title.get(t)
            if not o:  # ručno dodane ponude imaju skraćen naziv (bez "Sizes S to XXL" i sl.)
                for k, cand in by_title.items():
                    if len(k) >= 12 and t.startswith(k) and cand["id"] not in used:
                        o = cand
                        break
        if o and o["id"] not in used:
            used.add(o["id"])
            found[p["id"]] = o
        else:
            missing.append(p)
    return found, missing


def _offer_list(res: dict) -> list[dict]:
    for k in ("offers", "items", "products", "data"):
        if isinstance(res.get(k), list):
            return [o for o in res[k] if isinstance(o, dict) and o.get("id")]
    if isinstance(res.get("text"), str):
        raise VibizError(f"Neočekivan odgovor vibiz_list_offers: {res['text'][:200]}")
    return []


def sync_catalog(products: list[dict], dry_run: bool = False, limit: int | None = None, pause: float = 0.4) -> dict:
    """Doda u Vibiz sve Shopify proizvode koji fale i ispravi cijene koje se razlikuju.

    products: [{id, title, handle, price_min, price_max, image, category}] (vidi shopify.catalog_for_vibiz)
    """
    store = _store()
    known: dict[str, str] = (store.get_integration("vibiz_offers") or {}).get("map", {})
    with Session() as s:
        offers = _offer_list(s.call("vibiz_list_offers", {}))
        found, missing = match(offers, products, known)
        changed = [(p, found[p["id"]]) for p in products if p["id"] in found
                   and int(found[p["id"]].get("priceCents") or 0) != int(round(float(p["price_min"]) * 100))]
        stats = {"shopify": len(products), "vibiz_before": len(offers), "matched": len(found),
                 "to_create": len(missing), "price_fix": len(changed), "created": 0, "updated": 0, "errors": []}
        if dry_run:
            return stats
        known.update({pid: o["id"] for pid, o in found.items()})
        for p, o in changed:
            try:
                s.call("vibiz_update_offer", {"offerId": o["id"], "priceCents": int(round(float(p["price_min"]) * 100)),
                                              "description": offer_from_product(p)["description"]})
                stats["updated"] += 1
            except VibizError as e:
                stats["errors"].append(f"{p['title'][:40]}: {e}")
            time.sleep(pause)
        for p in missing[:limit] if limit else missing:
            try:
                res = s.call("vibiz_create_offer", offer_from_product(p))
                oid = (res.get("offer") or {}).get("id")
                if oid:
                    known[p["id"]] = oid
                stats["created"] += 1
            except VibizError as e:
                stats["errors"].append(f"{p['title'][:40]}: {e}")
                if "approval" in str(e).lower():
                    break  # Vibiz je počeo tražiti odobrenje: stani, javi vlasniku
            if stats["created"] % 25 == 0:
                store.save_integration("vibiz_offers", {"map": known})
            time.sleep(pause)
    store.save_integration("vibiz_offers", {"map": known, "synced_at": time.time()})
    stats["errors"] = stats["errors"][:20]
    return stats


def draft_post(platform: str, caption: str, media_urls: list[str] | None = None) -> dict:
    """Nacrt objave u Vibiz kalendaru. NE objavljuje; vlasnik pritisne Post u Vibizu."""
    d = {"platform": platform, "caption": caption}
    if media_urls:
        d["mediaUrls"] = media_urls
    with Session() as s:
        return s.call("vibiz_draft_post", {"drafts": [d]})


def _find_num(obj, words: tuple[str, ...]):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if any(w in k.lower() for w in words) and isinstance(v, (int, float)) and not isinstance(v, bool):
                return float(v)
        for v in obj.values():
            r = _find_num(v, words)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find_num(v, words)
            if r is not None:
                return r
    return None


def _find_str(obj, words: tuple[str, ...]):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if any(w in k.lower() for w in words) and isinstance(v, str):
                return v
        for v in obj.values():
            r = _find_str(v, words)
            if r:
                return r
    return None


def billing(s: Session) -> dict:
    """{credits, plan} iz Vibiza (besplatno, samo čitanje). Prepoznaje i JSON i tekstualni odgovor."""
    res = s.call("vibiz_billing", {"vibiz": SLUG}, target=False)
    credits = _find_num(res, ("credit", "balance"))
    plan = _find_str(res, ("plan", "tier"))
    text = json.dumps(res, ensure_ascii=False) if "text" not in res else res["text"]
    if credits is None:
        m = re.search(r"([\d][\d.,]*)\s*credits?", text, re.I)
        if m:
            credits = float(m.group(1).replace(",", ""))
    if not plan:
        m = re.search(r"(\w+) plan", text, re.I)
        plan = m.group(1) if m else None
    if isinstance(plan, str) and len(plan) > 30:
        plan = None
    return {"credits": credits, "plan": plan} if credits is not None else {"credits": None, "text": text[:160]}


def posts(s: Session, status: str, limit: int = 20) -> list[dict]:
    res = s.call("vibiz_social_list_posts", {"status": status, "limit": limit})
    out = []
    for p in res.get("posts") or []:
        when = next((p.get(k) for k in ("scheduledFor", "scheduledAt", "scheduled_at", "publishAt", "publishedAt",
                                        "scheduleDate", "createdAt") if p.get(k)), None)
        out.append({"id": p.get("id"), "text": (p.get("content") or "")[:140], "status": p.get("status", status),
                    "platforms": p.get("platforms") or [], "when": when})
    return out


PLATFORMS = ("instagram", "facebook", "tiktok", "pinterest")


def draft_from_payload(brand: str, payload: dict) -> dict:
    """Pravi Vibiz nacrte iz istog payload-a koji je ranije išao u social.publish_post.

    payload: platforms, text, hashtags, images | creative_ids, link (za Pinterest), title.
    Mediji (Shopify CDN slike, AI slike i videi iz media foldera) dobijaju javni URL preko Shopify Files.
    """
    from . import social
    platforms = [p.lower() for p in (payload.get("platforms") or [payload.get("platform")]) if p]
    bad = [p for p in platforms if p not in PLATFORMS]
    if not platforms or bad:
        raise VibizError(f"platforms mora biti iz {', '.join(PLATFORMS)} (dobio {platforms}).")
    payload = social._with_ai_label(brand, payload)
    text = social.caption(payload, 2200)
    media: list[str] = [social.upload_video_to_shopify(brand, v) for v in social.resolve_videos(brand, payload)[:1]]
    if not media:
        media = [social.public_url(brand, r) for r in social.resolve_images(brand, payload)]
    drafts = []
    for p in platforms:
        cap = text
        if p == "pinterest":
            head = (payload.get("title") or "").strip()
            link = (payload.get("link") or "").strip()
            cap = "\n".join(x for x in (head, text, link) if x)[:500]
        drafts.append({"platform": p, "caption": cap, "mediaUrls": media})
    with Session() as s:
        res = s.call("vibiz_draft_post", {"drafts": drafts})
    return {"status": "draft_in_vibiz", "platforms": platforms, "media": len(media),
            "note": "Nacrt je u Vibiz kalendaru; vlasnik ga pregleda i objavi u Vibizu.", "vibiz": res}


def queue(limit: int = 40) -> dict:
    """Nacrti i zakazane objave u Vibizu (za pregled cijena i rasporeda)."""
    with Session() as s:
        return {"drafts": posts(s, "draft", limit), "scheduled": posts(s, "scheduled", limit),
                "failed": posts(s, "failed", 10)}
