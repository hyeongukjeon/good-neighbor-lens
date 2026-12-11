"""Step 2: street frontage segmentation with SAM 3 text prompts.

For every ingested photo and sampled video frame of a site, run SAM 3 once per
text prompt (vision features are computed once per image), then store
  * cache/masks/<site>/<kind>/<name>.png   label map (value = prompt index + 1)
  * cache/frontage/<site>.jsonl           per-image instances, area shares, metrics
Usage: python -m pipeline.frontage L19 [L06 ...] [--limit N] [--kind photos|frames|both]
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from PIL import Image
from transformers import Sam3Model, Sam3Processor

from pipeline.config import CACHE

# order = paint order for the label map (later wins); value = index + 1
PROMPTS = [
    "sidewalk",
    "building",
    "wall",
    "window",
    "glass curtain wall",
    "fence",
    "security gate",
    "shrub",
    "street tree",
    "bench",
    "air conditioner outdoor unit",
    "cooling tower",
    "generator",
    "person",
]
THRESH = {
    "default": 0.4,
    "fence": 0.5,
    "security gate": 0.5,
    "bench": 0.5,
    "air conditioner outdoor unit": 0.5,
    "cooling tower": 0.55,
    "generator": 0.55,
}
EQUIPMENT = ("air conditioner outdoor unit", "cooling tower", "generator")
MODEL_ID = "facebook/sam3"


class Segmenter:
    def __init__(self) -> None:
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.dtype = torch.bfloat16 if self.device == "cuda" else torch.float32
        self.processor = Sam3Processor.from_pretrained(MODEL_ID)
        self.model = Sam3Model.from_pretrained(MODEL_ID, torch_dtype=self.dtype).to(self.device).eval()
        tok = self.processor(text=PROMPTS, return_tensors="pt", padding=True)
        self.text = {k: v.to(self.device) for k, v in tok.items() if k in ("input_ids", "attention_mask")}

    @torch.inference_mode()
    def __call__(self, image: Image.Image, prompts: list[str] = PROMPTS) -> dict:
        inputs = self.processor(images=image, return_tensors="pt")
        pv = inputs["pixel_values"].to(self.device, self.dtype)
        vision = self.model.get_vision_features(pixel_values=pv)
        target = inputs["original_sizes"].tolist()
        out = {}
        for p in prompts:
            i = PROMPTS.index(p)
            res = self.model(
                vision_embeds=vision,
                input_ids=self.text["input_ids"][i : i + 1],
                attention_mask=self.text["attention_mask"][i : i + 1],
            )
            post = self.processor.post_process_instance_segmentation(
                res, threshold=THRESH.get(p, THRESH["default"]), mask_threshold=0.5, target_sizes=target
            )[0]
            out[p] = {
                "masks": post["masks"].bool().cpu().numpy() if len(post["scores"]) else None,
                "scores": post["scores"].float().cpu().numpy(),
                "boxes": post["boxes"].float().cpu().numpy(),
            }
        return out


def summarise(seg: dict, h: int, w: int) -> tuple[dict, dict, np.ndarray]:
    label = np.zeros((h, w), np.uint8)
    stats, unions = {}, {}
    total = h * w
    for i, p in enumerate(PROMPTS):
        r = seg[p]
        if r["masks"] is None:
            stats[p] = {"n": 0, "area": 0.0}
            unions[p] = np.zeros((h, w), bool)
            continue
        union = r["masks"].any(0)
        unions[p] = union
        label[union] = i + 1
        stats[p] = {
            "n": int(len(r["scores"])),
            "area": round(float(union.sum()) / total, 4),
            "score": round(float(r["scores"].mean()), 3),
            "boxes": [[round(float(x)) for x in b] for b in r["boxes"][:12]],
        }
    return stats, metrics(stats, unions, total), label


def metrics(stats: dict, u: dict, total: int) -> dict:
    """Frontage indicators from pixel unions (shares are of the whole image unless noted)."""
    wall = u["wall"]
    fence = (u["fence"] | u["security gate"]) & ~wall  # a solid panel wall is not a fence
    facade = u["building"] | wall
    glazing = (u["window"] | u["glass curtain wall"]) & facade
    opaque = facade & ~glazing
    fa = facade.sum()
    enclosure = fa + fence.sum()
    share = lambda m: round(float(m.sum()) / total, 4)
    ratio = lambda num, den: round(float(num) / float(den), 3) if den > 0.02 * total else None
    return {
        "facade_share": share(facade),
        "blank_wall_ratio": ratio(opaque.sum(), fa),
        "window_ratio": ratio(glazing.sum(), fa),
        "fence_share": ratio(fence.sum(), enclosure),
        "greenery": share(u["street tree"] | u["shrub"]),
        "sidewalk": share(u["sidewalk"]),
        "equipment_count": sum(stats[k]["n"] for k in EQUIPMENT),
        "people_count": stats["person"]["n"],
        "bench_count": stats["bench"]["n"],
    }


def items_for(site: str, kind: str) -> list[dict]:
    items = []
    if kind in ("photos", "both"):
        df = pd.read_csv(CACHE / "ingest" / f"{site}_photos.csv")
        items += [{"kind": "photo", "name": r.photo, "path": r.path, "lat": r.lat, "lon": r.lon} for r in df.itertuples()]
    if kind in ("frames", "both"):
        df = pd.read_csv(CACHE / "ingest" / f"{site}_frames.csv")
        items += [
            {"kind": "frame", "name": f"{r.video}_{r.frame}", "path": r.path, "lat": r.lat, "lon": r.lon,
             "video": r.video, "walk_m": r.walk_m, "side": r.side}
            for r in df.itertuples()
        ]
    return items


def run(site: str, kind: str = "both", limit: int | None = None, seg: Segmenter | None = None) -> Path:
    seg = seg or Segmenter()
    out_path = CACHE / "frontage" / f"{site}.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out_path.exists():
        done = {json.loads(l)["name"] for l in out_path.read_text(encoding="utf-8").splitlines() if l.strip()}
    items = [it for it in items_for(site, kind) if it["name"] not in done][:limit]
    t0 = time.time()
    with out_path.open("a", encoding="utf-8") as f:
        for n, it in enumerate(items, 1):
            img = Image.open(CACHE / it["path"]).convert("RGB")
            res = seg(img)
            stats, met, label = summarise(res, img.height, img.width)
            mdir = CACHE / "masks" / site / it["kind"]
            mdir.mkdir(parents=True, exist_ok=True)
            Image.fromarray(label).save(mdir / f"{it['name']}.png", optimize=True)
            rec = {**it, "w": img.width, "h": img.height, "classes": stats, "metrics": met}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            if n % 25 == 0 or n == len(items):
                print(f"  [{site}] {n}/{len(items)}  {(time.time() - t0) / n:.2f}s/img", flush=True)
    return out_path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("sites", nargs="+")
    ap.add_argument("--kind", default="both")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    s = Segmenter()
    for site in a.sites:
        run(site, a.kind, a.limit, s)
