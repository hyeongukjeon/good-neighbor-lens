import { useEffect, useRef } from "react";
import maplibregl from "./maplibre";
import type { GeoJSONSource, Map as MlMap } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import type { PointRow, SiteRow } from "./types";
import { scoreColor } from "./data";

export type Metric = "blank_wall_ratio" | "greenery" | "people_count" | "zone";

export const BASEMAPS: Record<string, { name: string; url: string }> = {
  positron: { name: "Positron (OpenFreeMap)", url: "https://tiles.openfreemap.org/styles/positron" },
  bright: { name: "Bright (OpenFreeMap)", url: "https://tiles.openfreemap.org/styles/bright" },
  liberty: { name: "Liberty (OpenFreeMap)", url: "https://tiles.openfreemap.org/styles/liberty" },
  carto_light: { name: "Positron (CARTO)", url: "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json" },
  carto_dark: { name: "Dark Matter (CARTO)", url: "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json" },
  carto_voyager: { name: "Voyager (CARTO)", url: "https://basemaps.cartocdn.com/gl/voyager-gl-style/style.json" },
};

const SEOUL: [number, number] = [126.955, 37.535];

const metricColor = (m: Metric): any => {
  switch (m) {
    case "blank_wall_ratio":
      return ["case", ["==", ["get", "blank_wall_ratio"], null], "#b8bfbf",
        ["interpolate", ["linear"], ["get", "blank_wall_ratio"], 0.3, "#2f8f6b", 0.6, "#d9a441", 0.85, "#e07b39", 1, "#b23a2a"]];
    case "greenery":
      return ["interpolate", ["linear"], ["get", "greenery"], 0, "#e9e4d4", 0.1, "#b6d7a8", 0.25, "#5fae6e", 0.45, "#1f7a4d"];
    case "people_count":
      return ["interpolate", ["linear"], ["get", "people_count"], 0, "#dfe3e3", 1, "#9ad1d8", 4, "#2a9fb5", 10, "#0b5f7a"];
    case "zone":
      return ["match", ["get", "zone"], "dc_frontage", "#c8553d", "opposite", "#2f8f6b", "#3b7dd8"];
  }
};

interface Props {
  basemap: string;
  sites: SiteRow[];
  site: string | null;
  points: PointRow[] | null;
  context: any | null;
  metric: Metric;
  selectedPoint: string | null;
  hoverSite: string | null;
  evidenceIds: Set<string>;
  highlightIds?: Set<string>;
  onSelectSite: (s: string | null) => void;
  onSelectPoint: (id: string) => void;
  onHoverSite: (s: string | null) => void;
}

const emptyFC = { type: "FeatureCollection", features: [] } as any;

export default function MapView(p: Props) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<MlMap | null>(null);
  const markers = useRef<Map<string, { m: maplibregl.Marker; el: HTMLDivElement }>>(new Map());
  const ready = useRef(false);
  const cb = useRef(p);
  cb.current = p;

  // ---- init map once
  useEffect(() => {
    const m = new maplibregl.Map({
      container: el.current!,
      style: BASEMAPS[p.basemap]?.url ?? BASEMAPS.positron.url,
      center: SEOUL,
      zoom: 10.6,
      attributionControl: false,
      maxPitch: 60,
    });
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "bottom-right");
    m.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: "Analysis © Good Neighbor Lens · OSM data © OpenStreetMap contributors (ODbL)" }), "bottom-left");
    m.addControl(new maplibregl.ScaleControl({ maxWidth: 90 }), "bottom-left");
    map.current = m;
    m.on("style.load", () => {
      addLayers(m);
      ready.current = true;
      sync();
    });
    return () => m.remove();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ---- basemap switch
  useEffect(() => {
    const m = map.current;
    if (!m) return;
    ready.current = false;
    m.setStyle(BASEMAPS[p.basemap]?.url ?? BASEMAPS.positron.url);
  }, [p.basemap]);

  function addLayers(m: MlMap) {
    m.addSource("context", { type: "geojson", data: emptyFC });
    m.addSource("points", { type: "geojson", data: emptyFC });
    m.addLayer({ id: "res-fill", type: "fill", source: "context", filter: ["==", ["get", "layer"], "residential"],
      paint: { "fill-color": "#f2c48d", "fill-opacity": 0.35 } });
    m.addLayer({ id: "park-pt", type: "circle", source: "context", filter: ["==", ["get", "layer"], "park"],
      paint: { "circle-radius": 4, "circle-color": "#7fbf7f", "circle-stroke-width": 1, "circle-stroke-color": "#fff" } });
    m.addLayer({ id: "dc-fill", type: "fill", source: "context", filter: ["==", ["get", "layer"], "dc"],
      paint: { "fill-color": "#c8553d", "fill-opacity": 0.1 } });
    m.addLayer({ id: "dc-bld", type: "fill", source: "context", filter: ["==", ["get", "layer"], "dc_building"],
      paint: { "fill-color": "#5b6366", "fill-opacity": 0.35 } });
    m.addLayer({ id: "dc-line", type: "line", source: "context", filter: ["==", ["get", "layer"], "dc"],
      paint: { "line-color": "#c8553d", "line-width": 2, "line-dasharray": [2, 1.5] } });
    m.addLayer({ id: "school-pt", type: "circle", source: "context", filter: ["==", ["get", "layer"], "school"],
      paint: { "circle-radius": 5, "circle-color": "#8e6bbf", "circle-stroke-width": 1.5, "circle-stroke-color": "#fff" } });
    m.addLayer({ id: "subway-pt", type: "circle", source: "context", filter: ["==", ["get", "layer"], "subway"],
      paint: { "circle-radius": 5, "circle-color": "#1f5fbf", "circle-stroke-width": 1.5, "circle-stroke-color": "#fff" } });
    m.addLayer({ id: "pts-halo", type: "circle", source: "points",
      paint: { "circle-radius": ["case", ["boolean", ["feature-state", "sel"], false], 11, ["==", ["get", "hl"], 1], 10, 0], "circle-color": ["case", ["==", ["get", "hl"], 1], "#f4c95d", "#10302e"], "circle-opacity": ["case", ["==", ["get", "hl"], 1], 0.85, 0.18] } });
    m.addLayer({ id: "pts", type: "circle", source: "points",
      paint: {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 15, ["case", ["==", ["get", "kind"], "photo"], 4.5, 3.2], 18, ["case", ["==", ["get", "kind"], "photo"], 8, 6]],
        "circle-color": metricColor("blank_wall_ratio"),
        "circle-stroke-width": ["case", ["boolean", ["feature-state", "sel"], false], 2.5, ["==", ["get", "ev"], 1], 1.4, 0.6],
        "circle-stroke-color": ["case", ["boolean", ["feature-state", "sel"], false], "#10302e", "#ffffff"],
      } });
    m.on("click", "pts", (e) => {
      const f = e.features?.[0];
      if (f) cb.current.onSelectPoint(String(f.properties!.id));
    });
    const pop = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 10, className: "pt-pop" });
    const pct = (v: any) => (v === null || v === undefined || v === "null" ? "–" : `${Math.round(Number(v) * 100)}%`);
    const ZN: Record<string, string> = { dc_frontage: "Data center frontage", neighbour: "Neighbour block", opposite: "Opposite sidewalk" };
    m.on("mousemove", "pts", (e) => {
      m.getCanvas().style.cursor = "pointer";
      const f = e.features?.[0];
      if (!f) return;
      const q = f.properties as any;
      pop.setLngLat((f.geometry as any).coordinates).setHTML(
        `<div class="pp-h"><span class="mono">${q.id}</span>${q.ev == 1 ? '<span class="pp-cam">image</span>' : ""}</div>` +
          `<div class="pp-z">${ZN[q.zone] ?? q.zone}${q.kind === "frame" && q.walk_m != null ? ` · ${Math.round(q.walk_m)} m` : q.kind === "photo" ? " · photo" : ""}</div>` +
          `<div class="pp-g"><span>Blank wall</span><b>${pct(q.blank_wall_ratio)}</b><span>Greenery</span><b>${pct(q.greenery)}</b>` +
          `<span>Fence</span><b>${pct(q.fence_share)}</b><span>People</span><b>${q.people_count}</b></div>`,
      ).addTo(m);
    });
    m.on("mouseleave", "pts", () => {
      m.getCanvas().style.cursor = "";
      pop.remove();
    });
  }

  // ---- site markers (HTML for crisp typography), decluttered in screen space
  const framed = useRef(false);
  function declutter() {
    const m = map.current;
    if (!m) return;
    const placed: { x0: number; y0: number; x1: number; y1: number }[] = [];
    const items = [...markers.current.values()].map((v) => ({ v, p: m.project(v.m.getLngLat()), w: v.el.offsetWidth || 90 }));
    // dots themselves are obstacles too
    items.forEach((it) => placed.push({ x0: it.p.x - 7, y0: it.p.y - 7, x1: it.p.x + 7, y1: it.p.y + 7 }));
    items.sort((a, b) => a.p.x - b.p.x);
    const H = 26;
    for (const it of items) {
      const cands: [number, number][] = [[1, 0], [-1, 0], [1, -18], [1, 18], [-1, -18], [-1, 18], [1, -36], [1, 36]];
      let pick: [number, number] = [1, 0];
      for (const [side, dy] of cands) {
        const x0 = side > 0 ? it.p.x + 2 : it.p.x - it.w - 2 + 16;
        const box = { x0: side > 0 ? x0 + 6 : x0, y0: it.p.y + dy - H / 2, x1: (side > 0 ? x0 + 6 : x0) + it.w - 16, y1: it.p.y + dy + H / 2 };
        const hit = placed.slice(items.length).some((b) => box.x0 < b.x1 && box.x1 > b.x0 && box.y0 < b.y1 && box.y1 > b.y0) ||
          items.some((o) => o !== it && box.x0 < o.p.x + 7 && box.x1 > o.p.x - 7 && box.y0 < o.p.y + 7 && box.y1 > o.p.y - 7);
        if (!hit) { pick = [side, dy]; placed.push(box); break; }
      }
      const [side, dy] = pick;
      it.v.el.classList.toggle("flip", side < 0);
      // anchor centre: shift so the dot sits on the true point
      it.v.m.setOffset([side > 0 ? it.w / 2 - 12 : -(it.w / 2 - 12), dy]);
      it.v.el.classList.toggle("nudged", dy !== 0);
    }
  }
  useEffect(() => {
    const m = map.current;
    if (!m) return;
    const f = () => declutter();
    m.on("zoomend", f);
    m.once("idle", f);
    return () => { m.off("zoomend", f); };
  }, []);

  useEffect(() => {
    const m = map.current;
    if (!m) return;
    const seen = new Set<string>();
    for (const s of p.sites) {
      seen.add(s.site);
      let rec = markers.current.get(s.site);
      if (!rec) {
        const div = document.createElement("div");
        div.className = "site-marker";
        div.innerHTML = `<span class="sm-dot"></span><span class="sm-code"></span><span class="sm-score"></span>`;
        div.addEventListener("click", (ev) => { ev.stopPropagation(); cb.current.onSelectSite(s.site); });
        div.addEventListener("mouseenter", () => cb.current.onHoverSite(s.site));
        div.addEventListener("mouseleave", () => cb.current.onHoverSite(null));
        const mk = new maplibregl.Marker({ element: div, anchor: "center" }).setLngLat([s.lon, s.lat]).addTo(m);
        rec = { m: mk, el: div };
        markers.current.set(s.site, rec);
      }
      rec.m.setLngLat([s.lon, s.lat]);
      (rec.el.querySelector(".sm-code") as HTMLElement).textContent = s.site;
      (rec.el.querySelector(".sm-score") as HTMLElement).textContent = s.score === null ? "–" : String(s.score);
      (rec.el.querySelector(".sm-dot") as HTMLElement).style.background = scoreColor(s.score);
    }
    for (const [k, v] of markers.current) if (!seen.has(k)) { v.m.remove(); markers.current.delete(k); }
    if (!cb.current.site && p.sites.length && !framed.current) {
      framed.current = true;
      const bb = new maplibregl.LngLatBounds();
      p.sites.forEach((x) => bb.extend([x.lon, x.lat]));
      m.fitBounds(bb, { padding: { top: 110, bottom: 110, left: 110, right: 110 }, maxZoom: 12.5, duration: 0 });
    }
    requestAnimationFrame(() => declutter());
  }, [p.sites]);

  useEffect(() => {
    for (const [k, v] of markers.current) {
      v.el.classList.toggle("is-hover", k === p.hoverSite);
      v.el.classList.toggle("is-active", k === p.site);
      v.el.classList.toggle("is-dim", !!p.site && k !== p.site);
    }
  }, [p.hoverSite, p.site, p.sites]);

  // ---- data sync
  const sync = () => {
    const m = map.current;
    if (!m || !ready.current) return;
    const cur = cb.current;
    (m.getSource("context") as GeoJSONSource)?.setData(cur.context ?? emptyFC);
    const fc = {
      type: "FeatureCollection",
      features: (cur.points ?? []).map((pt, i) => ({
        type: "Feature", id: i,
        geometry: { type: "Point", coordinates: [pt.lon, pt.lat] },
        properties: { ...pt, ev: cur.evidenceIds.has(pt.id) ? 1 : 0, hl: cur.highlightIds?.has(pt.id) ? 1 : 0 },
      })),
    };
    (m.getSource("points") as GeoJSONSource)?.setData(fc as any);
    if (m.getLayer("pts")) m.setPaintProperty("pts", "circle-color", metricColor(cur.metric));
    setTimeout(() => highlight(), 50);
  };

  const highlight = () => {
    const m = map.current;
    const cur = cb.current;
    if (!m || !ready.current || !cur.points) return;
    cur.points.forEach((pt, i) => m.setFeatureState({ source: "points", id: i }, { sel: pt.id === cur.selectedPoint }));
  };

  useEffect(sync, [p.context, p.points, p.metric, p.evidenceIds, p.highlightIds]);
  useEffect(highlight, [p.selectedPoint]);

  // ---- camera
  useEffect(() => {
    const m = map.current;
    if (!m) return;
    if (!p.site) {
      const b = new maplibregl.LngLatBounds();
      p.sites.forEach((s) => b.extend([s.lon, s.lat]));
      if (p.sites.length) m.fitBounds(b, { padding: { top: 110, bottom: 110, left: 110, right: 110 }, maxZoom: 12.5, duration: 1200 });
      else m.flyTo({ center: SEOUL, zoom: 10.6, duration: 1200 });
      return;
    }
    const s = p.sites.find((x) => x.site === p.site);
    if (s) m.flyTo({ center: [s.lon, s.lat], zoom: 16.6, pitch: 0, duration: 1600, essential: true });
  }, [p.site]);

  // fit the walk once points arrive
  useEffect(() => {
    const m = map.current;
    if (!m || !p.points || !p.points.length) return;
    const b = new maplibregl.LngLatBounds();
    p.points.forEach((pt) => b.extend([pt.lon, pt.lat]));
    m.fitBounds(b, { padding: { top: 90, bottom: 80, left: 60, right: 60 }, maxZoom: 17.2, duration: 1400 });
  }, [p.points]);

  // pan to a selected point if it is off screen
  useEffect(() => {
    const m = map.current;
    if (!m || !p.selectedPoint || !p.points) return;
    const pt = p.points.find((x) => x.id === p.selectedPoint);
    if (pt && !m.getBounds().contains([pt.lon, pt.lat])) m.easeTo({ center: [pt.lon, pt.lat], duration: 600 });
  }, [p.selectedPoint]);

  return <div ref={el} className="map" />;
}
