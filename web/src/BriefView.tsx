import { useEffect, useState } from "react";
import type { Brief, Decision, Intervention } from "./types";

const KEY = "gnl.decisions.v1";

function loadDecisions(): Record<string, Decision> {
  try {
    return JSON.parse(localStorage.getItem(KEY) || "{}");
  } catch {
    return {};
  }
}

interface Props {
  site: string;
  brief: Brief | null;
  onEvidence: (id: string) => void;
}

const isImageId = (_id: string) => true; // image ids open the evidence viewer, checklist ids open the checklist

export default function BriefView({ site, brief, onEvidence }: Props) {
  const [dec, setDec] = useState<Record<string, Decision>>(loadDecisions);
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");

  useEffect(() => {
    localStorage.setItem(KEY, JSON.stringify(dec));
  }, [dec]);

  if (!brief) return <div className="section"><div className="skeleton" style={{ height: 320 }} /></div>;
  if (!brief.brief) return <div className="section"><p className="note">The agent has not produced a brief for this site yet.</p></div>;

  const ivs = brief.interventions;
  const set = (id: string, d: Decision) => setDec({ ...dec, [id]: { ...d, at: new Date().toISOString() } });
  const st = (iv: Intervention) => dec[iv.id]?.status ?? "proposed";
  const counts = { approved: 0, edited: 0, rejected: 0, proposed: 0 } as Record<string, number>;
  ivs.forEach((iv) => counts[st(iv)]++);

  const exportJson = () => {
    const out = {
      site,
      exported_at: new Date().toISOString(),
      brief: brief.brief,
      interventions: ivs.map((iv) => ({ ...iv, decision: dec[iv.id] ?? { status: "proposed" } })),
    };
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(out, null, 2)], { type: "application/json" }));
    a.download = `good-neighbor-brief-${site}.json`;
    a.click();
  };

  const Ev = ({ ids }: { ids: string[] }) => (
    <>
      {[...new Set(ids)].map((id) =>
        isImageId(id) ? (
          <button key={id} className="ev" onClick={() => onEvidence(id)} title="Show evidence">{id}</button>
        ) : (
          <span key={id} className="ev" style={{ cursor: "default" }}>{id}</span>
        ),
      )}
    </>
  );

  return (
    <>
      <div className="section">
        <div className="eyebrow">Good Neighbor brief · drafted by the agent</div>
        <p className="brief-headline">{brief.brief.headline}</p>
        <p className="brief-summary">{brief.brief.summary}</p>
      </div>
      <div className="section">
        <div className="eyebrow">Findings</div>
        {brief.brief.findings.map((f, i) => (
          <div className="finding" key={i}>
            <span className="k" style={{ background: f.kind === "concern" ? "var(--bad)" : f.kind === "strength" ? "var(--good)" : "#9aa3a3" }} />
            <div>
              {f.text}
              <div><Ev ids={f.evidence_ids} /></div>
            </div>
          </div>
        ))}
      </div>
      <div className="section">
        <div className="eyebrow">
          Recommendations · your decision <span className="spacer" />
          <button className="btn ghost" onClick={exportJson} style={{ textTransform: "none", letterSpacing: 0, padding: "2px 6px" }}>Export JSON ↓</button>
        </div>
        <div className="progress" style={{ marginBottom: 14 }}>
          <span className="track">
            <i style={{ width: `${(counts.approved / ivs.length) * 100}%`, background: "var(--good)" }} />
            <i style={{ width: `${(counts.edited / ivs.length) * 100}%`, background: "var(--warn)" }} />
            <i style={{ width: `${(counts.rejected / ivs.length) * 100}%`, background: "var(--bad)" }} />
          </span>
          <span className="tnum">{ivs.length - counts.proposed}/{ivs.length} reviewed</span>
        </div>
        {ivs.map((iv) => {
          const s = st(iv);
          const d = dec[iv.id];
          return (
            <div key={iv.id} className={`iv ${s}`}>
              <div className="iv-top">
                <h4>{iv.title}</h4>
                <span className="rid">{iv.id.split("-").pop()}</span>
              </div>
              <dl>
                <dt>Problem</dt><dd>{iv.problem}</dd>
                <dt>Action</dt><dd>{s === "edited" && d?.action ? <><s style={{ color: "var(--ink-3)" }}>{iv.action}</s><br />{d.action}</> : iv.action}</dd>
                <dt>Where</dt><dd>{iv.location}</dd>
                <dt>Evidence</dt><dd><Ev ids={[...iv.evidence_ids, ...iv.guideline_ids]} /></dd>
              </dl>
              <div className="tags">
                <span className={`tagx ${iv.impact}`}>impact: {iv.impact}</span>
                <span className="tagx">effort: {iv.effort}</span>
              </div>
              {editing === iv.id ? (
                <>
                  <textarea className="edit" value={draft} onChange={(e) => setDraft(e.target.value)} autoFocus />
                  <div className="iv-actions">
                    <button className="btn primary" onClick={() => { set(iv.id, { status: "edited", action: draft }); setEditing(null); }}>Save edit</button>
                    <button className="btn ghost" onClick={() => setEditing(null)}>Cancel</button>
                  </div>
                </>
              ) : (
                <div className="iv-actions">
                  <button className="btn primary" onClick={() => set(iv.id, { status: "approved" })}>Approve</button>
                  <button className="btn" onClick={() => { setDraft(d?.action ?? iv.action); setEditing(iv.id); }}>Edit</button>
                  <button className="btn danger" onClick={() => set(iv.id, { status: "rejected" })}>Reject</button>
                  {s !== "proposed" && (
                    <>
                      <span className={`state-badge ${s}`}>{s === "approved" ? "✓ Approved" : s === "edited" ? "✎ Edited" : "✕ Rejected"}</span>
                      <button className="btn ghost" onClick={() => { const n = { ...dec }; delete n[iv.id]; setDec(n); }} title="Undo">↺</button>
                    </>
                  )}
                </div>
              )}
            </div>
          );
        })}
        <p className="note">Decisions are saved in this browser. The agent proposes; a person decides.</p>
      </div>
      <div className="section">
        <div className="eyebrow">Caveats</div>
        <p className="brief-summary" style={{ fontSize: 13 }}>{brief.brief.caveats}</p>
      </div>
      <div className="section">
        <details className="trace">
          <summary>How the agent worked: {brief.trace.filter((t) => t.type === "tool").length} tool calls</summary>
          <ol>
            {brief.trace.map((t, i) =>
              t.type === "tool" ? (
                <li key={i}>
                  <code>{t.name}</code>{" "}
                  {t.name === "view_image" ? <>looked at <button className="ev" onClick={() => onEvidence(t.input.image_id)}>{t.input.image_id}</button></> :
                    t.name === "propose_intervention" ? <>proposed “{t.input.title}”</> :
                    t.name === "rank_sites" ? <>ranked all sites by {t.input.metric}</> :
                    t.name === "list_evidence" ? <>listed evidence{t.input.sort ? ` by ${t.input.sort}` : ""}{t.input.zone ? ` in ${t.input.zone}` : ""}</> :
                    t.name === "write_brief" ? <>wrote the brief</> : null}
                </li>
              ) : (
                <li key={i} className="note-li" style={{ color: "var(--ink-3)" }}>{t.text}</li>
              ),
            )}
          </ol>
          <p className="note" style={{ marginTop: 10 }}>
            Model {brief.model} · generated {new Date(brief.generated_at).toLocaleString()}
            {brief.est_cost_usd != null ? ` · about $${brief.est_cost_usd.toFixed(2)}` : ""}
          </p>
        </details>
      </div>
    </>
  );
}
