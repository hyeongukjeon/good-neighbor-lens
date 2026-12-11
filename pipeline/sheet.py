"""Dev helper: contact sheet of the published (blurred) images of a site, for a privacy review.
python -m pipeline.sheet L19 [OUT.jpg]"""
import json
import sys

from PIL import Image, ImageDraw

from pipeline.config import PRIVATE, PUBLIC

site = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else str(PRIVATE / f"sheet_{site}.jpg")
ev = json.loads((PUBLIC / "evidence" / f"{site}.json").read_text())
cols, tw = 6, 300
th = 200
rows = (len(ev) + cols - 1) // cols
sheet = Image.new("RGB", (cols * tw, rows * (th + 16)), "white")
d = ImageDraw.Draw(sheet)
for i, e in enumerate(ev):
    im = Image.open(PUBLIC / "img" / site / f"{e['id']}.jpg")
    im.thumbnail((tw, th))
    x, y = (i % cols) * tw, (i // cols) * (th + 16)
    sheet.paste(im, (x, y))
    d.text((x + 3, y + th + 2), e["id"], fill="black")
sheet.save(out, quality=85)
print(out, len(ev))
