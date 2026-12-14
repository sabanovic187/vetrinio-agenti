import io
import shutil
import subprocess

import pytest
from PIL import Image

from agencija.tools import slideshow, video


def _img(color):
    b = io.BytesIO()
    Image.new("RGB", (900, 900), color).save(b, "JPEG")
    return video.crop_9x16(b.getvalue())


def test_price_text():
    p = {"variants": {"edges": [{"node": {"price": "12.90"}}, {"node": {"price": "9.45"}}]}}
    assert slideshow._price_text(p) == "from 9,45 €"
    assert slideshow._price_text({"variants": {"edges": [{"node": {"price": "18.97"}}]}}) == "18,97 €"
    assert slideshow._price_text({}) is None


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="nema ffmpeg")
def test_render(tmp_path):
    out = slideshow.render([_img((200, 150, 120)), _img((120, 150, 200))], "A hook that stops the thumb",
                           tmp_path / "s.mp4", "9,45 €")
    info = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0",
                           str(out)], capture_output=True, text=True).stdout.strip()
    assert info.startswith("1080,1920")
