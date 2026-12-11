// Side-by-side basemap + typeface comparison, to pick the look of the demo.
import { useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import maplibregl from "./maplibre";
import "maplibre-gl/dist/maplibre-gl.css";
import "./styles.css";
import { BASEMAPS } from "./MapView";
import { load } from "./data";

const SITE = new URLSearchParams(location.search).get("site") || "L19";

function Mini({ k }: { k: string }) {
  const el = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const m = new maplibregl.Map({ container: el.current!, style: BASEMAPS[k].url, center: [126.8718, 37.5287], zoom: 16, attributionControl: false, interactive: true });
    m.on("load", async () => {
      try {
        const [ctx, pts, sites] = await Promise.all([load<any>(`context/${SITE}.geojson`), load<any[]>(`points/${SITE}.json`), load<any[]>("sites.json")]);
        const s = sites.find((x) => x.site === SITE);
        if (s) m.jumpTo({ center: [s.lon, s.lat] });
        m.addSource("c", { type: "geojson", data: ctx });
        m.addLayer({ id: "r", type: "fill", source: "c", filter: ["==", ["get", "layer"], "residential"], paint: { "fill-color": "#f2c48d", "fill-opacity": 0.35 } });
        m.addLayer({ id: "d", type: "fill", source: "c", filter: ["==", ["get", "layer"], "dc"], paint: { "fill-color": "#c8553d", "fill-opacity": 0.1 } });
        m.addLayer({ id: "dl", type: "line", source: "c", filter: ["==", ["get", "layer"], "dc"], paint: { "line-color": "#c8553d", "line-width": 2, "line-dasharray": [2, 1.5] } });
        m.addSource("p", { type: "geojson", data: { type: "FeatureCollection", features: pts.map((p) => ({ type: "Feature", geometry: { type: "Point", coordinates: [p.lon, p.lat] }, properties: p })) } as any });
        m.addLayer({ id: "p", type: "circle", source: "p", paint: {
          "circle-radius": 4, "circle-stroke-width": 0.6, "circle-stroke-color": "#fff",
          "circle-color": ["case", ["==", ["get", "blank_wall_ratio"], null], "#b8bfbf", ["interpolate", ["linear"], ["get", "blank_wall_ratio"], 0.3, "#2f8f6b", 0.6, "#d9a441", 0.85, "#e07b39", 1, "#b23a2a"]],
        } });
      } catch {
        /* data not built yet: basemap only */
      }
    });
    return () => m.remove();
  }, [k]);
  return (
    <figure style={{ margin: 0, background: "#fff", borderRadius: 12, overflow: "hidden", boxShadow: "var(--shadow)" }}>
      <div ref={el} style={{ height: 300 }} />
      <figcaption style={{ padding: "10px 14px", fontSize: 13, display: "flex", justifyContent: "space-between" }}>
        <b>{BASEMAPS[k].name}</b>
        <a href={`/?#site=${SITE}`} onClick={() => localStorage.setItem("gnl.basemap", k)} style={{ color: "var(--accent)" }}>Use this →</a>
      </figcaption>
    </figure>
  );
}

const FONTS: [string, string, string][] = [
  ["Inter (current)", "'Inter Variable', sans-serif", "Clean, neutral, excellent figures; the safe choice for data UI."],
  ["System UI", "system-ui, -apple-system, 'Segoe UI', sans-serif", "Native look, zero download, varies by OS."],
  ["Georgia headline + Inter", "Georgia, 'Times New Roman', serif", "Editorial feel (think newspaper data desk) for headlines only."],
  ["JetBrains Mono (codes)", "'JetBrains Mono Variable', monospace", "Used for site codes and evidence ids."],
];

function Compare() {
  return (
    <div style={{ height: "100%", overflow: "auto", padding: "28px 32px", background: "var(--canvas)" }}>
      <h1 className="h2">Basemap comparison</h1>
      <p className="lede" style={{ margin: "6px 0 20px" }}>Same data ({SITE}: site outline, residential buildings, walk points coloured by blank-wall share) on six free basemaps. "Use this" saves the choice and opens the app.</p>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(380px, 1fr))", gap: 18 }}>
        {Object.keys(BASEMAPS).map((k) => <Mini key={k} k={k} />)}
      </div>
      <h1 className="h2" style={{ marginTop: 36 }}>Typeface comparison</h1>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(380px, 1fr))", gap: 18, marginTop: 16 }}>
        {FONTS.map(([n, f, d]) => (
          <div key={n} style={{ background: "#fff", borderRadius: 12, padding: 20, boxShadow: "var(--shadow)" }}>
            <div className="eyebrow">{n}</div>
            <div style={{ fontFamily: f, fontSize: 26, fontWeight: 700, letterSpacing: "-0.02em" }}>Is this data center a good neighbor?</div>
            <div style={{ fontFamily: f, fontSize: 14, color: "var(--ink-2)", marginTop: 8, lineHeight: 1.5, fontVariantNumeric: "tabular-nums" }}>
              Blank wall 92% · 2.1 pedestrians / 100 m vs 18.8 opposite · L19 Mokdong
            </div>
            <p className="note" style={{ marginTop: 12 }}>{d}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<Compare />);
