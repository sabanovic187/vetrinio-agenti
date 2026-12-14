from agencija import llm
from agencija.tools import shopify


def test_product_brief_drops_variants():
    p = {"id": "gid://1", "title": "Lamp", "handle": "lamp", "status": "ACTIVE", "productType": "Home",
         "totalInventory": 5, "seo": {"title": "x" * 500},
         "variants": {"edges": [{"node": {"price": "3.07"}}, {"node": {"price": "5.00"}}]}}
    b = shopify.product_brief(p)
    assert b == {"id": "gid://1", "title": "Lamp", "handle": "lamp", "status": "ACTIVE", "type": "Home",
                 "stock": 5, "price_min": 3.07, "price_max": 5.0, "variants": 2}


def test_products_for_agent_caps_limit(monkeypatch):
    seen = {}
    monkeypatch.setattr(shopify, "list_products", lambda b, s, l: seen.setdefault("limit", l) and [])
    shopify.products_for_agent("store", None, 500)
    assert seen["limit"] == 30


def test_tool_result_truncated():
    a = llm.Agent.__new__(llm.Agent)
    a.tools = {"big": llm.Tool("big", "", {"type": "object", "properties": {}}, lambda: "x" * 100_000)}
    r = a._run_tool({"id": "1", "name": "big", "input": {}})
    assert len(r["content"]) < llm.TOOL_RESULT_MAX + 300 and "ODSJEČENO" in r["content"]
