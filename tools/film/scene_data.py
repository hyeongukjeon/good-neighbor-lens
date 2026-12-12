"""Export one site's 3D scene data (local metres) for the Blender film shots.

python tools/film/scene_data.py L19 L05 seoul  ->  outputs/film/data/<site>.json
Buildings and roads come from OpenStreetMap (osmnx, cached); walk points, zones and counts from the
published data in web/public/data. Nothing private: photo ids and positions only.
"""
import json
import math
import sys
from pathlib import Path

import osmnx as ox

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pipeline.snap import road_width  # noqa: E402  same carriageway widths as the sidewalk snapping

REPO = Path(__file__).resolve().parents[2]
PUB = REPO / "web" / "public" / "data"
OUT = REPO / "outputs" / "film" / "data"
ox.settings.cache_folder = str(REPO / "cache" / "osm_http")
ox.settings.use_cache = True
ox.settings.overpass_url = "https://maps.mail.ru/osm/tools/overpass/api"
ox.settings.overpass_rate_limit = False
ox.settings.requests_timeout = 180

RADIUS = 320
ROAD_W = {"motorway": 24, "trunk": 22, "primary": 20, "secondary": 15, "tertiary": 11, "unclassified": 8,
          "residential": 7, "living_street": 5, "service": 4.5}


class Proj:
    def __init__(self, lat0, lon0):
        self.lat0, self.lon0 = lat0, lon0
        self.kx = 111320 * math.cos(math.radians(lat0))
        self.ky = 110540

    def __call__(self, lon, lat):
        return round((lon - self.lon0) * self.kx, 2), round((lat - self.lat0) * self.ky, 2)


def levels(row) -> float:
    for k in ("height",):
        v = row.get(k)
        try:
            if v and v == v:
                return float(str(v).replace("m", "").split(";")[0])
        except ValueError:
            pass
    v = row.get("building:levels")
    try:
        if v and v == v:
            return float(str(v).split(";")[0]) * 3.2
    except ValueError:
        pass
    b = str(row.get("building") or "")
    return {"apartments": 42.0, "house": 8.0, "detached": 8.0, "school": 14.0, "commercial": 20.0, "office": 28.0,
            "retail": 9.0, "church": 14.0, "industrial": 12.0, "garage": 4.0, "data_center": 36.0}.get(b, 13.0)


def rings(geom, proj):
    polys = [geom] if geom.geom_type == "Polygon" else list(getattr(geom, "geoms", []))
    out = []
    for p in polys:
        if p.geom_type != "Polygon" or p.area <= 0:
            continue
        out.append([proj(x, y) for x, y in list(p.exterior.coords)[:-1]])
    return out


def site(code: str) -> dict:
    pts = json.loads((PUB / "points" / f"{code}.json").read_text(encoding="utf-8"))
    ctx = json.loads((PUB / "context" / f"{code}.geojson").read_text(encoding="utf-8"))
    dc = next(f for f in ctx["features"] if f["properties"].get("layer") == "dc_building")
    ring = dc["geometry"]["coordinates"][0] if dc["geometry"]["type"] == "Polygon" else dc["geometry"]["coordinates"][0][0]
    lon0 = sum(c[0] for c in ring) / len(ring)
    lat0 = sum(c[1] for c in ring) / len(ring)
    proj = Proj(lat0, lon0)

    b = ox.features_from_point((lat0, lon0), {"building": True}, dist=RADIUS)
    b = b[b.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]
    from shapely.geometry import shape
    dc_geom = shape(dc["geometry"])
    homes = {"apartments", "house", "residential", "detached", "terrace", "dormitory", "semidetached_house"}
    buildings = []
    for _, r in b.iterrows():
        g = r.geometry
        rs = rings(g, proj)
        if not rs:
            continue
        is_dc = g.representative_point().within(dc_geom.buffer(0.00002)) and g.area > dc_geom.area * 0.3
        h = levels(r)
        buildings.append({"rings": rs, "h": round(min(max(h, 4.0), 120.0), 1), "dc": bool(is_dc),
                          "home": str(r.get("building")) in homes})

    try:
        g = ox.graph_from_point((lat0, lon0), dist=RADIUS + 60, network_type="drive", simplify=True, retain_all=True)
        edges = ox.graph_to_gdfs(g, nodes=False)
    except Exception as e:  # noqa: BLE001
        print("roads failed", e)
        edges = None
    roads = []
    if edges is not None:
        seen = set()
        for _, r in edges.iterrows():
            hw = r["highway"][0] if isinstance(r["highway"], list) else r["highway"]
            line = r.geometry
            key = tuple(round(c, 6) for c in line.coords[0] + line.coords[-1])
            if key in seen or key[2:] + key[:2] in seen:
                continue
            seen.add(key)
            lanes = r.get("lanes")
            lanes = lanes[0] if isinstance(lanes, list) else lanes
            roads.append({"w": road_width(hw, lanes), "kind": hw, "pts": [proj(x, y) for x, y in line.coords]})
    foot = []
    try:
        f = ox.features_from_point((lat0, lon0), {"highway": ["footway", "pedestrian", "path", "steps"]}, dist=RADIUS)
        f = f[f.geometry.geom_type == "LineString"]
        foot = [[proj(x, y) for x, y in g.coords] for g in f.geometry]
    except Exception as e:  # noqa: BLE001
        print("footways failed", e)

    walk = []
    for p in pts:
        x, y = proj(p["lon"], p["lat"])
        walk.append({"id": p["id"], "kind": p["kind"], "x": x, "y": y, "zone": p["zone"], "video": p.get("video"),
                     "walk_m": p.get("walk_m"), "people": p.get("people_count"), "blank": p.get("blank_wall_ratio"),
                     "img": (PUB / "img" / code / f"{p['id']}.jpg").exists()})
    summ = json.loads((PUB / "summary" / f"{code}.json").read_text(encoding="utf-8"))
    from shapely.geometry import Polygon as P2
    dc_local = P2(rings(dc_geom, proj)[0])
    setback = {str(r): [(round(x, 2), round(y, 2)) for x, y in dc_local.buffer(r, quad_segs=24).exterior.coords] for r in (61, 152)}
    for bl in buildings:
        try:
            bl["d_dc"] = round(P2(bl["rings"][0]).distance(dc_local), 1)
        except Exception:  # noqa: BLE001
            bl["d_dc"] = None
    return {"site": code, "lat0": lat0, "lon0": lon0, "dc_ring": rings(dc_geom, proj)[0], "setback": setback, "buildings": buildings,
            "roads": roads, "footways": foot, "walk": walk, "summary": {k: summ[k] for k in ("good_neighbor_score", "frontage", "public_life", "context")}}


def seoul() -> dict:
    sites = json.loads((PUB / "sites.json").read_text(encoding="utf-8"))
    lat0, lon0 = 37.5450, 126.9800
    proj = Proj(lat0, lon0)
    out = {"site": "seoul", "sites": []}
    for s in sites:
        x, y = proj(s["lon"], s["lat"])
        out["sites"].append({"site": s["site"], "area": s.get("area"), "ped": s.get("ped_per_100m"), "score": s.get("score"), "rank": s.get("rank"), "x": x, "y": y})
    try:
        city = ox.geocode_to_gdf("Seoul, South Korea").geometry.iloc[0]
        out["boundary"] = rings(city.simplify(0.002), proj)
    except Exception as e:  # noqa: BLE001
        print("boundary failed", e)
    try:
        w = ox.features_from_place("Seoul, South Korea", {"water": "river"})
        w = w[w.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]
        out["river"] = [r for g in w.geometry for r in rings(g.simplify(0.0004), proj) if len(r) > 3]
    except Exception as e:  # noqa: BLE001
        print("river failed", e)
    return out


# Well-known data center markets (approximate city coordinates) for the prologue globe. No counts or capacities
# are claimed from these; they only illustrate that data centers are being built on every continent.
HUBS = [("N. Virginia", 39.0, -77.5), ("Oregon", 45.6, -121.2), ("Dallas", 32.8, -96.8), ("Silicon Valley", 37.4, -122.0),
        ("Chicago", 41.9, -87.6), ("Phoenix", 33.4, -112.0), ("Montreal", 45.5, -73.6), ("Sao Paulo", -23.5, -46.6),
        ("Queretaro", 20.6, -100.4), ("Santiago", -33.4, -70.6), ("Dublin", 53.3, -6.3), ("London", 51.5, -0.1),
        ("Amsterdam", 52.4, 4.9), ("Frankfurt", 50.1, 8.7), ("Paris", 48.9, 2.3), ("Stockholm", 59.3, 18.1),
        ("Madrid", 40.4, -3.7), ("Milan", 45.5, 9.2), ("Warsaw", 52.2, 21.0), ("Johannesburg", -26.2, 28.0),
        ("Lagos", 6.5, 3.4), ("Nairobi", -1.3, 36.8), ("Dubai", 25.2, 55.3), ("Riyadh", 24.7, 46.7), ("Mumbai", 19.1, 72.9),
        ("Chennai", 13.1, 80.3), ("Singapore", 1.35, 103.8), ("Jakarta", -6.2, 106.8), ("Hong Kong", 22.3, 114.2),
        ("Shanghai", 31.2, 121.5), ("Beijing", 39.9, 116.4), ("Tokyo", 35.7, 139.7), ("Osaka", 34.7, 135.5),
        ("Seoul", 37.55, 126.98), ("Taipei", 25.0, 121.5), ("Sydney", -33.9, 151.2), ("Melbourne", -37.8, 145.0)]


def world() -> dict:
    """Land as a dot matrix (1.4 degree grid, Natural Earth countries shipped with QGIS) + market hubs."""
    import geopandas as gpd
    from shapely.geometry import Point
    from shapely.prepared import prep
    src = Path(r"C:/Program Files/QGIS 3.40.10/apps/qgis-ltr/resources/data/world_map.gpkg")
    land = prep(gpd.read_file(src, layer="countries").geometry.union_all().buffer(0))
    dots, step = [], 1.4
    lat = -58.0
    while lat <= 78:
        n = max(1, int(round(360 / step * math.cos(math.radians(lat)))))  # equal-area-ish spacing
        for i in range(n):
            lon = -180 + 360 * (i + 0.5) / n
            if land.contains(Point(lon, lat)):
                dots.append((round(lat, 2), round(lon, 2)))
        lat += step
    return {"site": "world", "dots": dots, "hubs": [{"name": n, "lat": la, "lon": lo} for n, la, lo in HUBS]}


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for code in sys.argv[1:]:
        d = seoul() if code == "seoul" else world() if code == "world" else site(code)
        (OUT / f"{code}.json").write_text(json.dumps(d), encoding="utf-8")
        print(code, {k: len(v) for k, v in d.items() if isinstance(v, list)})
