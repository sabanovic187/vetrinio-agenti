"""Ručna proba jeftinog formata: AI scene + slideshow, šalje se na Telegram (ništa se ne objavljuje).

    docker compose exec agents python scripts/napravi_slideshow.py ["<handle ili gid>"] ["udica"]
"""
import sys

from agencija import telegram
from agencija.tools import shopify, slideshow, video

ref = sys.argv[1] if len(sys.argv) > 1 else "baby-wood-montessori-toys-colorful-camera-kaleidoscope-toys-rainbow-wooden-toys-for-children-early-educational-game"
hook = sys.argv[2] if len(sys.argv) > 2 else "The toy camera that shows a rainbow"
scenes = ["on a light oak play table in a bright Scandinavian kids' room, soft morning window light",
          "on a cosy knitted blanket next to wooden blocks, warm late-afternoon light"]
pid = ref if ref.startswith("gid://") else shopify.graphql(
    "store", '{ products(first: 1, query: "handle:%s") { nodes { id } } }' % ref)["products"]["nodes"][0]["id"]
try:
    r = slideshow.produce("store", pid, scenes, hook)
except video.VideoError as e:
    print("NIJE USPJELO:", e)
    telegram.send(f"🎞 Slideshow nije napravljen: {telegram.esc(e)}")
    sys.exit(1)
telegram.send_video(r["video_path"], caption=f"Proba slideshowa · AI scena: {r['ai_scenes']} · "
                    f"danas potrošeno na fal.ai {r['spent_today_usd']:.2f} $", silent=False)
print("GOTOVO:", r)
