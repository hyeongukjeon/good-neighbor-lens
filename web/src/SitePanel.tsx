import { useEffect, useMemo, useState } from "react";
import EvidenceViewer from "./EvidenceViewer";
import BriefView from "./BriefView";
import { fmtM, fmtNum, fmtPct, imgUrl, scoreColor, useData, ZONE_LABEL } from "./data";
import type { Brief, CheckItem, Evidence, PointRow, SiteRow, Summary } from "./types";

export type Tab = "overview" | "evidence" | "checklist" | "brief";

interface Props {
  site: SiteRow;
  points: PointRow[] | null;
  evidence: Evidence[] | null;
  selectedPoint: string | null;
  onSelectPoint: (id: string) => void;
  onBack: () => void;
  tab: Tab;
  setTab: (t: Tab) => void;
}

const PART_LABEL: Record<string, string> = {
  active_facade: "Active facade (not blank wall)",
  greenery: "Greenery and screening",
  no_exposed_equipment: "No exposed equipment",
  open_edge: "Open edge (no fences)",
  street_life: "Street life",
};

function Ring({ score }: { score: number | null }) {
  const r = 31, c = 2 * Math.PI * r;
  const v = Math.max(0, Math.min(100, score ?? 0));
  return (
    <div className="ring">
      <svg width="74" height="74">
        <circle cx="37" cy="37" r={r} fill="none" stroke="#eef0ec" strokeWidth="7" />
        <circle cx="37" cy="37" r={r} fill="none" stroke={scoreColor(score)} strokeWidth="7" strokeLinecap="round"
          strokeDasharray={`${(v / 100) * c} ${c}`} />
      </svg>
      <div className="v"><div><b>{score ?? "–"}</b><small>of 100</small></div></div>
    </div>
  );
}

export default function SitePanel(p: Props) {
  const { site } = p;
  const summary = useData<Summary>(`summary/${site.site}.json`);
  const brief = useData<Brief>(`briefs/${site.site}.json`);
  const evIds = useMemo(() => new Set((p.evidence ?? []).map((e) => e.id)), [p.evidence]);
  const pointById = useMemo(() => new Map((p.points ?? []).map((x) => [x.id, x])), [p.points]);
  const [zoneFilter, setZoneFilter] = useState<string>("all");

  // default selection when opening the evidence tab
  useEffect(() => {
    if (p.tab === "evidence" && !p.selectedPoint && p.evidence?.length) {
      const worst = [...p.evidence].filter((e) => e.zone === "dc_frontage").sort((a, b) => (b.blank_wall_ratio ?? 0) - (a.blank_wall_ratio ?? 0))[0];
      p.onSelectPoint((worst ?? p.evidence[0]).id);
    }
  }, [p.tab, p.evidence]);

  const goEvidence = (id: string) => {
    if (!/^IMG_\d+/.test(id)) {
      p.setTab("checklist");
      return;
    }
    // a whole video id (IMG_0328) opens the first published frame of that walk
    let target = id;
    if (!pointById.has(id)) {
      const ev = (p.evidence ?? []).find((e) => e.video === id) ?? (p.points ?? []).find((x) => x.video === id);
      if (ev) target = ev.id;
    }
    p.onSelectPoint(target);
    p.setTab("evidence");
  };

  const verdict = brief?.brief?.verdict;
  const nIv = brief?.interventions?.length ?? 0;
  return (
    <>
      <div className="site-head">
        <button className="back" onClick={p.onBack}>← All sites</button>
        <div className="site-title">
          <div>
            <div className="code">{site.site} · rank {site.rank} of 10</div>
            <h2>{site.area} <span style={{ color: "var(--ink-3)", fontWeight: 500, fontSize: 18 }}>{site.area_ko}</span></h2>
            <div className="meta">Data center in Seoul · operator not named</div>
            {verdict && (
              <span className={`verdict ${verdict}`}>
                {verdict === "poor_neighbor" ? "Poor neighbor" : verdict === "mixed" ? "Mixed" : "Good neighbor"} · agent verdict
              </span>
            )}
          </div>
          <Ring score={site.score} />
        </div>
      </div>
      <div className="side-scroll">
        <div className="tabs">
          {(["overview", "evidence", "checklist", "brief"] as Tab[]).map((t) => (
            <button key={t} className={`tab ${p.tab === t ? "on" : ""}`} onClick={() => p.setTab(t)}>
              {t === "overview" ? "Overview" : t === "evidence" ? "Evidence" : t === "checklist" ? "Checklist" : "Brief"}
              {t === "brief" && nIv > 0 && <span className="count">{nIv}</span>}
            </button>
          ))}
        </div>

        {p.tab === "overview" && <OverviewTab summary={summary} site={site} />}

        {p.tab === "evidence" && (
          <div className="section">
            <EvidenceViewer site={site.site} point={p.selectedPoint ? pointById.get(p.selectedPoint) ?? null : null} hasImage={!!p.selectedPoint && evIds.has(p.selectedPoint)} />
            <div className="eyebrow" style={{ marginTop: 18 }}>
              Published sample <span className="spacer" />
              <span className="seg">
                {["all", "dc_frontage", "neighbour", "opposite"].filter((z) => z === "all" || (p.evidence ?? []).some((e) => e.zone === z)).map((z) => (
                  <button key={z} className={zoneFilter === z ? "on" : ""} onClick={() => setZoneFilter(z)}>
                    {z === "all" ? "All" : z === "dc_frontage" ? "Frontage" : z === "neighbour" ? "Neighbour" : "Opposite"}
                  </button>
                ))}
              </span>
            </div>
            <div className="thumbs">
              {(p.evidence ?? []).filter((e) => zoneFilter === "all" || e.zone === zoneFilter).map((e) => (
                <button key={e.id} className={`thumb ${p.selectedPoint === e.id ? "on" : ""}`} onClick={() => p.onSelectPoint(e.id)} title={e.id}>
                  <img src={imgUrl(site.site, e.id)} loading="lazy" alt={e.id} />
                  <span className="z" style={{ background: e.zone === "dc_frontage" ? "#c8553d" : e.zone === "opposite" ? "#2f8f6b" : "#3b7dd8" }} />
                </button>
              ))}
            </div>
            <p className="note" style={{ marginTop: 14 }}>
              Faces are blurred before any image leaves the analysis machine; raw video is never published. Every map point carries
              metrics; only a sample of points has a public image.
            </p>
          </div>
        )}

        {p.tab === "checklist" && <ChecklistTab items={brief?.checklist ?? null} />}

        {p.tab === "brief" && <BriefView site={site.site} brief={brief} onEvidence={goEvidence} />}
      </div>
    </>
  );
}

function OverviewTab({ summary, site }: { summary: Summary | null; site: SiteRow }) {
  if (!summary) return <div className="section"><div className="skeleton" style={{ height: 240 }} /></div>;
  const f = summary.frontage;
  const ctrlKey = f.opposite ? "opposite" : f.neighbour ? "neighbour" : null;
  const dc = f.dc_frontage;
  const ctrl = ctrlKey ? f[ctrlKey] : null;
  const pz = summary.public_life.by_zone;
  const pdc = pz.dc_frontage?.per_100m ?? null;
  const pct = ctrlKey ? pz[ctrlKey]?.per_100m ?? null : null;
  const ctx = summary.context;

  const rows: { k: string; label: string; sub: string; a: number | null | undefined; b: number | null | undefined; fmt: (v: any) => string; worseIfHigher: boolean; max: number }[] = [
    { k: "bw", label: "Blank wall", sub: "share of visible facade", a: dc?.blank_wall_ratio, b: ctrl?.blank_wall_ratio, fmt: fmtPct, worseIfHigher: true, max: 1 },
    { k: "win", label: "Windows / glass", sub: "share of visible facade", a: dc?.window_ratio, b: ctrl?.window_ratio, fmt: fmtPct, worseIfHigher: false, max: 1 },
    { k: "fence", label: "Fence / gate", sub: "share of street edge", a: dc?.fence_share, b: ctrl?.fence_share, fmt: fmtPct, worseIfHigher: true, max: 0.6 },
    { k: "green", label: "Greenery", sub: "trees + shrubs in view", a: dc?.greenery, b: ctrl?.greenery, fmt: fmtPct, worseIfHigher: false, max: 0.5 },
    { k: "eq", label: "Exposed equipment", sub: "images showing units", a: dc?.equipment_share, b: ctrl?.equipment_share, fmt: fmtPct, worseIfHigher: true, max: 0.5 },
    { k: "ped", label: "Pedestrians", sub: "met per 100 m walked", a: pdc, b: pct, fmt: (v) => fmtNum(v), worseIfHigher: false, max: Math.max(10, pdc ?? 0, pct ?? 0) },
  ];
  const cls = (a: any, b: any, worseIfHigher: boolean) => {
    if (a == null || b == null) return "";
    const d = a - b;
    if (Math.abs(d) < 0.03 * (Math.abs(b) || 1)) return "";
    return (d > 0) === worseIfHigher ? "worse" : "better";
  };
  return (
    <>
      {pdc != null && pct != null && pct > 0 && (
        <div className="section">
          <div className="callout">
            <span className="big" style={{ color: pdc < pct * 0.6 ? "var(--bad)" : "var(--ink)" }}>{fmtNum(pdc)}</span>
            <p>pedestrians per 100 m along the data center, versus <b>{fmtNum(pct)}</b> on the {ctrlKey === "opposite" ? "opposite sidewalk" : "neighbouring blocks"} of the same walk.</p>
          </div>
        </div>
      )}
      <div className="section">
        <div className="eyebrow">Frontage vs control</div>
        <table className="cmp">
          <thead><tr><th></th><th>Data center</th><th>{ctrlKey ? ZONE_LABEL[ctrlKey].replace(" block", "").replace(" sidewalk", "") : "Control"}</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.k}>
                <td className="lbl">{r.label}<small>{r.sub}</small></td>
                <td className={`v ${cls(r.a, r.b, r.worseIfHigher)}`}>
                  {r.fmt(r.a)}
                  <div className="b"><i style={{ width: `${Math.min(1, (r.a ?? 0) / r.max) * 100}%`, background: "#c8553d" }} /></div>
                </td>
                <td className="v">
                  {r.fmt(r.b)}
                  <div className="b"><i style={{ width: `${Math.min(1, (r.b ?? 0) / r.max) * 100}%`, background: "#3b7dd8" }} /></div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="note" style={{ marginTop: 12 }}>
          From {dc?.n_images ?? 0} frontage and {ctrl?.n_images ?? 0} control images (photos + video frames every 5 m), segmented with SAM 3
          text prompts. One walk on one day: read as indicative, not as a measurement standard.
        </p>
      </div>
      <div className="section">
        <div className="eyebrow">Score breakdown</div>
        <div className="parts">
          {Object.entries(summary.score_parts).map(([k, v]) => (
            <div className="part" key={k}>
              <span>{PART_LABEL[k] ?? k}</span>
              <span className="track"><i style={{ width: `${v * 100}%`, background: scoreColor(v * 100) }} /></span>
              <span className="pv">{Math.round(v * 100)}</span>
            </div>
          ))}
        </div>
      </div>
      <div className="section">
        <div className="eyebrow">Neighbourhood (OpenStreetMap)</div>
        <div className="chips">
          <span className="chip"><span className="dot" style={{ background: "#f2c48d" }} />Homes <b>{fmtM(ctx.dist_residential_m)}</b></span>
          <span className="chip"><span className="dot" style={{ background: "#8e6bbf" }} />School <b>{fmtM(ctx.dist_school_m)}</b></span>
          <span className="chip"><span className="dot" style={{ background: "#1f5fbf" }} />Subway <b>{fmtM(ctx.dist_subway_m)}</b></span>
          <span className="chip"><span className="dot" style={{ background: "#7fbf7f" }} />Park <b>{fmtM(ctx.dist_park_m)}</b></span>
          <span className="chip">Homes within 152 m <b>{ctx.residential_buildings_within_152m}</b></span>
        </div>
      </div>
    </>
  );
}

function ChecklistTab({ items }: { items: CheckItem[] | null }) {
  if (!items) return <div className="section"><div className="skeleton" style={{ height: 300 }} /></div>;
  const icon = (s: string) => (s === "pass" ? "✓" : s === "fail" ? "!" : s === "watch" ? "~" : "i");
  return (
    <div className="section">
      <div className="status-key" style={{ marginBottom: 6 }}>
        <span><i style={{ background: "var(--good)" }} />meets benchmark</span>
        <span><i style={{ background: "var(--warn)" }} />watch</span>
        <span><i style={{ background: "var(--bad)" }} />falls short</span>
      </div>
      {items.map((c) => (
        <div className="check" key={c.id}>
          <span className={`status ${c.status}`}>{icon(c.status)}</span>
          <div>
            <h4>{c.title}</h4>
            <p>{c.detail}</p>
            <div className="src">{c.source}</div>
          </div>
        </div>
      ))}
      <p className="note" style={{ marginTop: 10 }}>
        International good-practice benchmarks (Fairfax County VA, Loudoun County VA, ULI, Gehl Institute). They are not Korean law; the
        agent uses them as a yardstick for the conversation between planners, operators and neighbours.
      </p>
    </div>
  );
}
