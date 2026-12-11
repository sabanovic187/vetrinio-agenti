"""OpenAI slike: zahtjev, čuvanje, zaštita referenci, dnevni limit."""
import base64
import json

import httpx
import pytest

from agencija import images_openai as io

PNG = base64.b64encode(b"\x89PNG fake").decode()


def client(capture):
    def handler(req: httpx.Request):
        capture.append(req)
        if req.method == "GET":
            return httpx.Response(200, content=b"product-photo")
        return httpx.Response(200, json={"data": [{"b64_json": PNG}], "usage": {"total_tokens": 1000}})
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")


def test_generate_cuva_sliku(tmp_path):
    reqs = []
    res = io.generate("Pas na plaži", model="gpt-image-x", media_dir=tmp_path, brand="store", client=client(reqs))
    body = json.loads(reqs[0].content)
    assert reqs[0].url.path == "/v1/images/generations" and body["model"] == "gpt-image-x" and body["quality"] == "medium"
    assert reqs[0].headers["authorization"] == "Bearer sk-test"
    assert open(res["paths"][0], "rb").read() == b"\x89PNG fake"
    assert "/store/" in res["paths"][0]


def test_edit_koristi_pravu_fotografiju(tmp_path):
    reqs = []
    io.edit("Isti proizvod u parku", ["https://cdn.shopify.com/s/files/1/igracka.png"], model="m",
            media_dir=tmp_path, brand="store", client=client(reqs))
    assert reqs[0].url.host == "cdn.shopify.com" and reqs[1].url.path == "/v1/images/edits"
    assert b"product-photo" in reqs[1].content


def test_edit_odbija_tudje_adrese_i_putanje(tmp_path):
    with pytest.raises(io.ImageError):
        io.edit("x", ["https://evil.example/a.png"], model="m", media_dir=tmp_path, brand="store", client=client([]))
    with pytest.raises(io.ImageError):
        io.edit("x", ["/etc/passwd"], model="m", media_dir=tmp_path, brand="store", client=client([]))


def test_neispravni_parametri(tmp_path):
    with pytest.raises(io.ImageError):
        io.generate("x", model="m", media_dir=tmp_path, brand="store", size="9999x9999", client=client([]))
    with pytest.raises(io.ImageError):
        io.generate("x", model="m", media_dir=tmp_path, brand="store", n=10, client=client([]))


def test_alati_postuju_dnevni_limit(tmp_path, monkeypatch):
    import asyncio
    from agencija import skills_runner as sr
    monkeypatch.setattr(sr, "MEDIA_DIR", tmp_path)
    calls = []
    monkeypatch.setattr(io, "generate", lambda *a, **k: calls.append(k) or {"paths": ["x.png"]})
    gen = {t.name: t for t in sr.image_tools("store", {"max_images_per_day": 3, "image_model": "m"})}["image_generate"]
    run = lambda args: asyncio.run(gen.handler(args))
    assert not run({"prompt": "a", "n": 2}).get("is_error")          # 2
    assert run({"prompt": "b", "n": 2})["is_error"]                  # 2+2 > 3: odbijeno, OpenAI se ne zove
    assert not run({"prompt": "c"}).get("is_error")                  # 3
    assert run({"prompt": "d"})["is_error"]
    assert len(calls) == 2 and calls[0]["model"] == "m"
    assert sr.images_used("store") == 3
