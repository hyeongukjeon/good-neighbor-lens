"""Snap walk frames and photos onto the sidewalk.

Every photo and video frame was taken on a sidewalk, but phone GPS and the speed-based interpolation
put some of them on the carriageway. For each point we find the nearest OSM drive road, decide which
side of it the walker was on, and move the point to that side's sidewalk centre line
(road half-width + 2 m). Along one video the side is smoothed over neighbouring frames, so GPS noise
cannot flip a walker across the road. A point near a mapped footway/pedestrian path (inside a complex, a plaza)
goes onto that path instead; points far from both are left alone.

python -m pipeline.snap [SITE ...]   (run after summarise/export; idempotent: the raw positions are
kept in cache/snap/<site>_raw.json and every run starts from them)
"""
import json
import math
import sys

import osmnx as ox

from pipeline.config import CACHE, PUBLIC, SITES

ox.settings.cache_folder = str(CACHE / "osm_http")
ox.settings.use_cache = True
ox.settings.overpass_url = "https://maps.mail.ru/osm/tools/overpass/api"
ox.settings.overpass_rate_limit = False
ox.settings.requests_timeout = 180

ROAD_W = {"motorway": 24, "trunk": 22, "primary": 20, "secondary": 15, "tertiary": 11, "unclassified": 8,
          "residential": 7, "living_street": 5, "service": 5}
SIDEWALK = 2.0      # sidewalk centre beyond the kerb (m)
NEAR_KERB = 14.0    # snap to a road's sidewalk only within this distance of its kerb (m)
FOOT_MAX = 12.0     # snap onto a mapped footway within this distance
SMOOTH = 3          # frames on each side used to vote the walking side


def road_width(hw, lanes) -> float:
    try:
        n = float(str(lanes).split(";")[0])
        if n > 0:
            return max(5.0, n * 3.2 + (2.0 if n >= 4 else 0.0))
    except (TypeError, ValueError):
        pass
    return ROAD_W.get(hw, 7)


class Proj:
    def __init__(self, lat0, lon0):
        self.lat0, self.lon0 = lat0, lon0
        self.kx, self.ky = 111320 * math.cos(math.radians(lat0)), 110540

    def fwd(self, lon, lat):
        return (lon - self.lon0) * self.kx, (lat - self.lat0) * self.ky

    def inv(self, x, y):
        return self.lon0 + x / self.kx, self.lat0 + y / self.ky


def roads(points, proj):
    lats = [p["lat"] for p in points]
    lons = [p["lon"] for p in points]
    pad = 0.0012
    g = ox.graph_from_bbox((min(lons) - pad, min(lats) - pad, max(lons) + pad, max(lats) + pad),
                           network_type="drive", simplify=True, retain_all=True)
    edges = ox.graph_to_gdfs(g, nodes=False)
    out, seen = [], set()
    for _, r in edges.iterrows():
        hw = r["highway"][0] if isinstance(r["highway"], list) else r["highway"]
        lanes = r.get("lanes")
        lanes = lanes[0] if isinstance(lanes, list) else lanes
        coords = list(r.geometry.coords)
        k = (round(coords[0][0], 6), round(coords[0][1], 6), round(coords[-1][0], 6), round(coords[-1][1], 6))
        if k in seen or (k[2], k[3], k[0], k[1]) in seen:
            continue
        seen.add(k)
        out.append({"w": road_width(hw, lanes), "pts": [proj.fwd(x, y) for x, y in coords]})
    return out


def footways(points, proj):
    lats = [p["lat"] for p in points]
    lons = [p["lon"] for p in points]
    pad = 0.0012
    try:
        f = ox.features_from_bbox((min(lons) - pad, min(lats) - pad, max(lons) + pad, max(lats) + pad),
                                  {"highway": ["footway", "pedestrian", "path", "steps", "living_street"]})
    except Exception:  # noqa: BLE001
        return []
    f = f[f.geometry.geom_type == "LineString"]
    return [{"w": 0.0, "pts": [proj.fwd(x, y) for x, y in g.coords]} for g in f.geometry]


def buildings(points, proj):
    from shapely.geometry import Polygon
    lats = [p["lat"] for p in points]
    lons = [p["lon"] for p in points]
    pad = 0.0008
    try:
        b = ox.features_from_bbox((min(lons) - pad, min(lats) - pad, max(lons) + pad, max(lats) + pad), {"building": True})
    except Exception:  # noqa: BLE001
        return []
    out = []
    for g in b.geometry:
        for poly in getattr(g, "geoms", [g]):
            if poly.geom_type == "Polygon":
                out.append(Polygon([proj.fwd(x, y) for x, y in poly.exterior.coords]))
    return out


def outside(x, y, blds, gap=2.5):
    """A point inside a footprint goes to the nearest facade, `gap` metres out."""
    from shapely.geometry import Point
    pt = Point(x, y)
    for poly in blds:
        if poly.contains(pt):
            edge = poly.exterior.interpolate(poly.exterior.project(pt))
            dx, dy = edge.x - x, edge.y - y
            L = math.hypot(dx, dy) or 1.0
            return edge.x + dx / L * gap, edge.y + dy / L * gap, True
    return x, y, False


def nearest(x, y, rs):
    """(distance, road index, segment start, segment end, signed side) of the nearest road segment."""
    best = None
    for i, r in enumerate(rs):
        for (x1, y1), (x2, y2) in zip(r["pts"], r["pts"][1:]):
            dx, dy = x2 - x1, y2 - y1
            L2 = dx * dx + dy * dy
            if L2 == 0:
                continue
            t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / L2))
            px, py = x1 + dx * t, y1 + dy * t
            d = math.hypot(x - px, y - py)
            if best is None or d < best[0]:
                side = 1 if (dx * (y - y1) - dy * (x - x1)) >= 0 else -1
                best = (d, i, (px, py), (dx, dy), side)
    return best


def snap_site(site: str) -> dict:
    raw_path = CACHE / "snap" / f"{site}_raw.json"
    pts_path = PUBLIC / "points" / f"{site}.json"
    pts = json.loads(pts_path.read_text(encoding="utf-8"))
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    if raw_path.exists():
        raw = json.loads(raw_path.read_text(encoding="utf-8"))
    else:
        raw = {p["id"]: [p["lat"], p["lon"]] for p in pts}
        raw_path.write_text(json.dumps(raw), encoding="utf-8")
    for p in pts:
        p["lat"], p["lon"] = raw[p["id"]]
    proj = Proj(sum(p["lat"] for p in pts) / len(pts), sum(p["lon"] for p in pts) / len(pts))
    rs = roads(pts, proj)
    fw = footways(pts, proj)
    blds = buildings(pts, proj)

    near = {}
    for p in pts:
        x, y = proj.fwd(p["lon"], p["lat"])
        near[p["id"]] = (x, y, nearest(x, y, rs))
    # smooth the walking side along each video (same road only)
    side = {pid: (n[2][4] if n[2] else 0) for pid, n in near.items()}
    by_video = {}
    for p in pts:
        if p["kind"] == "frame" and p.get("video"):
            by_video.setdefault(p["video"], []).append(p)
    # the field log says which sidewalk some videos walked: the data-center side or the opposite one
    summ = json.loads((PUBLIC / "summary" / f"{site}.json").read_text(encoding="utf-8"))
    logged = {v: (i.get("side") or "") for v, i in (summ.get("public_life", {}).get("by_video") or {}).items()}
    ctx = json.loads((PUBLIC / "context" / f"{site}.geojson").read_text(encoding="utf-8"))
    dcf = next(f for f in ctx["features"] if f["properties"].get("layer") == "dc_building")
    ring = dcf["geometry"]["coordinates"][0] if dcf["geometry"]["type"] == "Polygon" else dcf["geometry"]["coordinates"][0][0]
    dcx, dcy = proj.fwd(sum(c[0] for c in ring) / len(ring), sum(c[1] for c in ring) / len(ring))
    for vid, frames in by_video.items():
        frames.sort(key=lambda q: q.get("walk_m") or 0)
        toward = {"dc_side": 1, "internal_road": 1, "opposite": -1}.get(logged.get(vid, ""), 0)
        for i, p in enumerate(frames):
            n = near[p["id"]][2]
            if not n:
                continue
            if toward:
                (px, py), (dx, dy) = n[2], n[3]
                dc_side = 1 if (dx * (dcy - py) - dy * (dcx - px)) >= 0 else -1
                side[p["id"]] = dc_side * toward
                continue
            votes = 0.0
            for q in frames[max(0, i - SMOOTH): i + SMOOTH + 1]:
                m = near[q["id"]][2]
                if m and m[1] == n[1]:
                    votes += m[4] * max(0.5, min(6.0, m[0]))  # far-from-centre frames are surer of their side
            side[p["id"]] = 1 if votes >= 0 else -1

    moved, dist, on_foot = 0, [], 0
    for p in pts:
        x, y, n = near[p["id"]]
        target = None
        if n and n[0] <= rs[n[1]]["w"] / 2 + NEAR_KERB:
            d, i, (px, py), (dx, dy), _ = n
            L = math.hypot(dx, dy)
            nx, ny = -dy / L, dx / L
            off = side[p["id"]] * (rs[i]["w"] / 2 + SIDEWALK)
            target = (px + nx * off, py + ny * off)
        f = nearest(x, y, fw) if fw else None
        # a footway wins only where there is no nearby road, or where it is that road's mapped sidewalk
        # (within 6 m of the sidewalk position on the walker's side), never a path across a park
        if f and f[0] <= FOOT_MAX and (target is None or math.hypot(f[2][0] - target[0], f[2][1] - target[1]) < 6.0):
            target = f[2]
            on_foot += 1
        sx, sy = target if target is not None else (x, y)
        sx, sy, inside = outside(sx, sy, blds)
        if target is None and not inside:
            continue
        dist.append(math.hypot(sx - x, sy - y))
        lon, lat = proj.inv(sx, sy)
        p["lat"], p["lon"] = round(lat, 6), round(lon, 6)
        moved += 1
    pts_path.write_text(json.dumps(pts, ensure_ascii=False), encoding="utf-8")

    ev_path = PUBLIC / "evidence" / f"{site}.json"
    if ev_path.exists():
        pos = {p["id"]: (p["lat"], p["lon"]) for p in pts}
        ev = json.loads(ev_path.read_text(encoding="utf-8"))
        for e in ev:
            if e["id"] in pos:
                e["lat"], e["lon"] = pos[e["id"]]
        ev_path.write_text(json.dumps(ev, ensure_ascii=False), encoding="utf-8")
    dist.sort()
    return {"site": site, "points": len(pts), "snapped": moved, "to_footway": on_foot,
            "median_move_m": round(dist[len(dist) // 2], 1) if dist else 0, "max_move_m": round(dist[-1], 1) if dist else 0}


if __name__ == "__main__":
    for s in sys.argv[1:] or list(SITES):
        print(snap_site(s))
