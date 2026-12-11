"""Step 5a: fuse frontage + public life + context into one site summary.

Writes cache/summary/<site>.json (agent input) and web/public/data/sites.json + points/<site>.json
(web input, aggregated only). Run after frontage, people, context.
Usage: python -m pipeline.summarise
"""
from __future__ import annotations

import json
import math

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point, shape

from pipeline.config import CACHE, PUBLIC, SITES

FRONTAGE_M = 18
METRICS = ["blank_wall_ratio", "window_ratio", "fence_share", "greenery", "sidewalk", "facade_share"]


def _load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def dc_polygon(site):
    gj = json.loads((CACHE / "context" / f"{site}_osm.geojson").read_text(encoding="utf-8"))
    for f in gj["features"]:
        if f["properties"].get("layer") == "dc":
            return shape(f["geometry"])
    return None


def zone_of(rec, frames_zone, dc, photo_dist=None, crs="EPSG:5186"):
    if rec["kind"] == "frame":
        return frames_zone.get(rec["name"], "neighbour")
    d_log = (photo_dist or {}).get(rec["name"])
    if d_log is not None and d_log == d_log:  # field-log distance to the parcel beats GPS geometry
        return "dc_frontage" if d_log <= FRONTAGE_M else "neighbour"
    if dc is None:
        return "neighbour"
    p = gpd.GeoSeries([Point(rec["lon"], rec["lat"])], crs="EPSG:4326").to_crs(crs).iloc[0]
    d = gpd.GeoSeries([dc], crs="EPSG:4326").to_crs(crs).iloc[0].distance(p)
    return "dc_frontage" if d <= FRONTAGE_M else "neighbour"


def agg(recs):
    if not recs:
        return None
    out = {"n_images": len(recs)}
    for m in METRICS:
        vals = [r["metrics"][m] for r in recs if r["metrics"].get(m) is not None]
        if m in ("blank_wall_ratio", "window_ratio"):
            # weight by how much facade the image actually shows
            w = [r["metrics"]["facade_share"] for r in recs if r["metrics"].get(m) is not None]
            out[m] = round(float(np.average(vals, weights=w)), 3) if vals and sum(w) > 0 else None
        else:
            out[m] = round(float(np.mean(vals)), 3) if vals else None
    out["images_with_equipment"] = sum(1 for r in recs if r["metrics"]["equipment_count"] > 0)
    out["equipment_share"] = round(out["images_with_equipment"] / len(recs), 3)
    out["images_with_bench"] = sum(1 for r in recs if r["metrics"]["bench_count"] > 0)
    return out


def people_by_zone(site, frames):
    pj = CACHE / "people" / f"{site}.json"
    if not pj.exists():
        return {}, {}
    pdata = json.loads(pj.read_text())
    # attribute each 5 m walk bin to the zone of the frame sampled there
    zone_at = {(r.video, int(r.walk_m // 5)): r.zone for r in frames.itertuples()}
    acc: dict = {}
    per_video = {}
    for vid, v in pdata["videos"].items():
        per_video[vid] = {k: v[k] for k in ("people", "sitting", "per_100m", "sitting_per_100m", "walk_m", "side")}
        nbins = max(1, int(v["walk_m"] // 5))
        for b in range(nbins):
            z = zone_at.get((vid, b)) or zone_at.get((vid, b - 1)) or "neighbour"
            a = acc.setdefault(z, {"walk_m": 0.0, "people": 0, "sitting": 0})
            a["walk_m"] += 5
            bv = v["bins"].get(str(b)) or v["bins"].get(b) or {}
            a["people"] += bv.get("people", 0)
            a["sitting"] += bv.get("sitting", 0)
    for z, a in acc.items():
        a["per_100m"] = round(a["people"] / a["walk_m"] * 100, 1) if a["walk_m"] else None
        a["sitting_per_100m"] = round(a["sitting"] / a["walk_m"] * 100, 2) if a["walk_m"] else None
        a["walk_m"] = round(a["walk_m"])
    return acc, per_video


def score(front, ppl):
    """Good Neighbor Score 0-100 (transparent heuristic, documented in README)."""
    if not front:
        return None, {}
    bw = front.get("blank_wall_ratio")
    parts = {
        "active_facade": (1 - bw) if bw is not None else 0.5,               # 30
        "greenery": min((front.get("greenery") or 0) / 0.30, 1.0),          # 20
        "no_exposed_equipment": 1 - min(front.get("equipment_share", 0) / 0.3, 1.0),  # 15
        "open_edge": 1 - min((front.get("fence_share") or 0) / 0.4, 1.0),   # 15
        "street_life": min(((ppl or {}).get("per_100m") or 0) / 15, 1.0),   # 20
    }
    w = {"active_facade": 30, "greenery": 20, "no_exposed_equipment": 15, "open_edge": 15, "street_life": 20}
    s = sum(parts[k] * w[k] for k in w)
    return round(s), {k: round(v, 2) for k, v in parts.items()}


def run_site(site):
    recs = _load_jsonl(CACHE / "frontage" / f"{site}.jsonl")
    frames = pd.read_csv(CACHE / "ingest" / f"{site}_frames.csv")
    if "zone" not in frames:
        frames["zone"] = "neighbour"
    fz = {f"{r.video}_{r.frame}": r.zone for r in frames.itertuples()}
    dc = dc_polygon(site)
    ph = pd.read_csv(CACHE / "ingest" / f"{site}_photos.csv")
    pdist = dict(zip(ph["photo"], ph["dist_to_parcel_m"]))
    for r in recs:
        r["zone"] = zone_of(r, fz, dc, pdist)
    ctx = json.loads((CACHE / "context" / f"{site}.json").read_text(encoding="utf-8"))
    zones = sorted({r["zone"] for r in recs})
    front = {z: agg([r for r in recs if r["zone"] == z]) for z in zones}
    front["all"] = agg(recs)
    ppl_zone, ppl_video = people_by_zone(site, frames)
    ppl_all = None
    if ppl_video:
        tw = sum(v["walk_m"] for v in ppl_video.values())
        tp = sum(v["people"] for v in ppl_video.values())
        ts = sum(v["sitting"] for v in ppl_video.values())
        ppl_all = {"walk_m": round(tw), "people": tp, "sitting": ts,
                   "per_100m": round(tp / tw * 100, 1), "sitting_per_100m": round(ts / tw * 100, 2)}
    s, parts = score(front.get("dc_frontage") or front["all"], ppl_zone.get("dc_frontage") or ppl_all)
    area, label, role = SITES[site]
    summary = {
        "site": site, "area_en": label, "area_ko": area, "selection_note": role,
        "good_neighbor_score": s, "score_parts": parts,
        "context": ctx, "frontage": front, "public_life": {"by_zone": ppl_zone, "all": ppl_all, "by_video": ppl_video},
    }
    (CACHE / "summary").mkdir(exist_ok=True)
    (CACHE / "summary" / f"{site}.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    # web copies: aggregated summary (drop per-track details) + OSM context layers
    web = json.loads(json.dumps(summary))
    for v in web["public_life"]["by_video"].values():
        v.pop("tracks", None)
    (PUBLIC / "summary").mkdir(parents=True, exist_ok=True)
    (PUBLIC / "summary" / f"{site}.json").write_text(json.dumps(web, ensure_ascii=False), encoding="utf-8")
    (PUBLIC / "context").mkdir(parents=True, exist_ok=True)
    (PUBLIC / "context" / f"{site}.geojson").write_text(
        (CACHE / "context" / f"{site}_osm.geojson").read_text(encoding="utf-8"), encoding="utf-8")

    # per-point layer for the map (no imagery here; exported images are listed by export.py)
    pts = []
    for r in recs:
        m = r["metrics"]
        pts.append({
            "id": r["name"], "kind": r["kind"], "lat": round(r["lat"], 6), "lon": round(r["lon"], 6),
            "zone": r["zone"], "video": r.get("video"), "walk_m": r.get("walk_m"),
            **{k: m[k] for k in ("blank_wall_ratio", "window_ratio", "fence_share", "greenery", "equipment_count", "people_count", "bench_count")},
        })
    (PUBLIC / "points").mkdir(parents=True, exist_ok=True)
    (PUBLIC / "points" / f"{site}.json").write_text(json.dumps(pts, separators=(",", ":")), encoding="utf-8")
    return summary


def main():
    sites = []
    for s in SITES:
        if not (CACHE / "context" / f"{s}.json").exists() or not (CACHE / "frontage" / f"{s}.jsonl").exists():
            print(f"skip {s}: missing inputs")
            continue
        sm = run_site(s)
        f = sm["frontage"].get("dc_frontage") or sm["frontage"]["all"]
        sites.append({
            "site": s, "area": sm["area_en"], "area_ko": sm["area_ko"],
            "lat": sm["context"]["dc_center"]["lat"], "lon": sm["context"]["dc_center"]["lon"],
            "score": sm["good_neighbor_score"], "score_parts": sm["score_parts"],
            "blank_wall_ratio": f.get("blank_wall_ratio"), "greenery": f.get("greenery"),
            "fence_share": f.get("fence_share"), "equipment_share": f.get("equipment_share"),
            "ped_per_100m": (sm["public_life"]["by_zone"].get("dc_frontage") or sm["public_life"]["all"] or {}).get("per_100m"),
            "ped_per_100m_neighbour": (sm["public_life"]["by_zone"].get("neighbour") or sm["public_life"]["by_zone"].get("opposite") or {}).get("per_100m"),
            "dist_residential_m": sm["context"]["dist_residential_m"],
            "dist_school_m": sm["context"]["dist_school_m"],
            "dist_subway_m": sm["context"]["dist_subway_m"],
        })
        print(f"{s}: score {sm['good_neighbor_score']}  {sm['score_parts']}")
    # run-wide totals for the overview
    tot = {"sites": len(sites), "photos": 0, "frames": 0, "pedestrians": 0, "walk_m": 0}
    for x in sites:
        recs = _load_jsonl(CACHE / "frontage" / f"{x['site']}.jsonl")
        tot["photos"] += sum(r["kind"] == "photo" for r in recs)
        tot["frames"] += sum(r["kind"] == "frame" for r in recs)
        sm = json.loads((CACHE / "summary" / f"{x['site']}.json").read_text(encoding="utf-8"))
        a = sm["public_life"]["all"] or {}
        tot["pedestrians"] += a.get("people", 0)
        tot["walk_m"] += a.get("walk_m", 0)
    (PUBLIC / "meta.json").write_text(json.dumps(tot), encoding="utf-8")
    sites.sort(key=lambda x: (x["score"] is None, -(x["score"] or 0)))
    for i, x in enumerate(sites, 1):
        x["rank"] = i
    (PUBLIC / "sites.json").write_text(json.dumps(sites, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
