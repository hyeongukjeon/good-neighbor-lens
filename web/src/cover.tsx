// 16:9 cover (1920x1080) built from real results: a face-blurred frame, its SAM 3 overlay, and the key numbers.
// Open /cover.html?site=L19&img=IMG_0317_f0010 and screenshot at 1920x1080.
import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter";
import "@fontsource-variable/jetbrains-mono";
import { GROUPS, groupOfLabel } from "./labels";
import { load } from "./data";

const q = new URLSearchParams(location.search);
const SITE = q.get("site") || "L19";
const IMG = q.get("img") || "IMG_0317_f0010";

function Split() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const img = new Image();
    const m = new Image();
    let n = 0;
    const go = () => {
      if (++n < 2) return;
      const c = ref.current!;
      const W = 1240, H = 1080;
      c.width = W; c.height = H;
      const ctx = c.getContext("2d")!;
      // cover-fit the photo
      const s = Math.max(W / img.width, H / img.height);
      const dw = img.width * s, dh = img.height * s, dx = (W - dw) / 2, dy = (H - dh) / 2;
      ctx.drawImage(img, dx, dy, dw, dh);
      const off = document.createElement("canvas");
      off.width = img.width; off.height = img.height;
      const o = off.getContext("2d")!;
      o.imageSmoothingEnabled = false;
      o.drawImage(m, 0, 0, img.width, img.height);
      const md = o.getImageData(0, 0, img.width, img.height).data;
      o.drawImage(img, 0, 0);
      const base = o.getImageData(0, 0, img.width, img.height);
      const px = base.data;
      const a = 0.62;
      for (let i = 0; i < md.length; i += 4) {
        const g = groupOfLabel(md[i]);
        if (!g || g.key === "sidewalk") continue;
        px[i] = px[i] * (1 - a) + g.color[0] * a;
        px[i + 1] = px[i + 1] * (1 - a) + g.color[1] * a;
        px[i + 2] = px[i + 2] * (1 - a) + g.color[2] * a;
      }
      o.putImageData(base, 0, 0);
      // right 55% shows the analysis layer
      const split = W * 0.42;
      ctx.save();
      ctx.beginPath();
      ctx.rect(split, 0, W - split, H);
      ctx.clip();
      ctx.drawImage(off, dx, dy, dw, dh);
      ctx.restore();
      ctx.fillStyle = "#fff";
      ctx.fillRect(split - 2, 0, 4, H);
    };
    img.onload = go; m.onload = go;
    img.src = `/data/img/${SITE}/${IMG}.jpg`;
    m.src = `/data/img/${SITE}/${IMG}_m.png`;
  }, []);
  return <canvas ref={ref} style={{ position: "absolute", right: 0, top: 0, width: 1240, height: 1080 }} />;
}

function Cover() {
  const [s, setS] = useState<any>(null);
  useEffect(() => {
    load<any>(`summary/${SITE}.json`).then(setS).catch(() => {});
  }, []);
  const pz = s?.public_life?.by_zone ?? {};
  const ctrl = pz.opposite ?? pz.neighbour;
  const f = s?.frontage?.dc_frontage;
  return (
    <div style={{ position: "relative", width: 1920, height: 1080, fontFamily: "'Inter Variable', sans-serif", color: "#eef6f3", overflow: "hidden" }}>
      <Split />
      <div style={{ position: "absolute", left: 0, top: 0, width: 820, height: 1080, background: "linear-gradient(90deg,#0e1f1d 76%,rgba(14,31,29,0))" }} />
      <div style={{ position: "absolute", left: 90, top: 96, width: 560 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 18 }}>
          <svg width="64" height="64" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#1b4a45" /><rect x="14" y="18" width="22" height="30" rx="2" fill="#8a9696" /><rect x="40" y="30" width="10" height="18" rx="5" fill="#3fb37f" /><circle cx="45" cy="26" r="7" fill="#3fb37f" /><circle cx="32" cy="32" r="22" fill="none" stroke="#f4c95d" strokeWidth="4" /></svg>
          <span style={{ fontSize: 22, letterSpacing: "0.14em", textTransform: "uppercase", color: "#9fc9bd", fontWeight: 600 }}>AI agent · urban audit</span>
        </div>
        <h1 style={{ fontSize: 104, lineHeight: 0.98, letterSpacing: "-0.045em", margin: "44px 0 0", fontWeight: 780 }}>Good<br />Neighbor<br />Lens</h1>
        <p style={{ fontSize: 34, lineHeight: 1.3, color: "#cfe3dd", margin: "34px 0 0", letterSpacing: "-0.015em", fontWeight: 450 }}>
          An AI agent that audits how data centers meet the street.
        </p>
        {f && ctrl && (
          <div style={{ display: "flex", gap: 40, marginTop: 70 }}>
            <div>
              <div style={{ fontSize: 64, fontWeight: 760, letterSpacing: "-0.04em", fontVariantNumeric: "tabular-nums" }}>{Math.round((f.blank_wall_ratio ?? 0) * 100)}%</div>
              <div style={{ fontSize: 20, color: "#9fc9bd", marginTop: 4 }}>blank wall on the<br />data-center frontage</div>
            </div>
            <div>
              <div style={{ fontSize: 64, fontWeight: 760, letterSpacing: "-0.04em", fontVariantNumeric: "tabular-nums" }}>{pz.dc_frontage?.per_100m} <span style={{ fontSize: 30, color: "#9fc9bd", fontWeight: 500 }}>vs</span> {ctrl.per_100m}</div>
              <div style={{ fontSize: 20, color: "#9fc9bd", marginTop: 4 }}>pedestrians per 100 m:<br />frontage vs opposite sidewalk</div>
            </div>
          </div>
        )}
        <div style={{ position: "absolute", top: 800, display: "flex", gap: 12, flexWrap: "wrap", width: 560 }}>
          {["SAM 3", "Claude tool use", "OpenStreetMap", "Human approval"].map((t) => (
            <span key={t} style={{ fontSize: 19, padding: "8px 16px", borderRadius: 999, border: "1.5px solid #3c6a63", color: "#cfe3dd" }}>{t}</span>
          ))}
        </div>
      </div>
      <div style={{ position: "absolute", right: 36, bottom: 32, display: "flex", gap: 10, flexWrap: "wrap", justifyContent: "flex-end", maxWidth: 900 }}>
        {GROUPS.filter((g) => g.key !== "sidewalk").map((g) => (
          <span key={g.key} style={{ display: "inline-flex", alignItems: "center", gap: 8, fontSize: 17, background: "rgba(14,31,29,0.78)", padding: "7px 12px", borderRadius: 999 }}>
            <i style={{ width: 13, height: 13, borderRadius: 4, background: `rgb(${g.color.join(",")})`, display: "inline-block" }} />{g.name}
          </span>
        ))}
      </div>
      <div style={{ position: "absolute", left: 90, bottom: 40, fontSize: 17, color: "#6f9a91", fontFamily: "'JetBrains Mono Variable', monospace" }}>
        Seoul · {SITE} · faces and plates blurred
      </div>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<Cover />);
