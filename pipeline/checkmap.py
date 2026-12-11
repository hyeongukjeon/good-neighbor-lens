"""Dev helper: one PNG per site to verify the detected data center footprint and walk tracks.
python -m pipeline.checkmap [sites...]  -> outputs/checkmaps/<site>.png (local only)"""
import json
import sys

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import osmnx as ox
import pandas as pd
from shapely.geometry import shape

import pipeline.context  # noqa: F401  (overpass mirror + cache settings)
from pipeline.config import CACHE, REPO, SITES

OUT = REPO / "outputs" / "private" / "checkmaps"
OUT.mkdir(parents=True, exist_ok=True)

for site in sys.argv[1:] or list(SITES):
    cj = CACHE / "context" / f"{site}.json"
    if not cj.exists():
        continue
    ctx = json.loads(cj.read_text(encoding="utf-8"))
    gj = json.loads((CACHE / "context" / f"{site}_osm.geojson").read_text(encoding="utf-8"))
    dc = [shape(f["geometry"]) for f in gj["features"] if f["properties"]["layer"] == "dc"]
    c = (ctx["dc_center"]["lat"], ctx["dc_center"]["lon"])
    blds = ox.features_from_point(c, tags={"building": True}, dist=300)
    blds = blds[blds.geometry.type.isin(["Polygon", "MultiPolygon"])]
    ph = pd.read_csv(CACHE / "ingest" / f"{site}_photos.csv")
    fr = pd.read_csv(CACHE / "ingest" / f"{site}_frames.csv")
    fig, ax = plt.subplots(figsize=(8, 8), dpi=110)
    blds.plot(ax=ax, color="#ddd", edgecolor="#aaa", linewidth=0.4)
    gpd.GeoSeries(dc, crs="EPSG:4326").plot(ax=ax, color="#e8505b", alpha=0.6, edgecolor="#900")
    colors = {"dc_frontage": "#e8505b", "neighbour": "#3b7dd8", "opposite": "#2a9d55"}
    for z, g in fr.groupby(fr.get("zone", pd.Series(["neighbour"] * len(fr)))):
        ax.scatter(g.lon, g.lat, s=9, c=colors.get(z, "#333"), label=f"frames: {z}")
    ax.scatter(ph.lon, ph.lat, s=22, marker="^", c="#222", label="photos")
    for v, g in fr.groupby("video"):
        ax.annotate(v[-4:], (g.lon.iloc[0], g.lat.iloc[0]), fontsize=7)
    ax.set_xlim(c[1] - 0.0028, c[1] + 0.0028)
    ax.set_ylim(c[0] - 0.0022, c[0] + 0.0022)
    ax.set_title(f"{site} {SITES[site][1]}: {ctx['dc_locate_method']}, {ctx['dc_footprint_m2']} m²")
    ax.legend(loc="lower left", fontsize=7)
    ax.set_xticks([]); ax.set_yticks([])
    fig.tight_layout()
    fig.savefig(OUT / f"{site}.png")
    plt.close(fig)
    print("wrote", site)
