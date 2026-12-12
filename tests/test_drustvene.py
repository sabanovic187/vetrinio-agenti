"""Objavljivanje na Instagram i TikTok: URL-ovi slika, opis, zakazivanje, API pozivi (bez interneta)."""
import datetime as dt
import json
import time

import httpx
import pytest

from agencija.tools import social

CDN = "https://cdn.shopify.com/s/files/1/0846/0625/5355/files/Sabc.webp?v=1"


@pytest.fixture
def tokens(monkeypatch):
    store = {"instagram": {"access_token": "IG", "user_id": "178", "expires_at": time.time() + 50 * 86400},
             "tiktok": {"access_token": "TT", "refresh_token": "R", "expires_at": time.time() + 3600}}
    monkeypatch.setattr(social, "get_integration", lambda k: store.get(k))
    monkeypatch.setattr(social, "save_integration", lambda k, v: store.__setitem__(k, v))
    monkeypatch.setattr(social.time, "sleep", lambda s: None)
    return store


def test_tiktok_dobija_verifikovan_domen():
    assert social.for_tiktok("store", CDN) == "https://vetrinio.com/cdn/shop/files/Sabc.webp?v=1"


def test_strani_url_odbijen():
    with pytest.raises(social.SocialError):
        social.public_url("store", "https://evil.example.com/x.jpg")


def test_lokalna_slika_van_media_foldera_odbijena(tmp_path):
    f = tmp_path / "x.png"
    f.write_bytes(b"x")
    with pytest.raises(social.SocialError):
        social.upload_to_shopify("store", f)


def test_opis_dodaje_hashtagove_bez_duplikata():
    c = social.caption({"text": "Cozy gifts #gifts", "hashtags": ["gifts", "#vetrinio"]}, 2200)
    assert c == "Cozy gifts #gifts\n\n#vetrinio"


def test_zakazivanje():
    now = dt.datetime(2026, 12, 12, 12, 0, tzinfo=dt.timezone.utc)
    assert social.scheduled_in_future({"scheduled_at": "2026-12-12T18:00:00+01:00"}, now)
    assert not social.scheduled_in_future({"scheduled_at": "2026-12-12T12:02:00+00:00"}, now)
    assert not social.scheduled_in_future({}, now)


def test_instagram_karusel(tokens):
    calls = []

    def handler(req: httpx.Request):
        calls.append((req.method, req.url.path, dict(req.url.params)))
        p = req.url.path
        if p.endswith("/media") and "children" in req.url.params:
            return httpx.Response(200, json={"id": "CAR"})
        if p.endswith("/media"):
            return httpx.Response(200, json={"id": f"C{len(calls)}"})
        if p.endswith("/media_publish"):
            return httpx.Response(200, json={"id": "M1"})
        if req.url.params.get("fields") == "status_code":
            return httpx.Response(200, json={"status_code": "FINISHED"})
        if req.url.params.get("fields") == "permalink":
            return httpx.Response(200, json={"permalink": "https://instagram.com/p/x"})
        return httpx.Response(404, json={"error": {"message": "?"}})

    c = httpx.Client(transport=httpx.MockTransport(handler))
    res = social.publish_instagram("store", {"text": "Hi", "images": [CDN, CDN]}, client=c)
    assert res["permalink"] == "https://instagram.com/p/x"
    car = [x for x in calls if x[2].get("media_type") == "CAROUSEL"][0]
    assert car[2]["caption"] == "Hi" and car[1] == "/v23.0/178/media"
    assert all(x[2]["access_token"] == "IG" for x in calls)


def test_tiktok_nacrt(tokens, monkeypatch):
    monkeypatch.delenv("TIKTOK_POST_MODE", raising=False)
    sent = []

    def handler(req: httpx.Request):
        sent.append(json.loads(req.content))
        assert req.headers["authorization"] == "Bearer TT"
        return httpx.Response(200, json={"data": {"publish_id": "P1"}, "error": {"code": "ok"}})

    c = httpx.Client(transport=httpx.MockTransport(handler))
    res = social.publish_tiktok("store", {"text": "Gift ideas", "images": [CDN]}, client=c)
    b = sent[0]
    assert res["publish_id"] == "P1" and res["mode"] == "draft"
    assert b["post_mode"] == "MEDIA_UPLOAD" and b["media_type"] == "PHOTO"
    assert b["source_info"]["photo_images"] == ["https://vetrinio.com/cdn/shop/files/Sabc.webp?v=1"]


def test_tiktok_obnavlja_token(tokens, monkeypatch):
    tokens["tiktok"]["expires_at"] = time.time() - 10
    monkeypatch.setenv("TIKTOK_CLIENT_KEY", "k")
    monkeypatch.setenv("TIKTOK_CLIENT_SECRET", "s")

    def handler(req: httpx.Request):
        if req.url.path.endswith("/oauth/token/"):
            return httpx.Response(200, json={"access_token": "NEW", "refresh_token": "R2", "expires_in": 86400})
        return httpx.Response(200, json={"data": {"publish_id": "P"}, "error": {"code": "ok"}})

    c = httpx.Client(transport=httpx.MockTransport(handler))
    social.publish_tiktok("store", {"text": "x", "images": [CDN]}, client=c)
    assert tokens["tiktok"]["access_token"] == "NEW" and tokens["tiktok"]["refresh_token"] == "R2"


def test_publish_bez_povezane_platforme():
    with pytest.raises(social.SocialError, match="facebook"):
        social.publish("store", {"platforms": ["facebook"], "images": [CDN]})


def test_pinterest_pin_na_tabli_kategorije(tokens):
    tokens["pinterest"] = {"access_token": "PT", "refresh_token": "R", "expires_at": time.time() + 20 * 86400}
    seen = []

    def handler(req: httpx.Request):
        assert req.headers["authorization"] == "Bearer PT"
        seen.append((req.method, req.url.path, json.loads(req.content) if req.content else None))
        if req.url.path.endswith("/boards") and req.method == "GET":
            return httpx.Response(200, json={"items": [{"id": "B1", "name": "Toys & Kids"}]})
        if req.url.path.endswith("/pins"):
            return httpx.Response(201, json={"id": "P9"})
        return httpx.Response(404, json={"message": "?"})

    c = httpx.Client(transport=httpx.MockTransport(handler))
    res = social.publish_pinterest("store", {"title": "Wooden camera toy", "text": "Rainbow fun", "category": "toys",
                                             "link": "https://vetrinio.com/products/x", "images": [CDN]}, client=c)
    pin = seen[-1][2]
    assert res["pin_id"] == "P9" and pin["board_id"] == "B1" and pin["link"] == "https://vetrinio.com/products/x"
    assert pin["media_source"] == {"source_type": "image_url", "url": CDN}


def test_pinterest_link_samo_na_prodavnicu(tokens):
    tokens["pinterest"] = {"access_token": "PT", "refresh_token": "R", "expires_at": time.time() + 20 * 86400}
    c = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"items": []})))
    with pytest.raises(social.SocialError, match="prodavnicu"):
        social.publish_pinterest("store", {"text": "x", "images": [CDN], "link": "https://evil.example.com"}, client=c)


def test_zbirna_poruka_mnozina():
    from agencija import jobs
    assert jobs._plural(1, ("objava", "objave", "objava")) == "1 objava"
    assert jobs._plural(3, ("objava", "objave", "objava")) == "3 objave"
    assert jobs._plural(12, ("objava", "objave", "objava")) == "12 objava"


def test_citljiv_prijedlog_seo_paket():
    from agencija import actions
    t = actions.pretty_payload("shopify.update_product_seo", {"items": [
        {"product_id": f"gid://x/{i}", "seo_title": f"Naslov {i}", "seo_description": "<p>Opis</p>"} for i in range(7)]})
    assert "Proizvoda:</b> 7" in t and "Naslov 0" in t and "još 2" in t and "gid://" not in t


def test_nepovezan_kanal_i_izmisljena_radnja_ne_idu_vlasniku(monkeypatch):
    from agencija import actions
    monkeypatch.delenv("KLAVIYO_MCP_TOKEN", raising=False)
    r = actions.propose("store", "email", "email.change_flow", {}, "x")
    assert r["status"] == "not_connected" and r["action_id"] is None
    r = actions.propose("store", "email", "email.read_check", {}, "x")
    assert r["status"] == "unknown_type"
