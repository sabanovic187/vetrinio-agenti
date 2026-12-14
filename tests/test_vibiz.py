import json

import httpx
import pytest

from agencija.tools import vibiz


def P(pid, title, lo, hi=None, handle="h"):
    return {"id": pid, "title": title, "handle": handle, "price_min": str(lo), "price_max": str(hi or lo),
            "image": "https://cdn/x.webp", "category": "Pets"}


def test_offer_from_product_price_range():
    o = vibiz.offer_from_product(P("1", "Dog Boots", 16.75, 23.71, "boots"))
    assert o["priceCents"] == 1675 and o["priceCurrency"] == "EUR"
    assert "from 16.75 EUR (up to 23.71 EUR)" in o["description"]
    assert o["scrapeUrl"] == "https://vetrinio.com/products/boots"
    assert vibiz.offer_from_product(P("2", "Ball", 30.78))["description"].endswith("Price 30.78 EUR on vetrinio.com.")


def test_match_by_known_title_and_prefix():
    offers = [{"id": "a", "title": "Floral Print Long Sleeve Work Blouse", "priceCents": 2096},
              {"id": "b", "title": "Wrapped Knit Top", "priceCents": 3988},
              {"id": "c", "title": "Something Else", "priceCents": 100}]
    prods = [P("s1", "Floral Print Long Sleeve Work Blouse, Sizes S to XXL", 20.96),
             P("s2", "Wrapped Knit Top, Sizes S to L", 39.88),
             P("s3", "Brand New Thing", 5),
             P("s4", "Renamed in Shopify", 1)]
    found, missing = vibiz.match(offers, prods, {"s4": "c"})
    assert found["s1"]["id"] == "a" and found["s2"]["id"] == "b" and found["s4"]["id"] == "c"
    assert [p["id"] for p in missing] == ["s3"]


def test_match_never_reuses_offer():
    offers = [{"id": "a", "title": "Sofa Cover", "priceCents": 1}]
    found, missing = vibiz.match(offers, [P("1", "Sofa Cover", 1), P("2", "Sofa Cover", 1)], {})
    assert len(found) == 1 and len(missing) == 1


def test_parse_sse_and_json():
    sse = httpx.Response(200, headers={"content-type": "text/event-stream"},
                         text='event: message\ndata: {"jsonrpc":"2.0","id":3,"result":{"ok":1}}\n\n')
    assert vibiz._parse(sse, 3) == {"ok": 1}
    js = httpx.Response(200, json={"jsonrpc": "2.0", "id": 4, "error": {"message": "nope"}})
    with pytest.raises(vibiz.VibizError):
        vibiz._parse(js, 4)


class FakeSession:
    def __init__(self, offers):
        self.offers, self.calls = offers, []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def call(self, tool, args):
        self.calls.append((tool, args))
        if tool == "vibiz_list_offers":
            return {"offers": self.offers}
        if tool == "vibiz_create_offer":
            return {"ok": True, "offer": {"id": "new-" + args["title"]}}
        return {"ok": True}


def test_sync_creates_missing_and_fixes_prices(monkeypatch):
    store = {}
    monkeypatch.setattr(vibiz, "_store", lambda: type("S", (), {
        "get_integration": staticmethod(lambda k: store.get(k)),
        "save_integration": staticmethod(lambda k, v: store.__setitem__(k, v))}))
    fake = FakeSession([{"id": "a", "title": "Dog Boots", "priceCents": 999}])
    monkeypatch.setattr(vibiz, "Session", lambda: fake)
    st = vibiz.sync_catalog([P("1", "Dog Boots", 16.75), P("2", "Cat Mat", 5)], pause=0)
    assert st["created"] == 1 and st["updated"] == 1
    upd = next(a for t, a in fake.calls if t == "vibiz_update_offer")
    assert upd["offerId"] == "a" and upd["priceCents"] == 1675
    assert store["vibiz_offers"]["map"] == {"1": "a", "2": "new-Cat Mat"}


def test_sync_dry_run_changes_nothing(monkeypatch):
    monkeypatch.setattr(vibiz, "_store", lambda: type("S", (), {
        "get_integration": staticmethod(lambda k: None), "save_integration": staticmethod(lambda k, v: 1 / 0)}))
    fake = FakeSession([])
    monkeypatch.setattr(vibiz, "Session", lambda: fake)
    st = vibiz.sync_catalog([P("1", "A thing", 1)], dry_run=True)
    assert st["to_create"] == 1 and [t for t, _ in fake.calls] == ["vibiz_list_offers"]


class BillSession:
    def __init__(self, res):
        self.res = res

    def call(self, tool, args, target=True):
        assert target is False and args == {"vibiz": vibiz.SLUG}
        return self.res


def test_billing_formats():
    assert vibiz.billing(BillSession({"text": "Billing for x: 211.91 credits, Pro plan. Not enough..."})) == {"credits": 211.91, "plan": "Pro"}
    assert vibiz.billing(BillSession({"ok": True, "billing": {"creditBalance": 50, "planName": "Pro"}})) == {"credits": 50.0, "plan": "Pro"}
    assert vibiz.billing(BillSession({"text": "nešto drugo"}))["credits"] is None
