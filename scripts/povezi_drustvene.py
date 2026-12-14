"""Jednokratno povezivanje Instagrama i TikToka s agentima (OAuth).

Pokretanje na serveru:
    docker compose exec agents python scripts/povezi_drustvene.py instagram
    docker compose exec agents python scripts/povezi_drustvene.py tiktok
    docker compose exec agents python scripts/povezi_drustvene.py pinterest
    docker compose exec agents python scripts/povezi_drustvene.py google      (Merchant Center, samo čitanje)
    docker compose exec agents python scripts/povezi_drustvene.py vibiz       (Vibiz, katalog i nacrti objava)
    docker compose exec agents python scripts/povezi_drustvene.py status

Skripta ispiše link. Otvori ga u pregledniku, prijavi se na profil Vetrinio i dozvoli pristup.
Preglednik te onda vrati na vetrinio.com, a u adresi stoji ?code=... Kopiraj CIJELU adresu iz
trake preglednika i zalijepi je ovdje. Tokeni idu u bazu i sami se obnavljaju.
"""
from __future__ import annotations

import secrets
import sys
import time
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from agencija import config
from agencija.tools import social

REDIRECT = config.env("SOCIAL_REDIRECT_URI", "https://vetrinio.com/")


def _code_from(pasted: str, state: str | None = None) -> str:
    q = parse_qs(urlparse(pasted.strip()).query)
    if "error" in q:
        sys.exit(f"Prijava odbijena: {q.get('error_description', q['error'])[0]}")
    if state and q.get("state", [None])[0] != state:
        sys.exit("Adresa ne odgovara ovom pokretanju (state). Pokreni skriptu ponovo.")
    code = q.get("code", [None])[0]
    if not code:
        sys.exit("U adresi nema ?code=. Kopiraj cijelu adresu iz trake preglednika.")
    return code.split("#")[0]


def _need(*names: str) -> list[str]:
    vals = [config.env(n) for n in names]
    missing = [n for n, v in zip(names, vals) if not v]
    if missing:
        sys.exit(f"U .env nedostaje: {', '.join(missing)}. Dodaj pa pokreni: docker compose up -d")
    return vals


def instagram() -> None:
    app_id, secret = _need("INSTAGRAM_APP_ID", "INSTAGRAM_APP_SECRET")
    url = "https://www.instagram.com/oauth/authorize?" + urlencode({
        "client_id": app_id, "redirect_uri": REDIRECT, "response_type": "code", "enable_fb_login": "0",
        "force_authentication": "1",
        "scope": "instagram_business_basic,instagram_business_content_publish,instagram_business_manage_comments"})
    print("\n1) Otvori ovaj link i prijavi se na Instagram @vetrinio:\n\n" + url + "\n")
    code = _code_from(input("2) Zalijepi adresu na koju te vratio (počinje s https://vetrinio.com/?code=):\n> "))
    with httpx.Client(timeout=30) as c:
        r = c.post("https://api.instagram.com/oauth/access_token", data={
            "client_id": app_id, "client_secret": secret, "grant_type": "authorization_code",
            "redirect_uri": REDIRECT, "code": code})
        body = r.json()
        body = (body.get("data") or [body])[0]
        if "access_token" not in body:
            sys.exit(f"Instagram nije dao token: {r.text[:300]}")
        r = c.get("https://graph.instagram.com/access_token", params={
            "grant_type": "ig_exchange_token", "client_secret": secret, "access_token": body["access_token"]})
        long = r.json()
        if "access_token" not in long:
            sys.exit(f"Dugotrajni token nije uspio: {r.text[:300]}")
        me = c.get(f"{social.IG_GRAPH}/me", params={"fields": "user_id,username", "access_token": long["access_token"]}).json()
    social.save_integration("instagram", {
        "access_token": long["access_token"], "expires_at": time.time() + int(long.get("expires_in", 5184000)),
        "user_id": str(me.get("user_id") or body.get("user_id")), "username": me.get("username")})
    print(f"\nGOTOVO: Instagram @{me.get('username')} je povezan. Agenti od sada mogu objavljivati (uz tvoje odobrenje).")


def tiktok() -> None:
    key, secret = _need("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET")
    state = secrets.token_urlsafe(12)
    url = "https://www.tiktok.com/v2/auth/authorize/?" + urlencode({
        "client_key": key, "response_type": "code", "redirect_uri": REDIRECT, "state": state,
        "scope": "user.info.basic,video.upload,video.publish"})
    print("\n1) Otvori ovaj link i prijavi se na TikTok @vetrinio:\n\n" + url + "\n")
    code = _code_from(input("2) Zalijepi adresu na koju te vratio (počinje s https://vetrinio.com/?code=):\n> "), state)
    r = httpx.post(f"{social.TT_API}/oauth/token/", timeout=30, data={
        "client_key": key, "client_secret": secret, "code": code, "grant_type": "authorization_code",
        "redirect_uri": REDIRECT})
    body = r.json()
    if "access_token" not in body:
        sys.exit(f"TikTok nije dao token: {body.get('error_description') or r.text[:300]}")
    social.save_integration("tiktok", {
        "access_token": body["access_token"], "refresh_token": body["refresh_token"],
        "expires_at": time.time() + int(body.get("expires_in", 86400)), "open_id": body.get("open_id"),
        "scope": body.get("scope")})
    mode = (config.env("TIKTOK_POST_MODE") or "draft")
    print(f"\nGOTOVO: TikTok je povezan (način objave: {mode}).")


def pinterest() -> None:
    app_id, secret = _need("PINTEREST_APP_ID", "PINTEREST_APP_SECRET")
    state = secrets.token_urlsafe(12)
    url = "https://www.pinterest.com/oauth/?" + urlencode({
        "client_id": app_id, "redirect_uri": REDIRECT, "response_type": "code", "state": state,
        "scope": "boards:read,boards:write,pins:read,pins:write,user_accounts:read"})
    print("\n1) Otvori ovaj link i prijavi se na Pinterest Vetrinio:\n\n" + url + "\n")
    code = _code_from(input("2) Zalijepi adresu na koju te vratio (počinje s https://vetrinio.com/?code=):\n> "), state)
    r = httpx.post(f"{social.PIN_API}/oauth/token", timeout=30, auth=(app_id, secret), data={
        "grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT})
    body = r.json()
    if "access_token" not in body:
        sys.exit(f"Pinterest nije dao token: {body.get('message') or r.text[:300]}")
    me = httpx.get(f"{social.PIN_API}/user_account", timeout=30,
                   headers={"Authorization": f"Bearer {body['access_token']}"}).json()
    social.save_integration("pinterest", {
        "access_token": body["access_token"], "refresh_token": body.get("refresh_token"),
        "expires_at": time.time() + int(body.get("expires_in", 2592000)), "username": me.get("username")})
    print(f"\nGOTOVO: Pinterest {me.get('username') or ''} je povezan.")


def google() -> None:
    from agencija.tools import merchant
    cid, secret = _need("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET")
    _need("MERCHANT_ID")
    state = secrets.token_urlsafe(12)
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": cid, "redirect_uri": REDIRECT, "response_type": "code", "scope": merchant.SCOPE,
        "access_type": "offline", "prompt": "consent", "state": state})
    print("\n1) Otvori ovaj link i prijavi se kao vetrinio.shop@gmail.com:\n\n" + url + "\n")
    code = _code_from(input("2) Zalijepi adresu na koju te vratio (počinje s https://vetrinio.com/?state=...):\n> "), state)
    r = httpx.post(merchant.TOKEN_URL, timeout=30, data={"client_id": cid, "client_secret": secret, "code": code,
                                                         "grant_type": "authorization_code", "redirect_uri": REDIRECT})
    body = r.json()
    if "refresh_token" not in body:
        sys.exit(f"Google nije dao refresh token: {body.get('error_description') or r.text[:300]}")
    social.save_integration("google", {"refresh_token": body["refresh_token"], "access_token": body.get("access_token"),
                                       "expires_at": time.time() + int(body.get("expires_in", 3600))})
    s = merchant.issues(limit=0)
    print(f"\nGOTOVO: Merchant Center je povezan. Proizvoda: {s['total']} (odobreno {s['approved']}, "
          f"odbijeno {s['disapproved']}, na čekanju {s['pending']}).")


def vibiz() -> None:
    """Vibiz MCP: OAuth s PKCE. Preglednik te vrati na localhost (stranica se NEĆE otvoriti, to je u redu)."""
    from agencija.tools import vibiz as vz
    with httpx.Client(timeout=30) as c:
        try:
            login = vz.start_login(c)
        except vz.VibizError as e:
            sys.exit(str(e))
        print("\n1) Otvori ovaj link, prijavi se u Vibiz i klikni Allow / Dozvoli:\n\n" + login["url"] + "\n")
        print("   Preglednik će te poslati na http://localhost:8765/... i pokazati grešku 'ne može se otvoriti'.")
        print("   To je normalno. Kopiraj CIJELU adresu iz trake preglednika.\n")
        code = _code_from(input("2) Zalijepi adresu ovdje:\n> "), login["state"])
        try:
            vz.finish_login(c, login, code)
        except vz.VibizError as e:
            sys.exit(str(e))
    with vz.Session() as s:
        names = s.tools()
    print(f"\nGOTOVO: Vibiz je povezan ({len(names)} alata dostupno).")
    print("Sljedeće: docker compose exec agents python scripts/vibiz_sync.py --dry-run")


def status() -> None:
    for k in ("instagram", "tiktok", "pinterest", "google", "vibiz"):
        v = social.get_integration(k)
        if not v:
            print(f"{k}: nije povezan")
        else:
            days = (v.get("expires_at", 0) - time.time()) / 86400
            print(f"{k}: povezan{' @' + v['username'] if v.get('username') else ''} (token važi još {days:.1f} dana; obnavlja se sam)")


if __name__ == "__main__":
    {"instagram": instagram, "tiktok": tiktok, "pinterest": pinterest, "google": google, "vibiz": vibiz, "status": status}.get(
        (sys.argv[1:] or ["status"])[0], status)()
