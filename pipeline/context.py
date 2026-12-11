"""Step 4: urban context from OpenStreetMap (ODbL) with OSMnx.

* locate the data center footprint: OSM building/telecom tagged data_center near the
  photos closest to the parcel; else the largest building touching that photo cluster
* distances from the footprint to homes, schools, transit; land use within 300 m;
  residential buildings inside the Fairfax (200 ft) / Loudoun (500 ft) setback rings
* tag each sampled frame as DC frontage (<= 25 m from the footprint) or neighbour block
Outputs cache/context/<site>.json and <site>_osm.geojson; updates <site>_frames.csv
Usage: python -m pipeline.context L19 [...]
"""
from __future__ import annotations

import json
import sys
import warnings

import geopandas as gpd
import numpy as np
import osmnx as ox
import pandas as pd
from shapely.geometry import Point

from pipeline.config import CACHE

warnings.filterwarnings("ignore")
ox.settings.use_cache = True
ox.settings.cache_folder = str(CACHE / "osm_http")
ox.settings.log_console = False
ox.settings.overpass_url = "https://maps.mail.ru/osm/tools/overpass/api"
ox.settings.overpass_rate_limit = False
ox.settings.requests_timeout = 120

RADIUS = 450
FRONTAGE_M = 18
FT200, FT500 = 61, 152
RES_BUILDINGS = {"apartments", "residential", "house", "detached", "semidetached_house", "terrace", "dormitory"}


def local_crs(lat: float, lon: float) -> str:
    return "EPSG:5186"  # Korea 2000 / Central Belt, metres


def _fetch(center, tags, dist=RADIUS) -> gpd.GeoDataFrame:
    try:
        g = ox.features_from_point(center, tags=tags, dist=dist)
        return g.reset_index()
    except Exception:
        return gpd.GeoDataFrame(geometry=[], crs="EPSG:4326")


def locate_dc(site: str, photos: pd.DataFrame, center, crs) -> tuple[gpd.GeoSeries, str]:
    override = CACHE.parent / "pipeline" / "dc_overrides.json"
    near = photos.nsmallest(max(5, len(photos) // 3), "dist_to_parcel_m")
    cluster = gpd.GeoSeries([Point(xy) for xy in zip(near.lon, near.lat)], crs="EPSG:4326").to_crs(crs)
    blds = _fetch(center, {"building": True})
    blds = blds[blds.geometry.type.isin(["Polygon", "MultiPolygon"])].to_crs(crs)
    if override.exists():
        ov = json.loads(override.read_text()).get(site)
        if ov:
            p = gpd.GeoSeries([Point(ov["lon"], ov["lat"])], crs="EPSG:4326").to_crs(crs).iloc[0]
            hit = blds[blds.contains(p)]
            if len(hit):
                return hit.geometry.iloc[[0]], "manual point"
    # Fit: the field log gives each photo's distance to the data center parcel. Pick the building
    # whose geometric distance to the photos best matches those logged distances.
    obs = photos[photos["dist_to_parcel_m"].notna() & (photos["dist_to_parcel_m"] < 200)]
    opts = gpd.GeoSeries([Point(xy) for xy in zip(obs.lon, obs.lat)], crs="EPSG:4326").to_crs(crs)
    logged = obs["dist_to_parcel_m"].to_numpy(float)
    big = blds[blds.area > 800]
    near = big[big.distance(opts.union_all()) < 250]
    if len(near) and len(opts) >= 3:
        errs = np.array([np.median(np.abs(opts.distance(g).to_numpy() - logged)) for g in near.geometry])
        # small bias towards larger footprints (data centers are big boxes)
        score = errs - 2.0 * np.log10(near.area.to_numpy() / 1000).clip(0, None)
        i = int(np.argmin(score))
        tagged = near[(near.get("building", pd.Series(dtype=str)) == "data_center") | (near.get("telecom", pd.Series(dtype=str)) == "data_center")] if len(near) else near
        if len(tagged):
            # an explicit OSM data_center tag next to the photos beats the fit (photos may stand inside a campus parcel)
            j = int(np.argmin(tagged.distance(opts.union_all()).to_numpy()))
            return tagged.geometry.iloc[[j]], "osm data_center tag"
        return near.geometry.iloc[[i]], f"distance fit to field log (median error {errs[i]:.0f} m)"
    cand = blds[blds.intersects(cluster.union_all().buffer(60))]
    if not len(cand):
        cand = blds.assign(d=blds.distance(cluster.union_all())).nsmallest(3, "d")
    dist = np.array([cluster.distance(g).mean() for g in cand.geometry])
    score = cand.area.values / (1 + dist / 10) ** 2
    return cand.geometry.iloc[[int(np.argmax(score))]], "largest building by photo cluster"


def nearest(fp, gdf, crs) -> float | None:
    if gdf is None or not len(gdf):
        return None
    g = gdf.to_crs(crs)
    return round(float(g.distance(fp).min()), 1)


def run(site: str) -> dict:
    photos = pd.read_csv(CACHE / "ingest" / f"{site}_photos.csv")
    frames = pd.read_csv(CACHE / "ingest" / f"{site}_frames.csv")
    center = (float(photos.lat.median()), float(photos.lon.median()))
    crs = local_crs(*center)
    fp_s, method = locate_dc(site, photos, center, crs)
    building = fp_s.iloc[0]
    # site boundary: main building + field-log photos shot within 12 m of the parcel
    near = photos[photos["dist_to_parcel_m"] <= 12]
    if len(near) >= 3:
        pts = gpd.GeoSeries([Point(xy) for xy in zip(near.lon, near.lat)], crs="EPSG:4326").to_crs(crs)
        fp = pts.union_all().union(building).convex_hull
        method += " + parcel-edge photos"
    else:
        fp = building
    c = gpd.GeoSeries([fp.centroid], crs=crs).to_crs("EPSG:4326").iloc[0]
    q = center  # query centre stays the photo median so the HTTP cache is reused
    center = (c.y, c.x)

    blds = _fetch(q, {"building": True})
    res_b = blds[blds.get("building", pd.Series(dtype=str)).isin(RES_BUILDINGS)] if len(blds) else blds
    landuse = _fetch(q, {"landuse": True})
    res_lu = landuse[landuse.get("landuse", pd.Series(dtype=str)) == "residential"] if len(landuse) else landuse
    poi = _fetch(q, {"amenity": ["school", "kindergarten", "university"], "railway": ["station", "subway_entrance"],
                     "highway": "bus_stop", "leisure": ["park", "playground"]}, 1500)
    col = lambda k: poi[k] if k in poi else pd.Series([None] * len(poi), index=poi.index)
    schools = poi[col("amenity").isin(["school", "kindergarten", "university"])]
    subway = poi[col("railway").isin(["station", "subway_entrance"])]
    bus = poi[col("highway") == "bus_stop"]
    parks = poi[col("leisure").isin(["park", "playground"])]

    # setbacks are measured from the data center building, to residential buildings that are not the building itself
    res_bp = res_b.to_crs(crs) if len(res_b) else res_b
    if len(res_bp):
        res_bp = res_bp[~res_bp.intersects(building.buffer(-1))]
        res_b = res_bp.to_crs("EPSG:4326")
    ring = lambda r: int(res_bp.intersects(building.buffer(r)).sum()) if len(res_bp) else 0
    lu_share = {}
    if len(landuse):
        lu = landuse.to_crs(crs)
        lu = lu[lu.geometry.type.isin(["Polygon", "MultiPolygon"])]
        circle = fp.centroid.buffer(300)
        inter = lu.intersection(circle).area
        tot = circle.area
        for k, a in inter.groupby(lu["landuse"]).sum().sort_values(ascending=False).items():
            if a / tot > 0.01:
                lu_share[k] = round(float(a / tot), 3)
    d_bld = nearest(building, res_b, crs)
    dist_home = [d_bld] if d_bld is not None else [x for x in (nearest(building, res_lu, crs),) if x is not None]

    ctx = {
        "site": site,
        "dc_center": {"lat": round(center[0], 6), "lon": round(center[1], 6)},
        "dc_locate_method": method,
        "dc_footprint_m2": round(float(fp.area)),
        "dc_building_m2": round(float(building.area)),
        "dc_perimeter_m": round(float(fp.length)),
        "dist_residential_m": min(dist_home) if dist_home else None,
        "residential_buildings_within_61m": ring(FT200),
        "residential_buildings_within_152m": ring(FT500),
        "dist_school_m": nearest(building, schools, crs),
        "dist_subway_m": nearest(building, subway, crs),
        "dist_bus_stop_m": nearest(building, bus, crs),
        "dist_park_m": nearest(building, parks, crs),
        "landuse_300m": lu_share,
        "attribution": "© OpenStreetMap contributors (ODbL)",
    }

    # frames: frontage vs neighbour by distance to footprint (L19 also has logged sidewalk side)
    pts = gpd.GeoSeries([Point(xy) for xy in zip(frames.lon, frames.lat)], crs="EPSG:4326").to_crs(crs)
    frames["dist_dc_m"] = pts.distance(fp).round(1).values
    frames["zone"] = np.where(frames["dist_dc_m"] <= FRONTAGE_M, "dc_frontage", "neighbour")
    # where the field log names the sidewalk, trust it over GPS
    frames.loc[frames["side"].isin(["dc_side", "internal_road"]), "zone"] = "dc_frontage"
    frames.loc[frames["side"] == "opposite", "zone"] = "opposite"
    frames.to_csv(CACHE / "ingest" / f"{site}_frames.csv", index=False)
    ctx["frames_by_zone"] = frames["zone"].value_counts().to_dict()

    out = CACHE / "context"
    out.mkdir(exist_ok=True)
    (out / f"{site}.json").write_text(json.dumps(ctx, indent=1, ensure_ascii=False), encoding="utf-8")
    layers = []
    layers.append(gpd.GeoDataFrame({"layer": ["dc", "dc_building"]}, geometry=[fp, building], crs=crs).to_crs("EPSG:4326"))
    if len(res_b):
        layers.append(gpd.GeoDataFrame({"layer": ["residential"] * len(res_b)}, geometry=res_b.geometry.values, crs="EPSG:4326"))
    for name, g in (("school", schools), ("subway", subway), ("bus_stop", bus), ("park", parks)):
        if len(g):
            geom = g.to_crs(crs).geometry.centroid.to_crs("EPSG:4326") if name in ("school", "park") else g.geometry
            layers.append(gpd.GeoDataFrame({"layer": [name] * len(geom)}, geometry=geom.values, crs="EPSG:4326"))
    allg = pd.concat(layers, ignore_index=True)
    allg = allg[allg.geometry.type.isin(["Point", "Polygon", "MultiPolygon"])]
    (out / f"{site}_osm.geojson").write_text(allg.to_json(drop_id=True), encoding="utf-8")
    print(f"[{site}] {method}; footprint {ctx['dc_footprint_m2']} m2; home {ctx['dist_residential_m']} m;"
          f" school {ctx['dist_school_m']} m; subway {ctx['dist_subway_m']} m; zones {ctx['frames_by_zone']}", flush=True)
    return ctx


if __name__ == "__main__":
    for s in sys.argv[1:] or ["L19"]:
        run(s)


