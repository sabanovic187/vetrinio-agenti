"""Ručna proba: napravi jedan AI video za proizvod i pošalji ga na Telegram (ništa se ne objavljuje).

    docker compose exec agents python scripts/napravi_video.py "<handle proizvoda ili gid>" ["scena"] ["pokret"]
"""
import sys

from agencija import telegram
from agencija.tools import shopify, video

ref = sys.argv[1] if len(sys.argv) > 1 else "baby-wood-montessori-toys-colorful-camera-kaleidoscope-toys-rainbow-wooden-toys-for-children-early-educational-game"
scene = sys.argv[2] if len(sys.argv) > 2 else ("on a light oak children's play table in a bright Scandinavian kids' room, "
                                               "soft morning window light, wooden blocks blurred in the background")
motion = sys.argv[3] if len(sys.argv) > 3 else ("slow gentle orbit of about 15 degrees around the product, soft morning sunlight slowly moving across the "
                                               "table, the product stays whole and centred, cosy calm mood")
pid = ref if ref.startswith("gid://") else shopify.graphql(
    "store", '{ products(first: 1, query: "handle:%s") { nodes { id } } }' % ref)["products"]["nodes"][0]["id"]
try:
    r = video.produce("store", pid, scene, motion)
except video.VideoError as e:
    print("NIJE USPJELO:", e)
    telegram.send(f"🎬 Video nije napravljen: {telegram.esc(e)}")
    sys.exit(1)
telegram.send_video(r["video_path"], caption=f"Proba videa · {r['model'].split('/')[1]} · {r['scene']} · pokušaj {r['attempts']} · "
                    f"ovaj mjesec potrošeno {r['spent_month_usd']:.2f} $", silent=False)
print("GOTOVO:", r)
