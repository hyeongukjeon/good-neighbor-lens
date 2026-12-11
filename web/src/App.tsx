import { useEffect, useMemo, useState } from "react";
import MapView, { BASEMAPS, Metric } from "./MapView";
import Overview from "./Overview";
import SitePanel, { Tab } from "./SitePanel";
import { useData } from "./data";
import type { Brief, Evidence, PointRow, SiteRow } from "./types";

const LEGENDS: Record<Metric, { title: string; ramp?: string; lo?: string; hi?: string; cats?: [string, string][] }> = {
  blank_wall_ratio: { title: "Blank wall share of facade", ramp: "linear-gradient(90deg,#2f8f6b,#d9a441,#e07b39,#b23a2a)", lo: "30%", hi: "100%" },
  greenery: { title: "Greenery in view", ramp: "linear-gradient(90deg,#e9e4d4,#b6d7a8,#5fae6e,#1f7a4d)", lo: "0%", hi: "45%" },
  people_count: { title: "People in frame", ramp: "linear-gradient(90deg,#dfe3e3,#9ad1d8,#2a9fb5,#0b5f7a)", lo: "0", hi: "10+" },
  zone: { title: "Walk zone", cats: [["#c8553d", "Data center frontage"], ["#3b7dd8", "Neighbour block"], ["#2f8f6b", "Opposite sidewalk"]] },
};

function readHash() {
  const h = new URLSearchParams(location.hash.slice(1));
  return { site: h.get("site"), tab: (h.get("tab") as Tab) || "overview", pt: h.get("pt") };
}

export default function App() {
  const sites = useData<SiteRow[]>("sites.json") ?? [];
  const init = readHash();
  const [site, setSite] = useState<string | null>(init.site);
  const [tab, setTab] = useState<Tab>(init.tab);
  const [pt, setPt] = useState<string | null>(init.pt);
  const [hover, setHover] = useState<string | null>(null);
  const [metric, setMetric] = useState<Metric>("blank_wall_ratio");
  const [basemap, setBasemap] = useState<string>(() => localStorage.getItem("gnl.basemap") || "positron");

  const points = useData<PointRow[]>(site ? `points/${site}.json` : null);
  const evidence = useData<Evidence[]>(site ? `evidence/${site}.json` : null);
  const context = useData<any>(site ? `context/${site}.geojson` : null);
  const evIds = useMemo(() => new Set((evidence ?? []).map((e) => e.id)), [evidence]);
  const brief = useData<Brief>(site ? `briefs/${site}.json` : null);
  const hlIds = useMemo(() => {
    if (tab !== "brief" || !brief) return new Set<string>();
    const ids = [...(brief.brief?.findings ?? []).flatMap((f) => f.evidence_ids), ...brief.interventions.flatMap((i) => i.evidence_ids)];
    return new Set(ids);
  }, [tab, brief]);

  useEffect(() => {
    const h = new URLSearchParams();
    if (site) h.set("site", site);
    if (site && tab !== "overview") h.set("tab", tab);
    if (site && pt) h.set("pt", pt);
    history.replaceState(null, "", h.toString() ? `#${h}` : location.pathname);
  }, [site, tab, pt]);

  useEffect(() => localStorage.setItem("gnl.basemap", basemap), [basemap]);

  const selectSite = (s: string | null) => {
    setSite(s);
    setPt(null);
    setTab("overview");
  };
  const selectPoint = (id: string) => {
    setPt(id);
    setTab("evidence");
  };

  const row = sites.find((s) => s.site === site) ?? null;
  const lg = LEGENDS[metric];

  return (
    <div className="app">
      <aside className="side">
        <div className="brand">
          <svg className="brand-mark" viewBox="0 0 64 64" aria-hidden>
            <rect width="64" height="64" rx="14" fill="#10302e" />
            <rect x="14" y="18" width="22" height="30" rx="2" fill="#8a9696" />
            <rect x="40" y="30" width="10" height="18" rx="5" fill="#3fb37f" />
            <circle cx="45" cy="26" r="7" fill="#3fb37f" />
            <circle cx="32" cy="32" r="22" fill="none" stroke="#f4c95d" strokeWidth="4" />
          </svg>
          <div>
            <h1>Good Neighbor Lens</h1>
            <p>How do data centers meet the street?</p>
          </div>
          <span className="pill-track">AI agent</span>
        </div>
        {row ? (
          <SitePanel site={row} points={points} evidence={evidence} selectedPoint={pt} onSelectPoint={setPt} onBack={() => selectSite(null)} tab={tab} setTab={setTab} />
        ) : (
          <div className="side-scroll">
            <Overview sites={sites} hover={hover} onHover={setHover} onSelect={selectSite} />
            <div className="foot">
              Street imagery: author's own photos and walking videos (faces blurred). Map data © OpenStreetMap contributors, ODbL.
              Segmentation: SAM 3. Agent: Claude. Benchmarks are international good practice, not Korean law. Site codes replace operator names.
            </div>
          </div>
        )}
      </aside>
      <main className="mapwrap">
        <MapView
          basemap={basemap}
          sites={sites}
          site={site}
          points={points}
          context={context}
          metric={metric}
          selectedPoint={pt}
          hoverSite={hover}
          evidenceIds={evIds}
          highlightIds={hlIds}
          onSelectSite={selectSite}
          onSelectPoint={selectPoint}
          onHoverSite={setHover}
        />
        <div className="map-ui">
          {site && (
            <div className="panel-float" style={{ padding: 4 }}>
              <span className="seg" style={{ background: "transparent" }}>
                {(["blank_wall_ratio", "greenery", "people_count", "zone"] as Metric[]).map((m) => (
                  <button key={m} className={metric === m ? "on" : ""} onClick={() => setMetric(m)}>
                    {m === "blank_wall_ratio" ? "Blank wall" : m === "greenery" ? "Greenery" : m === "people_count" ? "People" : "Zones"}
                  </button>
                ))}
              </span>
            </div>
          )}
          <select className="basemap-select panel-float" value={basemap} onChange={(e) => setBasemap(e.target.value)} title="Basemap">
            {Object.entries(BASEMAPS).map(([k, v]) => <option key={k} value={k}>{v.name}</option>)}
          </select>
        </div>
        {site && (
          <div className="map-legend panel-float">
            <h5>{lg.title}</h5>
            {lg.ramp && (
              <>
                <div className="ramp" style={{ background: lg.ramp }} />
                <div className="ramp-l"><span>{lg.lo}</span><span>{lg.hi}</span></div>
              </>
            )}
            {lg.cats?.map(([c, n]) => <div className="lg-row" key={n}><i style={{ background: c }} />{n}</div>)}
            <div style={{ borderTop: "1px solid var(--line-2)", margin: "8px 0 2px" }} />
            <div className="lg-row"><i className="dash" />Data center site (approx.)</div>
            <div className="lg-row"><i className="sq" style={{ background: "#f2c48d" }} />Residential buildings</div>
            <div className="lg-row"><i style={{ background: "#8e6bbf" }} />School · <i style={{ background: "#1f5fbf" }} />Subway</div>
            <div className="lg-row" style={{ color: "var(--ink-3)" }}>Larger dots = photos · ringed = image available</div>
          </div>
        )}
      </main>
    </div>
  );
}
