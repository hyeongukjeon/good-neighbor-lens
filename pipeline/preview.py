"""Dev helper: contact sheet of SAM 3 overlays. python -m pipeline.preview L19 photo OUT.jpg [N]"""
import json
import sys

import numpy as np
from PIL import Image

from pipeline.config import CACHE
from pipeline.overlay import overlay

site, kind, out = sys.argv[1], sys.argv[2], sys.argv[3]
n = int(sys.argv[4]) if len(sys.argv) > 4 else 6
start = int(sys.argv[5]) if len(sys.argv) > 5 else 0
recs = [json.loads(l) for l in open(CACHE / "frontage" / f"{site}.jsonl", encoding="utf-8")]
recs = [r for r in recs if r["kind"] == kind][start : start + n]
tiles = []
for r in recs:
    im = Image.open(CACHE / r["path"])
    lab = np.array(Image.open(CACHE / "masks" / site / kind / f"{r['name']}.png"))
    o = overlay(im, lab)
    o.thumbnail((640, 480))
    tiles.append(o)
    print(r["name"], r["metrics"], {k: (v["n"], v["area"]) for k, v in r["classes"].items() if v["n"]})
cols = 3
w, h = 640, 480
sheet = Image.new("RGB", (w * cols, h * ((len(tiles) + cols - 1) // cols)))
for i, t in enumerate(tiles):
    sheet.paste(t, ((i % cols) * w, (i // cols) * h))
sheet.save(out)
