"""Step 1: ingest raw photos, shooting logs and walking videos.

For each site:
  * photos: EXIF GPS / heading / time -> resized copy in cache/photos/<site>/
  * videos: walk track (start GPS -> end photo GPS, or heading from the log),
    frames sampled every ~5 m of walking -> cache/frames/<site>/
Outputs cache/ingest/<site>_photos.csv, <site>_frames.csv, <site>_videos.csv
Usage: python -m pipeline.ingest L19 [L06 ...] | all
"""
from __future__ import annotations

import math
import re
import subprocess
import sys
from pathlib import Path

import pandas as pd
from PIL import Image, ImageOps
from PIL.ExifTags import GPSTAGS, TAGS

from pipeline.config import CACHE, SHOOT_DATES, SITEDATA_ROOT, SITES, VIDEOS_CSV, VIDEOS_DIR

STEP_M = 5.0
DEFAULT_SPEED = 1.1  # m/s, typical walking pace when the log gives no distance
PHOTO_LONG_SIDE = 1600
FRAME_WIDTH = 1280

HEADINGS = {"북쪽으로": 0, "동쪽으로": 90, "남쪽으로": 180, "서쪽으로": 270}


# ---------------------------------------------------------------- logs
def load_logs() -> pd.DataFrame:
    frames = []
    for d in SHOOT_DATES:
        folder = SITEDATA_ROOT / f"{d} Video Data"
        for csv in folder.glob("*.csv"):
            df = pd.read_csv(csv, encoding="utf-8", dtype=str)
            df["date"] = d
            df["date_folder"] = str(folder)
            face_cols = [c for c in df.columns if c.startswith("면_제안")]
            df["face_note"] = df[face_cols[0]] if face_cols else ""
            frames.append(df)
    log = pd.concat(frames, ignore_index=True)
    # site code from the folder name "... (L19)"
    log["site"] = log["폴더"].str.extract(r"\(([A-Z]\d+)\)")
    return log


def parse_face_note(note: str) -> dict:
    """Pull side / heading out of the free-text log note. Never keep operator names."""
    note = note if isinstance(note, str) else ""
    side = "unknown"
    if "데이터센터 쪽 보도" in note:
        side = "dc_side"
    elif "건너편" in note:
        side = "opposite"
    elif "단지 안 도로" in note:
        side = "internal_road"
    heading = next((h for k, h in HEADINGS.items() if k in note), None)
    face = None
    m = re.search(r"(동|서|남|북)쪽 면", note)
    if m:
        face = {"동": "east", "서": "west", "남": "south", "북": "north"}[m.group(1)]
    return {"side": side, "heading_deg": heading, "dc_face": face}


# ---------------------------------------------------------------- geo helpers
def offset(lat: float, lon: float, dist_m: float, bearing_deg: float) -> tuple[float, float]:
    b = math.radians(bearing_deg)
    dlat = dist_m * math.cos(b) / 111_320
    dlon = dist_m * math.sin(b) / (111_320 * math.cos(math.radians(lat)))
    return lat + dlat, lon + dlon


def haversine(a, b) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6_371_000 * math.asin(math.sqrt(h))


# ---------------------------------------------------------------- photos
def _ratio(x) -> float:
    return float(x[0]) / float(x[1]) if isinstance(x, tuple) else float(x)


def read_exif(path: Path) -> dict:
    img = Image.open(path)
    raw = img.getexif()
    out: dict = {"width": img.width, "height": img.height}
    tags = {TAGS.get(k, k): v for k, v in raw.items()}
    exif_ifd = raw.get_ifd(0x8769)
    tags.update({TAGS.get(k, k): v for k, v in exif_ifd.items()})
    out["datetime"] = tags.get("DateTimeOriginal") or tags.get("DateTime")
    gps = {GPSTAGS.get(k, k): v for k, v in raw.get_ifd(0x8825).items()}
    if "GPSLatitude" in gps:
        dms = lambda v: _ratio(v[0]) + _ratio(v[1]) / 60 + _ratio(v[2]) / 3600
        lat = dms(gps["GPSLatitude"]) * (-1 if gps.get("GPSLatitudeRef") == "S" else 1)
        lon = dms(gps["GPSLongitude"]) * (-1 if gps.get("GPSLongitudeRef") == "W" else 1)
        out.update(lat=lat, lon=lon)
    if "GPSImgDirection" in gps:
        out["heading_deg"] = round(_ratio(gps["GPSImgDirection"]), 1)
    if "GPSHPositioningError" in gps:
        out["gps_acc_m"] = round(_ratio(gps["GPSHPositioningError"]), 1)
    return out


def ingest_photos(site: str, log: pd.DataFrame) -> pd.DataFrame:
    rows = log[(log["site"] == site) & (log["종류"] == "사진")]
    out_dir = CACHE / "photos" / site
    out_dir.mkdir(parents=True, exist_ok=True)
    recs = []
    for _, r in rows.iterrows():
        src = Path(r["date_folder"]) / r["폴더"] / "사진" / r["파일"]
        if not src.exists():
            continue
        ex = read_exif(src)
        dst = out_dir / src.name
        if not dst.exists():
            im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
            im.thumbnail((PHOTO_LONG_SIDE, PHOTO_LONG_SIDE))
            im.save(dst, quality=88)
        recs.append(
            {
                "site": site,
                "photo": src.stem,
                "time": r["촬영시각"],
                "lat": ex.get("lat", float(r["위도"])),
                "lon": ex.get("lon", float(r["경도"])),
                "gps_acc_m": ex.get("gps_acc_m", r["위치정확도_m"]),
                "heading_deg": ex.get("heading_deg"),
                "dist_to_parcel_m": float(r["거리_m"]) if pd.notna(r["거리_m"]) else None,
                "path": str(dst.relative_to(CACHE)),
            }
        )
    return pd.DataFrame(recs)


# ---------------------------------------------------------------- videos
def video_track(v: pd.Series, logrow: pd.Series | None, photos: pd.DataFrame, day_log: pd.DataFrame | None = None) -> dict:
    start = (float(v["lat"]), float(v["lon"]))
    length = float(v["length_s"])
    note = parse_face_note(logrow["face_note"] if logrow is not None else "")
    end = None
    end_photo = logrow["끝_추정_사진"] if logrow is not None else None
    if isinstance(end_photo, str) and end_photo:
        hit = photos[photos["photo"] == Path(end_photo).stem]
        if len(hit):
            end = (float(hit.iloc[0]["lat"]), float(hit.iloc[0]["lon"]))
    if end is None and note["heading_deg"] is None and day_log is not None:
        # fallback: first geotagged log entry (photo or next clip start) within 5 min after the clip ended
        to_s = lambda s: sum(int(x) * m for x, m in zip(str(s).split(":"), (3600, 60, 1)))
        t_end = to_s(v["time"]) + length
        after = day_log.dropna(subset=["위도", "경도", "촬영시각"])
        after = after.assign(ts=after["촬영시각"].map(to_s))
        after = after[(after["ts"] >= t_end - 5) & (after["ts"] <= t_end + 300)].sort_values("ts")
        if len(after):
            cand = (float(after.iloc[0]["위도"]), float(after.iloc[0]["경도"]))
            if haversine(start, cand) < 2.0 * length:  # must be reachable on foot
                end = cand
    straight = float(v["start_end_m"]) if str(v.get("start_end_m", "")) not in ("", "nan") else None
    speed = DEFAULT_SPEED
    if straight and 0.6 <= straight / length <= 1.6:
        speed = straight / length
    method = "start_only"
    if end is not None:
        method = "start_to_end_photo"
    elif note["heading_deg"] is not None:
        method = "start_plus_heading"
    return {"start": start, "end": end, "length_s": length, "speed": speed, "method": method, **note}


def position_at(track: dict, t: float) -> tuple[float, float]:
    s = track["start"]
    if track["method"] == "start_to_end_photo":
        f = min(max(t / track["length_s"], 0.0), 1.0)
        e = track["end"]
        return s[0] + (e[0] - s[0]) * f, s[1] + (e[1] - s[1]) * f
    if track["method"] == "start_plus_heading":
        return offset(*s, track["speed"] * t, track["heading_deg"])
    return s


def extract_frames(video: Path, out_dir: Path, interval_s: float) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    existing = sorted(out_dir.glob("*.jpg"))
    if existing:
        return existing
    cmd = [
        "ffmpeg", "-v", "error", "-hwaccel", "auto", "-i", str(video),
        "-vf", f"fps=1/{interval_s:.4f}:start_time=0,scale={FRAME_WIDTH}:-2",
        "-q:v", "3", str(out_dir / "f%04d.jpg"),
    ]
    subprocess.run(cmd, check=True)
    return sorted(out_dir.glob("*.jpg"))


def ingest_videos(site: str, log: pd.DataFrame, photos: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    sel = pd.read_csv(VIDEOS_CSV, dtype=str)
    sel = sel[sel["site"] == site]
    vrecs, frecs = [], []
    for _, v in sel.iterrows():
        src = next((VIDEOS_DIR).glob(f"{site}_*/{v['file']}"), None)
        if src is None:
            print(f"  ! missing video {v['file']}")
            continue
        lr = log[log["파일"] == v["file"]]
        track = video_track(v, lr.iloc[0] if len(lr) else None, photos, log[log["date"] == lr.iloc[0]["date"]] if len(lr) else None)
        interval = STEP_M / track["speed"]
        frames = extract_frames(src, CACHE / "frames" / site / src.stem, interval)
        seg = src.stem
        for i, fp in enumerate(frames):
            t = i * interval
            lat, lon = position_at(track, t)
            frecs.append(
                {
                    "site": site, "video": seg, "frame": fp.stem, "t_s": round(t, 2),
                    "walk_m": round(i * STEP_M, 1), "lat": round(lat, 7), "lon": round(lon, 7),
                    "side": track["side"], "track_method": track["method"],
                    "path": str(fp.relative_to(CACHE)),
                }
            )
        vrecs.append(
            {
                "site": site, "video": seg, "time": v["time"], "length_s": track["length_s"],
                "walk_speed_mps": round(track["speed"], 2), "frame_interval_s": round(interval, 2),
                "n_frames": len(frames), "walk_m": round(len(frames) * STEP_M, 1),
                "start_lat": track["start"][0], "start_lon": track["start"][1],
                "end_lat": track["end"][0] if track["end"] else None,
                "end_lon": track["end"][1] if track["end"] else None,
                "track_method": track["method"], "side": track["side"],
                "dc_face": track["dc_face"], "heading_deg": track["heading_deg"],
                "start_road": v["start_road"], "end_road": v["end_road"],
            }
        )
    return pd.DataFrame(vrecs), pd.DataFrame(frecs)


def run(site: str, log: pd.DataFrame) -> None:
    out = CACHE / "ingest"
    out.mkdir(parents=True, exist_ok=True)
    photos = ingest_photos(site, log)
    videos, frames = ingest_videos(site, log, photos)
    photos.to_csv(out / f"{site}_photos.csv", index=False)
    videos.to_csv(out / f"{site}_videos.csv", index=False)
    frames.to_csv(out / f"{site}_frames.csv", index=False)
    print(f"[{site}] photos={len(photos)} (heading on {photos['heading_deg'].notna().sum() if len(photos) else 0})"
          f" videos={len(videos)} frames={len(frames)}")
    if len(videos):
        print(videos[["video", "length_s", "walk_speed_mps", "n_frames", "track_method", "side", "dc_face"]].to_string(index=False))


if __name__ == "__main__":
    args = sys.argv[1:] or ["L19"]
    sites = list(SITES) if args == ["all"] else args
    log = load_logs()
    for s in sites:
        run(s, log)

