"""AI video: rezanje na 9:16 bez razvlačenja, parovi, budžet, TikTok upload videa (bez interneta)."""
import io
import json

import httpx
import pytest
from PIL import Image

from agencija.tools import social, video


def _img(w, h):
    b = io.BytesIO()
    Image.new("RGB", (w, h), (200, 100, 50)).save(b, "JPEG")
    return b.getvalue()


@pytest.mark.parametrize("w,h", [(1024, 1024), (1600, 900), (800, 2000), (1080, 1920)])
def test_crop_tacno_9_16(w, h):
    im = Image.open(io.BytesIO(video.crop_9x16(_img(w, h))))
    assert im.size == (1080, 1920)


def test_parovi():
    assert video.is_pair_product({"title": "Leather Ankle Boot with Side Zip", "productType": "Boots"})
    assert video.is_pair_product({"title": "Gold Hoop Earrings"})
    assert not video.is_pair_product({"title": "Wooden Kaleidoscope Camera", "productType": "Baby & Toddler Toys"})


def test_budzet(monkeypatch):
    store = {}
    monkeypatch.setattr(social, "get_integration", lambda k: store.get(k))
    monkeypatch.setattr(social, "save_integration", lambda k, v: store.__setitem__(k, v))
    monkeypatch.setattr(video, "videos_today", lambda: 0)
    monkeypatch.setenv("VIDEO_MONTHLY_USD", "5")
    video._add_spend(4.0)
    with pytest.raises(video.VideoError, match="Mjesečni limit"):
        video.check_budget(1.6)
    monkeypatch.setattr(video, "videos_today", lambda: 2)
    monkeypatch.setenv("VIDEO_MONTHLY_USD", "100")
    with pytest.raises(video.VideoError, match="Dnevni limit"):
        video.check_budget(1.6)


def test_par_bez_fotografije_para_odbijen(monkeypatch):
    monkeypatch.setattr(video, "_vision", lambda content, tool, client=None: {"index": 0, "pair_found": False})
    with pytest.raises(video.VideoError, match="u paru"):
        video.pick_image({"title": "Ankle Boot", "image_urls": ["https://cdn.shopify.com/a.jpg", "https://cdn.shopify.com/b.jpg"]})


def test_tiktok_video_nacrt(tmp_path, monkeypatch):
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x" * 1000)
    seen = []

    def handler(req: httpx.Request):
        seen.append((req.method, str(req.url), dict(req.headers), req.content))
        if req.url.path.endswith("/inbox/video/init/"):
            return httpx.Response(200, json={"data": {"publish_id": "P", "upload_url": "https://upload.example/u"}, "error": {"code": "ok"}})
        return httpx.Response(201)

    c = httpx.Client(transport=httpx.MockTransport(handler))
    res = social._tiktok_video(c, "TT", f, {"text": "Hook line"}, "draft")
    init = json.loads(seen[0][3])
    assert init["source_info"] == {"source": "FILE_UPLOAD", "video_size": 1000, "chunk_size": 1000, "total_chunk_count": 1}
    assert seen[1][0] == "PUT" and seen[1][2]["content-range"] == "bytes 0-999/1000"
    assert res["publish_id"] == "P" and "Hook line" in res["note"]


def test_pad_9x16_keeps_whole_photo():
    import io
    from PIL import Image
    src = Image.new("RGB", (1000, 1000), (0, 200, 0))
    b = io.BytesIO(); src.save(b, "JPEG")
    out = Image.open(io.BytesIO(video.pad_9x16(b.getvalue())))
    assert out.size == (1080, 1920)
    # sredina je proizvod (zeleno), ništa nije odrezano po širini
    r, g, _ = out.getpixel((5, 960))
    assert g > 150 and r < 80


def test_budget_counts_failed_clips(monkeypatch):
    store = {}
    monkeypatch.setattr(video.social, "get_integration", lambda k: store.get(k))
    monkeypatch.setattr(video.social, "save_integration", lambda k, v: store.__setitem__(k, v))
    monkeypatch.setattr(video, "videos_today", lambda: 0)
    monkeypatch.setenv("VIDEO_DAILY_USD", "6")
    monkeypatch.setenv("VIDEO_DAILY_CLIPS", "4")
    c = video.clip_cost(video.VIDEO_MODELS[0][1])
    assert 1.0 < c < 2.0                      # 720p, 5 s ~ 1,55 $
    for _ in range(3):                        # tri odbijena pokušaja se plaćaju
        video.check_budget(c, clip=True)
        video._add_spend(c, clip=True)
    try:
        video.check_budget(c, clip=True)      # četvrti bi prešao 6 $ dnevno
        raise AssertionError("trebao je stati")
    except video.VideoError as e:
        assert "Dnevni limit" in str(e)
