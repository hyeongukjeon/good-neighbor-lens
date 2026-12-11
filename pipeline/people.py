"""Step 3: public life from walking videos (YOLO11-pose + ByteTrack), plus face blur.

Per video: every unique person track met while walking, sitting vs upright
(from pose keypoints), assigned to 5 m walk bins -> pedestrians per 100 m.
Outputs cache/people/<site>.json (per video + per bin). Raw video never leaves the machine.

Also: blur_faces(img) used before any frame is published.
Usage: python -m pipeline.people L19 [...]
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict

import cv2
import numpy as np
import pandas as pd
from ultralytics import YOLO

from pipeline.config import CACHE, VIDEOS_DIR

STRIDE = 3          # analyse every 3rd frame (10 fps for 30 fps video)
MIN_HITS = 4        # a track must be seen at least this often to count
MIN_BOX_H = 0.06    # ignore people smaller than 6% of the frame height (far away)
POSE_MODEL = "yolo11s-pose.pt"
_model: YOLO | None = None


def model() -> YOLO:
    global _model
    if _model is None:
        _model = YOLO(str(CACHE / "weights" / POSE_MODEL) if (CACHE / "weights" / POSE_MODEL).exists() else POSE_MODEL)
    return _model


def is_sitting(kp: np.ndarray, conf: np.ndarray) -> bool | None:
    """COCO keypoints: 5/6 shoulders, 11/12 hips, 13/14 knees. Sitting = thigh close to horizontal."""
    need = [5, 6, 11, 12, 13, 14]
    if (conf[need] < 0.4).any():
        return None
    sh = kp[[5, 6]].mean(0)
    hip = kp[[11, 12]].mean(0)
    knee = kp[[13, 14]].mean(0)
    torso = np.linalg.norm(hip - sh) + 1e-6
    thigh_dy = abs(knee[1] - hip[1]) / torso
    return bool(thigh_dy < 0.45)


def analyse_video(path, walk_m_total: float, step_m: float, length_s: float) -> dict:
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    H = cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    tracks: dict[int, dict] = defaultdict(lambda: {"hits": 0, "sit": 0, "upright": 0, "t0": None, "maxh": 0})
    idx = 0
    m = model()
    while True:
        ok = cap.grab()
        if not ok:
            break
        if idx % STRIDE == 0:
            ok, frame = cap.retrieve()
            if not ok:
                break
            r = m.track(frame, persist=True, classes=[0], conf=0.35, imgsz=960, verbose=False, tracker="bytetrack.yaml")[0]
            if r.boxes is not None and r.boxes.id is not None:
                ids = r.boxes.id.int().cpu().numpy()
                xyxy = r.boxes.xyxy.cpu().numpy()
                kps = r.keypoints.xy.cpu().numpy() if r.keypoints is not None else None
                kcf = r.keypoints.conf.cpu().numpy() if r.keypoints is not None and r.keypoints.conf is not None else None
                for j, tid in enumerate(ids):
                    h = (xyxy[j, 3] - xyxy[j, 1]) / H
                    if h < MIN_BOX_H:
                        continue
                    tr = tracks[int(tid)]
                    tr["hits"] += 1
                    tr["maxh"] = max(tr["maxh"], float(h))
                    if tr["t0"] is None:
                        tr["t0"] = idx / fps
                    if kps is not None and kcf is not None:
                        s = is_sitting(kps[j], kcf[j])
                        if s is True:
                            tr["sit"] += 1
                        elif s is False:
                            tr["upright"] += 1
        idx += 1
    cap.release()
    _reset_tracker()

    people = []
    for tid, tr in tracks.items():
        if tr["hits"] < MIN_HITS:
            continue
        sitting = tr["sit"] >= max(2, 0.6 * (tr["sit"] + tr["upright"]))
        walk_pos = min(tr["t0"] / length_s, 1.0) * walk_m_total
        people.append({"id": tid, "t0": round(tr["t0"], 1), "walk_m": round(walk_pos, 1), "sitting": sitting, "hits": tr["hits"]})
    bins = defaultdict(lambda: {"people": 0, "sitting": 0})
    for p in people:
        b = int(p["walk_m"] // step_m)
        bins[b]["people"] += 1
        bins[b]["sitting"] += int(p["sitting"])
    n = len(people)
    sit = sum(p["sitting"] for p in people)
    return {
        "people": n,
        "sitting": sit,
        "per_100m": round(n / walk_m_total * 100, 1) if walk_m_total else None,
        "sitting_per_100m": round(sit / walk_m_total * 100, 1) if walk_m_total else None,
        "bins": {int(k): v for k, v in sorted(bins.items())},
        "tracks": people,
    }


def _reset_tracker() -> None:
    """Fresh tracker state per video (ultralytics keeps it on the predictor)."""
    global _model
    if _model is not None and getattr(_model, "predictor", None) is not None:
        _model.predictor = None


def run(site: str) -> None:
    vids = pd.read_csv(CACHE / "ingest" / f"{site}_videos.csv")
    out = {"site": site, "videos": {}}
    for v in vids.itertuples():
        path = next(VIDEOS_DIR.glob(f"{site}_*/{v.video}.MOV"))
        # walking distance: the frames we sampled every 5 m cover the whole clip
        walk_m = float(v.length_s) * float(v.walk_speed_mps)
        res = analyse_video(path, walk_m, 5.0, float(v.length_s))
        res.update(walk_m=round(walk_m, 1), side=v.side, length_s=v.length_s)
        out["videos"][v.video] = res
        print(f"  [{site}] {v.video}: {res['people']} people ({res['per_100m']}/100 m), sitting {res['sitting']}, side={v.side}", flush=True)
    (CACHE / "people").mkdir(exist_ok=True)
    (CACHE / "people" / f"{site}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


# ---------------------------------------------------------------- privacy
def blur_faces(bgr: np.ndarray) -> np.ndarray:
    """Blur every head found by the pose model (keypoints 0-4), falling back to the box top."""
    img = bgr.copy()
    r = model().predict(img, classes=[0], conf=0.2, imgsz=1280, verbose=False)[0]
    if r.boxes is None:
        return img
    xyxy = r.boxes.xyxy.cpu().numpy()
    kps = r.keypoints.xy.cpu().numpy() if r.keypoints is not None else None
    kcf = r.keypoints.conf.cpu().numpy() if r.keypoints is not None and r.keypoints.conf is not None else None
    H, W = img.shape[:2]
    for j, b in enumerate(xyxy):
        x1, y1, x2, y2 = b
        bw, bh = x2 - x1, y2 - y1
        head = None
        if kps is not None and kcf is not None:
            pts = kps[j][:5][kcf[j][:5] > 0.3]
            if len(pts):
                cx, cy = pts.mean(0)
                rad = max(bw * 0.35, 6)
                head = (cx - rad, cy - rad * 1.2, cx + rad, cy + rad)
        if head is None:
            head = (x1, y1, x2, y1 + max(bh * 0.22, bw * 0.6))
        hx1, hy1, hx2, hy2 = [int(round(v)) for v in head]
        hx1, hy1 = max(hx1, 0), max(hy1, 0)
        hx2, hy2 = min(hx2, W), min(hy2, H)
        if hx2 - hx1 < 2 or hy2 - hy1 < 2:
            continue
        roi = img[hy1:hy2, hx1:hx2]
        k = max(15, ((hx2 - hx1) // 2) * 2 + 1)
        img[hy1:hy2, hx1:hx2] = cv2.GaussianBlur(roi, (k, k), 0)
    return img


if __name__ == "__main__":
    for s in sys.argv[1:] or ["L19"]:
        run(s)
