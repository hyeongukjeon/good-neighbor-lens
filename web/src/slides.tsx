// Pitch deck (1920x1080 per slide). Numbers come from the published data. Print to PDF with headless Chrome.
import { useEffect, useState, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter";
import "@fontsource-variable/jetbrains-mono";
import { load, scoreColor } from "./data";
import type { Brief, SiteRow } from "./types";

const INK = "#142321", MUTED = "#5d6c6a", BRAND = "#10302e", PAPER = "#f5f4ef";

function Slide({ n, children, dark = false }: { n: number; children: ReactNode; dark?: boolean }) {
  return (
    <section style={{
      width: 1920, height: 1080, position: "relative", overflow: "hidden", boxSizing: "border-box", padding: "96px 120px",
      background: dark ? BRAND : PAPER, color: dark ? "#eef6f3" : INK, fontFamily: "'Inter Variable', sans-serif",
      pageBreakAfter: "always", breakAfter: "page", margin: "0 auto 24px",
    }}>
      {children}
      <div style={{ position: "absolute", left: 120, right: 120, bottom: 48, display: "flex", justifyContent: "space-between", fontSize: 18, color: dark ? "#7fa9a0" : "#97a3a1" }}>
        <span>Good Neighbor Lens · Agent Stack 48</span><span style={{ fontVariantNumeric: "tabular-nums" }}>{n}</span>
      </div>
    </section>
  );
}

const Kicker = ({ children, dark }: { children: ReactNode; dark?: boolean }) => (
  <div style={{ fontSize: 22, letterSpacing: "0.14em", textTransform: "uppercase", fontWeight: 650, color: dark ? "#9fc9bd" : "#0e7c66", marginBottom: 22 }}>{children}</div>
);
const H = ({ children, size = 76 }: { children: ReactNode; size?: number }) => (
  <h2 style={{ fontSize: size, lineHeight: 1.04, letterSpacing: "-0.04em", margin: 0, fontWeight: 760, maxWidth: 1500 }}>{children}</h2>
);
const P = ({ children, w = 1300 }: { children: ReactNode; w?: number }) => (
  <p style={{ fontSize: 32, lineHeight: 1.45, color: MUTED, margin: "28px 0 0", maxWidth: w }}>{children}</p>
);
const Card = ({ title, children, accent = "#0e7c66" }: { title: string; children: ReactNode; accent?: string }) => (
  <div style={{ background: "#fff", borderRadius: 22, padding: "34px 36px", boxShadow: "0 2px 4px rgba(16,48,46,.05), 0 18px 40px rgba(16,48,46,.07)", borderTop: `6px solid ${accent}` }}>
    <div style={{ fontSize: 30, fontWeight: 720, letterSpacing: "-0.02em", marginBottom: 14 }}>{title}</div>
    <div style={{ fontSize: 24, lineHeight: 1.5, color: MUTED }}>{children}</div>
  </div>
);

function Deck() {
  const [sites, setSites] = useState<SiteRow[]>([]);
  const [meta, setMeta] = useState<any>(null);
  const [briefs, setBriefs] = useState<Record<string, Brief>>({});
  const [audit, setAudit] = useState<any>(null);
  useEffect(() => {
    load<SiteRow[]>("sites.json").then(async (s) => {
      setSites(s);
      const out: Record<string, Brief> = {};
      await Promise.all(s.map((x) => load<Brief>(`briefs/${x.site}.json`).then((b) => (out[x.site] = b)).catch(() => {})));
      setBriefs(out);
    });
    load<any>("meta.json").then(setMeta).catch(() => {});
    load<any>("briefs/_audit.json").then(setAudit).catch(() => {});
  }, []);
  const best = sites[0], worst = sites[sites.length - 1];
  const l19 = sites.find((s) => s.site === "L19");
  const showcase = best ? briefs[best.site] : undefined;
  const iv = showcase?.interventions?.[0];
  const poor = worst ? briefs[worst.site] : undefined;

  return (
    <div>
      {/* 1 cover */}
      <Slide n={1} dark>
        <img src="/cover.png" style={{ position: "absolute", inset: 0, width: 1920, height: 1080, objectFit: "cover" }} onError={(e) => ((e.target as HTMLImageElement).style.display = "none")} />
      </Slide>

      {/* 2 problem */}
      <Slide n={2}>
        <Kicker>The problem</Kicker>
        <H>AI is moving data centers into our cities. Neighbours get a blank wall.</H>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 32, marginTop: 70 }}>
          <Card title="Closed frontage" accent="#8a9293">Long windowless walls and security fences along the sidewalk, often for a whole block.</Card>
          <Card title="Exposed equipment" accent="#c8553d">Condensers, cooling towers and generators visible and audible from homes and the street.</Card>
          <Card title="Rules, but no street check" accent="#d9a441">Fairfax, Loudoun and Frankfurt now write design rules. Checking them on the street, and seeing whether people still walk there, is done by hand.</Card>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 32, marginTop: 32 }}>
          {["L19/IMG_0334", "L19/IMG_0317_f0010", "L06/IMG_2090"].map((p) => (
            <img key={p} src={`/data/img/${p}.jpg`} style={{ width: "100%", height: 330, objectFit: "cover", borderRadius: 18 }} />
          ))}
        </div>
      </Slide>

      {/* 3 who */}
      <Slide n={3}>
        <Kicker>Who needs this</Kicker>
        <H>Evidence instead of anecdotes, for everyone at the table.</H>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 32, marginTop: 70 }}>
          <Card title="City planners">Permit review and post-construction checks against design guidelines, site by site and across the city.</Card>
          <Card title="Developers and operators">Community acceptance and faster approvals with a concrete, evidence-linked list of what to fix first.</Card>
          <Card title="Neighbours and journalists">A shared, transparent picture of what a data center does to the street they live on.</Card>
        </div>
        <img src="/shots/overview.png" style={{ width: "100%", height: 340, objectFit: "cover", objectPosition: "top", borderRadius: 18, marginTop: 30, boxShadow: "0 18px 40px rgba(16,48,46,.12)" }} onError={(e) => ((e.target as HTMLImageElement).style.display = "none")} />
      </Slide>

      {/* 4 solution */}
      <Slide n={4} dark>
        <Kicker dark>The solution</Kicker>
        <H>Good Neighbor Lens: photos, a short walk on video and open map data in. A design brief out.</H>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 26, marginTop: 70, color: INK }}>
          <Card title="1 · Frontage" accent="#8a9293">SAM 3 text prompts segment blank wall, windows, fences, trees and equipment in every photo and in a frame every 5 m.</Card>
          <Card title="2 · Public life" accent="#2a9fb5">Pedestrians met per 100 m walked, sitting vs upright, frontage vs the opposite sidewalk.</Card>
          <Card title="3 · Context" accent="#f2c48d">OpenStreetMap: homes, schools, transit, setback rings of 61 m and 152 m.</Card>
          <Card title="4 · Agent + human" accent="#3fb37f">Claude checks international benchmarks and drafts ranked interventions. A planner approves, edits or rejects each one.</Card>
        </div>
      </Slide>

      {/* 5 how */}
      <Slide n={5}>
        <Kicker>How it works</Kicker>
        <H size={60}>Perception runs locally and privately. The agent only sees compact evidence.</H>
        <img src="/architecture.svg" style={{ width: 1680, marginTop: 40, borderRadius: 18 }} />
      </Slide>

      {/* 6 results */}
      <Slide n={6}>
        <Kicker>Seoul Data Center Street Audit · {meta?.sites ?? 10} sites</Kicker>
        <H size={60}>{audit?.brief?.headline ?? "Ten data centers, one consistent yardstick."}</H>
        <div style={{ display: "grid", gridTemplateColumns: "1.25fr 1fr", gap: 60, marginTop: 50 }}>
          <div>
            {sites.map((s) => (
              <div key={s.site} style={{ display: "grid", gridTemplateColumns: "60px 230px 1fr 70px", alignItems: "center", gap: 16, margin: "0 0 12px" }}>
                <span style={{ fontSize: 22, color: MUTED, fontVariantNumeric: "tabular-nums" }}>{s.rank}</span>
                <span style={{ fontSize: 24, fontWeight: 650 }}>{s.area} <span style={{ color: MUTED, fontWeight: 400, fontFamily: "'JetBrains Mono Variable'", fontSize: 19 }}>{s.site}</span></span>
                <span style={{ height: 22, background: "#e7eae6", borderRadius: 11, overflow: "hidden" }}><i style={{ display: "block", height: "100%", width: `${s.score ?? 0}%`, background: scoreColor(s.score), borderRadius: 11 }} /></span>
                <b style={{ fontSize: 26, textAlign: "right", fontVariantNumeric: "tabular-nums" }}>{s.score}</b>
              </div>
            ))}
          </div>
          <div style={{ display: "grid", gap: 26, alignContent: "start" }}>
            {l19 && (
              <div style={{ background: "#fff", borderRadius: 22, padding: 34 }}>
                <div style={{ fontSize: 72, fontWeight: 780, letterSpacing: "-0.04em", fontVariantNumeric: "tabular-nums" }}>{l19.ped_per_100m} <span style={{ fontSize: 36, color: MUTED }}>vs</span> {l19.ped_per_100m_neighbour}</div>
                <div style={{ fontSize: 24, color: MUTED, marginTop: 6 }}>pedestrians per 100 m at L19 Mokdong: along the data center vs the opposite sidewalk of the same street</div>
              </div>
            )}
            {meta && (
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 20 }}>
                {[[`${(meta.photos + meta.frames).toLocaleString()}`, "street images segmented"], [`${(meta.walk_m / 1000).toFixed(1)} km`, "of sidewalk walked"], [`${meta.pedestrians}`, "pedestrians counted"], ["4", "images max the agent looks at per site"]].map(([a, b]) => (
                  <div key={b} style={{ background: "#fff", borderRadius: 18, padding: "22px 24px" }}>
                    <div style={{ fontSize: 40, fontWeight: 760, letterSpacing: "-0.03em" }}>{a}</div>
                    <div style={{ fontSize: 20, color: MUTED }}>{b}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </Slide>

      {/* 7 the brief */}
      <Slide n={7}>
        <Kicker>The brief · agent proposes, planner decides</Kicker>
        <H size={56}>{showcase?.brief?.headline ?? ""}</H>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 36, marginTop: 50 }}>
          {iv && (
            <div style={{ background: "#fff", borderRadius: 22, padding: 36, border: "2px solid #9fd3bd" }}>
              <div style={{ fontSize: 20, color: "#1d6a4d", fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase" }}>Recommendation · {iv.impact} impact · {iv.effort} effort</div>
              <div style={{ fontSize: 34, fontWeight: 720, margin: "14px 0", letterSpacing: "-0.02em", lineHeight: 1.2 }}>{iv.title}</div>
              <div style={{ fontSize: 23, color: MUTED, lineHeight: 1.5 }}><b style={{ color: INK }}>Problem.</b> {iv.problem}</div>
              <div style={{ fontSize: 23, color: MUTED, lineHeight: 1.5, marginTop: 10 }}><b style={{ color: INK }}>Action.</b> {iv.action}</div>
              <div style={{ display: "flex", gap: 12, marginTop: 22 }}>
                {["Approve", "Edit", "Reject"].map((b, i) => <span key={b} style={{ fontSize: 22, fontWeight: 700, padding: "10px 22px", borderRadius: 12, background: i === 0 ? BRAND : "#fff", color: i === 0 ? "#fff" : INK, border: "1.5px solid #d9dedb" }}>{b}</span>)}
              </div>
            </div>
          )}
          <div style={{ display: "grid", gap: 24, alignContent: "start" }}>
            <Card title="Every claim has evidence">Findings and recommendations link to photo masks, video frames and checklist items; the planner can open each one.</Card>
            {poor?.brief && <Card title={`Lowest score: ${worst?.area} (${worst?.site})`} accent="#c8553d">{poor.brief.headline}</Card>}
          </div>
        </div>
      </Slide>

      {/* 8 benchmarks */}
      <Slide n={8}>
        <Kicker>Guideline benchmark</Kicker>
        <H size={60}>International good practice as a yardstick (not Korean law).</H>
        <table style={{ width: "100%", marginTop: 46, borderCollapse: "collapse", fontSize: 25 }}>
          <thead><tr style={{ color: MUTED, textAlign: "left", fontSize: 20, textTransform: "uppercase", letterSpacing: ".06em" }}><th style={{ padding: "0 0 14px" }}>Benchmark</th><th>Source</th><th>Our evidence</th></tr></thead>
          <tbody>
            {[
              ["Cooling and power equipment screened", "Fairfax ZOA 2024 · ULI 2024", "SAM 3: AC units, cooling towers, generators in view"],
              ["Setback from homes 61 m / 152 m", "Fairfax · Loudoun best practice", "OSM distance + homes inside each ring"],
              ["Windows on principal facades", "Loudoun · ULI", "Blank-wall vs window share of facade"],
              ["Natural screening", "Loudoun · Fairfax", "Trees and shrubs share"],
              ["No long fenced edges", "ULI 2024", "Fence and gate share of street edge"],
              ["People still walk and linger", "Gehl Public Life Data Protocol", "Pedestrians / 100 m, sitting, vs control"],
            ].map((r) => (
              <tr key={r[0]} style={{ borderTop: "1.5px solid #e1e5e1" }}>
                <td style={{ padding: "18px 0", fontWeight: 650 }}>{r[0]}</td><td style={{ color: MUTED }}>{r[1]}</td><td style={{ color: MUTED }}>{r[2]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Slide>

      {/* 9 privacy */}
      <Slide n={9} dark>
        <Kicker dark>Privacy and human oversight</Kicker>
        <H>Built to be shown in public.</H>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 30, marginTop: 70, color: INK }}>
          <Card title="Blur before release">Faces (pose model + person masks), licence plates, logos, signs and screens are blurred on the analysis machine. Raw video never leaves it.</Card>
          <Card title="Aggregates, not people">The app publishes counts per 100 m and a small blurred image sample. Operators are not named: sites have codes.</Card>
          <Card title="A person decides">The agent proposes; each recommendation is approved, edited or rejected, and the decision is saved and exportable.</Card>
        </div>
      </Slide>

      {/* 10 market */}
      <Slide n={10}>
        <Kicker>Market and business model</Kicker>
        <H size={64}>A phone and a walk replace days of site survey.</H>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 30, marginTop: 64 }}>
          <Card title="Per-site audit">Developers and consultants commission an audit and brief for permits and community meetings.</Card>
          <Card title="City licence">Planning departments monitor every data center in their jurisdiction, before and after construction.</Card>
          <Card title="Free tier">Community groups, journalists and researchers audit their own street.</Card>
        </div>
      </Slide>

      {/* 11 competition */}
      <Slide n={11}>
        <Kicker>Landscape</Kicker>
        <H size={64}>The only tool that joins the building, the people and the rules.</H>
        <table style={{ width: "100%", marginTop: 50, borderCollapse: "collapse", fontSize: 26, textAlign: "center" }}>
          <thead><tr style={{ color: MUTED, fontSize: 20, textTransform: "uppercase", letterSpacing: ".06em" }}><th style={{ textAlign: "left", padding: "0 0 14px" }}></th><th>Built frontage</th><th>People</th><th>Guideline check + brief</th><th>Hardware</th></tr></thead>
          <tbody>
            {[["Manual site visit / Gehl survey", "manual", "manual", "expert, slow", "none, costly hours"], ["Sensor counters", "—", "counts", "—", "dedicated sensors"], ["GIS / map tools", "map data only", "—", "—", "none"], ["Good Neighbor Lens", "SAM 3", "walking video", "agent + human approval", "a phone"]].map((r, i) => (
              <tr key={r[0]} style={{ borderTop: "1.5px solid #e1e5e1", background: i === 3 ? "#e2f1ea" : undefined, fontWeight: i === 3 ? 700 : 400 }}>
                <td style={{ textAlign: "left", padding: "20px 16px" }}>{r[0]}</td>{r.slice(1).map((c, j) => <td key={j} style={{ color: i === 3 ? INK : MUTED }}>{c}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </Slide>

      {/* 12 roadmap */}
      <Slide n={12} dark>
        <Kicker dark>Next</Kicker>
        <H>Same engine, any public space.</H>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 26, marginTop: 70, color: INK }}>
          <Card title="Before / after">Re-walk after changes; track whether the street improved.</Card>
          <Card title="Noise and heat">Calibrated audio and thermal layers next to equipment.</Card>
          <Card title="Portfolio view">Every data center in a city or an operator's portfolio.</Card>
          <Card title="Design tools">Export findings to Rhino / Grasshopper and Gehl PLDP open data.</Card>
        </div>
        <div style={{ position: "absolute", left: 120, bottom: 120, fontSize: 30, color: "#cfe3dd" }}>Faces and plates blurred · operators not named · benchmarks, not law</div>
      </Slide>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<Deck />);
