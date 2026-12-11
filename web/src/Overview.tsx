import { fmtNum, fmtPct, scoreColor, useData } from "./data";
import type { SiteRow } from "./types";

interface Props {
  sites: SiteRow[];
  hover: string | null;
  onHover: (s: string | null) => void;
  onSelect: (s: string) => void;
}

export default function Overview({ sites, hover, onHover, onSelect }: Props) {
  const audit = useData<any>("briefs/_audit.json");
  const meta = useData<any>("meta.json");
  const maxPed = Math.max(10, ...sites.map((s) => s.ped_per_100m ?? 0));
  return (
    <>
      <div className="section">
        <p className="lede">
          AI is filling cities with data centers. <strong>Good Neighbor Lens</strong> reads street photos, walking videos and open map
          data to audit how each one meets the street, then drafts a design brief that a planner approves or edits.
        </p>
        {meta && (
          <div className="stats">
            <div className="stat"><b>{meta.sites}</b><small>data centers in Seoul</small></div>
            <div className="stat"><b>{(meta.photos + meta.frames).toLocaleString()}</b><small>street images segmented</small></div>
            <div className="stat"><b>{(meta.walk_m / 1000).toFixed(1)} km</b><small>of sidewalk walked</small></div>
            <div className="stat"><b>{meta.pedestrians.toLocaleString()}</b><small>pedestrians counted</small></div>
          </div>
        )}
      </div>
      {audit?.brief && (
        <div className="section">
          <div className="headline-card">
            <div className="eyebrow">Seoul Data Center Street Audit · agent summary</div>
            <p>{audit.brief.headline}</p>
            <div className="by">Written by Claude from tool results · {sites.length} sites · review before use</div>
          </div>
        </div>
      )}
      <div className="section">
        <div className="eyebrow">
          Ranking <span className="spacer" /> <span style={{ textTransform: "none", letterSpacing: 0 }}>Good Neighbor Score</span>
        </div>
        <div className="rank-head">
          <span>#</span>
          <span>Site</span>
          <span>Blank wall</span>
          <span>Ped / 100 m</span>
          <span style={{ textAlign: "right" }}>Score</span>
        </div>
        {sites.length === 0 && [0, 1, 2, 3].map((i) => <div key={i} className="skeleton" style={{ height: 50, margin: "6px 0" }} />)}
        {sites.map((s) => (
          <button
            key={s.site}
            className={`rank-row ${hover === s.site ? "is-hover" : ""}`}
            onMouseEnter={() => onHover(s.site)}
            onMouseLeave={() => onHover(null)}
            onClick={() => onSelect(s.site)}
          >
            <span className="rank-n">{s.rank}</span>
            <span className="rank-name">
              <b>{s.area}</b>
              <span className="mono">{s.site} · {s.area_ko}</span>
            </span>
            <span className="mini">
              {fmtPct(s.blank_wall_ratio)}
              <span className="bar"><i style={{ width: `${(s.blank_wall_ratio ?? 0) * 100}%`, background: "#8a9293" }} /></span>
            </span>
            <span className="mini">
              {fmtNum(s.ped_per_100m)}
              <span className="bar"><i style={{ width: `${((s.ped_per_100m ?? 0) / maxPed) * 100}%`, background: "#2a9fb5" }} /></span>
            </span>
            <span className="score-pill" style={{ background: scoreColor(s.score) }}>{s.score ?? "–"}</span>
          </button>
        ))}
      </div>
      <div className="section">
        <div className="eyebrow">How it works</div>
        <div className="chips" style={{ gap: 6 }}>
          <span className="chip"><span className="dot" style={{ background: "#8a9293" }} />SAM 3 frontage segmentation</span>
          <span className="chip"><span className="dot" style={{ background: "#2a9fb5" }} />Pedestrians from walking video</span>
          <span className="chip"><span className="dot" style={{ background: "#f2c48d" }} />OpenStreetMap context</span>
          <span className="chip"><span className="dot" style={{ background: "#10302e" }} />Claude agent + checklist</span>
          <span className="chip"><span className="dot" style={{ background: "#2f8f6b" }} />Human approval</span>
        </div>
      </div>
    </>
  );
}
