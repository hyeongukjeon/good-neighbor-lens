"""Step 5b: publish a face-blurred image sample + label maps for the web app and the agent.

Per site: frontage-first sample of photos (max 16) and every 3rd walk frame (max 30).
Faces: pose-model head blur + top of every SAM 3 person box (belt and braces).
Close-ups dominated by a security gate are left out of the public sample.
Writes web/public/data/img/<site>/<id>.jpg + <id>_m.png, evidence/<site>.json,
and cache/overlay/<site>/<id>.jpg (overlay the agent may look at).
Usage: python -m pipeline.export [sites...]
"""
from __future__ import annotations

import json
import sys

import cv2
import numpy as np
from PIL import Image

from pipeline.config import CACHE, PUBLIC, SITES
from pipeline.overlay import overlay
from pipeline.people import blur_faces

WIDTH = 960
MAX_PHOTOS, MAX_FRAMES, FRAME_EVERY = 18, 32, 3


def blur_person_boxes(bgr: np.ndarray, rec: dict) -> np.ndarray:
    boxes = rec["classes"].get("person", {}).get("boxes", [])
    H, W = bgr.shape[:2]
    for x1, y1, x2, y2 in boxes:
        h = y2 - y1
        hy2 = int(min(H, y1 + max(0.25 * h, 0.5 * (x2 - x1))))
        x1, y1, x2 = int(max(0, x1)), int(max(0, y1)), int(min(W, x2))
        if x2 - x1 < 2 or hy2 - y1 < 2:
            continue
        roi = bgr[y1:hy2, x1:x2]
        k = max(15, ((x2 - x1) // 2) * 2 + 1)
        bgr[y1:hy2, x1:x2] = cv2.GaussianBlur(roi, (k, k), 0)
    return bgr


SENSITIVE = {
    # prompt: threshold. Anything that could name the operator or reveal the inside of the site.
    "license plate": 0.3,
    "logo": 0.35,
    "signboard": 0.35,
    "banner": 0.35,
    "poster": 0.35,
    "text": 0.4,
    "screen": 0.4,
}
DROP_IF_SENSITIVE_AREA = 0.08  # drop the image if signs/screens cover more than this share


class SensitiveBlur:
    """SAM 3 text prompts for plates, logos, signs, banners, posters, screens -> blur every hit."""

    def __init__(self) -> None:
        import torch
        from transformers import Sam3Model, Sam3Processor

        self.torch = torch
        self.dev = "cuda" if torch.cuda.is_available() else "cpu"
        self.dtype = torch.bfloat16 if self.dev == "cuda" else torch.float32
        self.proc = Sam3Processor.from_pretrained("facebook/sam3")
        self.model = Sam3Model.from_pretrained("facebook/sam3", torch_dtype=self.dtype).to(self.dev).eval()
        tok = self.proc(text=list(SENSITIVE), return_tensors="pt", padding=True)
        self.ids = tok["input_ids"].to(self.dev)
        self.att = tok["attention_mask"].to(self.dev)

    def __call__(self, bgr: np.ndarray) -> tuple[np.ndarray, float]:
        img = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        H, W = bgr.shape[:2]
        cover = np.zeros((H, W), bool)
        boxes = []
        with self.torch.inference_mode():
            inp = self.proc(images=img, return_tensors="pt")
            vis = self.model.get_vision_features(pixel_values=inp["pixel_values"].to(self.dev, self.dtype))
            for i, (prompt, th) in enumerate(SENSITIVE.items()):
                out = self.model(vision_embeds=vis, input_ids=self.ids[i : i + 1], attention_mask=self.att[i : i + 1])
                res = self.proc.post_process_instance_segmentation(out, threshold=th, mask_threshold=0.5, target_sizes=inp["original_sizes"].tolist())[0]
                for b in res["boxes"].float().cpu().numpy():
                    x1, y1, x2, y2 = [int(round(v)) for v in b]
                    pad = max(3, (x2 - x1) // 8)
                    x1, y1, x2, y2 = max(0, x1 - pad), max(0, y1 - pad), min(W, x2 + pad), min(H, y2 + pad)
                    if x2 - x1 > 2 and y2 - y1 > 2:
                        boxes.append((x1, y1, x2, y2))
                        if prompt != "license plate":
                            cover[y1:y2, x1:x2] = True
        for x1, y1, x2, y2 in boxes:
            k = max(21, ((x2 - x1) // 2) * 2 + 1)
            bgr[y1:y2, x1:x2] = cv2.GaussianBlur(bgr[y1:y2, x1:x2], (k, k), 0)
            bgr[y1:y2, x1:x2] = cv2.GaussianBlur(bgr[y1:y2, x1:x2], (k, k), 0)
        return bgr, float(cover.mean())


_sens: SensitiveBlur | None = None


def manual_excludes() -> set[str]:
    f = CACHE.parent / "pipeline" / "exclude_images.txt"
    if not f.exists():
        return set()
    return {l.split("#")[0].strip() for l in f.read_text(encoding="utf-8").splitlines() if l.split("#")[0].strip()}


def pick(site: str, recs: list[dict], zones: dict) -> list[dict]:
    ok = [r for r in recs if r["classes"].get("security gate", {}).get("area", 0) < 0.04]
    photos = [r for r in ok if r["kind"] == "photo"]
    photos.sort(key=lambda r: (zones.get(r["name"]) != "dc_frontage", -r["metrics"]["facade_share"]))
    frames = [r for r in ok if r["kind"] == "frame"]
    frames.sort(key=lambda r: (r.get("video", ""), r.get("walk_m", 0)))
    frames = frames[::FRAME_EVERY]
    if len(frames) > MAX_FRAMES:
        step = len(frames) / MAX_FRAMES
        frames = [frames[int(i * step)] for i in range(MAX_FRAMES)]
    return photos[:MAX_PHOTOS] + frames


def run(site: str) -> None:
    recs = [json.loads(l) for l in open(CACHE / "frontage" / f"{site}.jsonl", encoding="utf-8")]
    pts = json.loads((PUBLIC / "points" / f"{site}.json").read_text())
    zones = {p["id"]: p["zone"] for p in pts}
    by_id = {p["id"]: p for p in pts}
    out_dir = PUBLIC / "img" / site
    ov_dir = CACHE / "overlay" / site
    out_dir.mkdir(parents=True, exist_ok=True)
    ov_dir.mkdir(parents=True, exist_ok=True)
    ev, dropped = [], []
    excl = manual_excludes()
    for r in pick(site, recs, zones):
        if r["name"] in excl or f"{site}/{r['name']}" in excl:
            dropped.append(r["name"])
            continue
        bgr = cv2.imread(str(CACHE / r["path"]))
        bgr = blur_faces(bgr)
        bgr = blur_person_boxes(bgr, r)
        global _sens
        _sens = _sens or SensitiveBlur()
        bgr, sens_area = _sens(bgr)
        if sens_area > DROP_IF_SENSITIVE_AREA:
            dropped.append(r["name"])
            continue
        img = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        lab = Image.open(CACHE / "masks" / site / r["kind"] / f"{r['name']}.png")
        h = round(img.height * WIDTH / img.width)
        img_s = img.resize((WIDTH, h), Image.LANCZOS)
        lab_s = lab.resize((WIDTH, h), Image.NEAREST)
        img_s.save(out_dir / f"{r['name']}.jpg", quality=80, optimize=True, progressive=True)
        lab_s.save(out_dir / f"{r['name']}_m.png", optimize=True)
        overlay(img_s, np.array(lab_s), 0.45).save(ov_dir / f"{r['name']}.jpg", quality=82)
        ev.append({**by_id[r["name"]], "w": WIDTH, "h": h})
    (PUBLIC / "evidence").mkdir(exist_ok=True)
    (PUBLIC / "evidence" / f"{site}.json").write_text(json.dumps(ev, separators=(",", ":")), encoding="utf-8")
    print(f"[{site}] published {len(ev)} blurred images; dropped {len(dropped)} (signs/screens or manual): {dropped}", flush=True)


if __name__ == "__main__":
    for s in sys.argv[1:] or list(SITES):
        run(s)
