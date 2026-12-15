import io

from PIL import Image, ImageDraw

from agencija.tools import studio


def _cut(box=(100, 100, 300, 300), size=(400, 400)):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(im).rectangle(box, fill=(200, 50, 50, 255))
    return im


def test_cutout_ok_rules():
    assert studio.cutout_ok(_cut())[0]
    assert not studio.cutout_ok(_cut((0, 0, 3, 3)))[0]                       # gotovo ništa
    assert not studio.cutout_ok(_cut((0, 0, 399, 399)))[0]                   # cijela slika = pozadina nije skinuta
    assert not studio.cutout_ok(_cut((0, 0, 399, 200)))[0]                   # odsječeno na 3 ivice


def test_compose_square_centered_on_bg():
    out = studio.compose(_cut(), size=800)
    assert out.size == (800, 800)
    assert out.getpixel((5, 5)) == studio.BG
    assert out.getpixel((400, 400))[0] > 150                                  # proizvod u sredini


def test_process_product_dry_run_never_writes(monkeypatch, tmp_path):
    monkeypatch.setattr(studio, "BACKUP", tmp_path / "b")
    monkeypatch.setattr(studio, "PREVIEW", tmp_path / "p")
    buf = io.BytesIO()
    Image.new("RGB", (50, 50), (255, 255, 255)).save(buf, "JPEG")
    imgs = [{"id": f"gid://shopify/MediaImage/{i}", "alt": "", "image": {"url": f"https://cdn.shopify.com/{i}.jpg"}} for i in range(4)]
    monkeypatch.setattr(studio, "load_product", lambda b, pid: {"id": pid, "title": "Lamp", "handle": "lamp", "images": imgs,
                                                                "variant_media": {"gid://shopify/MediaImage/2"}})
    kinds = ["product", "drop", "drop", "size_chart"]
    monkeypatch.setattr(studio, "classify", lambda p, c=None: [{**m, "kind": k} for m, k in zip(imgs, kinds)])
    monkeypatch.setattr(studio, "studio_image", lambda raw: (b"jpg", ""))
    monkeypatch.setattr(studio, "side_by_side", lambda a, b: Image.new("RGB", (10, 10)))
    calls = []
    monkeypatch.setattr(studio, "replace_image", lambda *a, **k: calls.append("replace"))
    monkeypatch.setattr(studio, "remove_from_product", lambda *a, **k: calls.append("remove"))
    monkeypatch.setattr(studio.httpx.Client, "get", lambda self, url, timeout=60: type("R", (), {"content": buf.getvalue()})())
    rep = studio.process_product("store", "gid://shopify/Product/9", dry_run=True)
    assert calls == []
    # slika 2 je drop ali vezana za varijantu -> pretvara se, ne briše
    assert rep["replaced"] == 2 and rep["dropped"] == 1 and rep["size_charts"] == 1
    assert (tmp_path / "b" / "9" / "meta.json").exists()


def test_process_product_apply(monkeypatch, tmp_path):
    monkeypatch.setattr(studio, "BACKUP", tmp_path / "b")
    buf = io.BytesIO()
    Image.new("RGB", (50, 50)).save(buf, "JPEG")
    imgs = [{"id": "gid://shopify/MediaImage/1", "alt": "", "image": {"url": "https://cdn.shopify.com/1.jpg"}},
            {"id": "gid://shopify/MediaImage/2", "alt": "", "image": {"url": "https://cdn.shopify.com/2.jpg"}}]
    monkeypatch.setattr(studio, "load_product", lambda b, pid: {"id": pid, "title": "T", "handle": "t", "images": imgs, "variant_media": set()})
    monkeypatch.setattr(studio, "classify", lambda p, c=None: [{**imgs[0], "kind": "model"}, {**imgs[1], "kind": "drop"}])
    monkeypatch.setattr(studio, "studio_image", lambda raw: (None, "pozadina nije prepoznata"))
    calls = []
    monkeypatch.setattr(studio, "replace_image", lambda *a, **k: calls.append("replace"))
    monkeypatch.setattr(studio, "remove_from_product", lambda b, mid, pid: calls.append(("remove", mid)))
    monkeypatch.setattr(studio.httpx.Client, "get", lambda self, url, timeout=60: type("R", (), {"content": buf.getvalue()})())
    rep = studio.process_product("store", "gid://shopify/Product/9", dry_run=False, preview=False)
    assert calls == [("remove", "gid://shopify/MediaImage/2")]
    assert rep["kept"] == 1 and "pozadina" in rep["skipped"][0]


def test_never_leaves_product_without_images(monkeypatch, tmp_path):
    monkeypatch.setattr(studio, "BACKUP", tmp_path / "b")
    buf = io.BytesIO()
    Image.new("RGB", (50, 50)).save(buf, "JPEG")
    imgs = [{"id": f"gid://shopify/MediaImage/{i}", "alt": "", "image": {"url": f"https://cdn.shopify.com/{i}.jpg"}} for i in range(2)]
    monkeypatch.setattr(studio, "load_product", lambda b, pid: {"id": pid, "title": "T", "handle": "t", "images": imgs, "variant_media": set()})
    monkeypatch.setattr(studio, "classify", lambda p, c=None: [{**m, "kind": "drop"} for m in imgs])
    monkeypatch.setattr(studio, "studio_image", lambda raw: (b"x", ""))
    calls = []
    monkeypatch.setattr(studio, "replace_image", lambda *a, **k: calls.append("replace"))
    monkeypatch.setattr(studio, "remove_from_product", lambda *a, **k: calls.append("remove"))
    monkeypatch.setattr(studio.httpx.Client, "get", lambda self, url, timeout=60: type("R", (), {"content": buf.getvalue()})())
    rep = studio.process_product("store", "gid://shopify/Product/9", preview=False)
    assert "remove" not in calls and rep["replaced"] == 2
