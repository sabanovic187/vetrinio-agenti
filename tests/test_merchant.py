from agencija.tools import merchant


def test_offer_id_to_shopify():
    assert merchant.shopify_product_gid("shopify_DE_15530198827259_5512") == "gid://shopify/Product/15530198827259"
    assert merchant.shopify_product_gid("nesto") is None


def test_summarize():
    prods = [
        {"offerId": "shopify_DE_1_2", "productAttributes": {"title": "A"},
         "productStatus": {"destinationStatuses": [{"approvedCountries": ["DE"]}]}},
        {"offerId": "shopify_DE_3_4", "productAttributes": {"title": "B"},
         "productStatus": {"destinationStatuses": [{"disapprovedCountries": ["DE"]}],
                           "itemLevelIssues": [{"code": "missing_gtin", "severity": "DISAPPROVED"}]}},
        {"offerId": "x", "productStatus": {}},
    ]
    s = merchant.summarize(prods)
    assert (s["approved"], s["disapproved"], s["pending"]) == (1, 1, 1)
    assert s["top_issues"][0]["code"] == "missing_gtin"
    assert s["products_with_issues"][0]["shopify_product_id"] == "gid://shopify/Product/3"
