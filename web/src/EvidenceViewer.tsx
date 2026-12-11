import { useEffect, useMemo, useRef, useState } from "react";
import { GROUPS, groupOfLabel } from "./labels";
import { fmtPct, imgUrl, ZONE_LABEL } from "./data";
import type { Evidence, PointRow } from "./types";

interface Props {
  site: string;
  point: PointRow | null;
  hasImage: boolean;
}

function loadImg(src: string): Promise<HTMLImageElement> {
  return new Promise((res, rej) => {
    const im = new Image();
    im.onload = () => res(im);
    im.onerror = rej;
    im.src = src;
  });
}

export default function EvidenceViewer({ site, point, hasImage }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [alpha, setAlpha] = useState(0.55);
  const [groups, setGroups] = useState(() => Object.fromEntries(GROUPS.map((g) => [g.key, g.on])));
  const [hover, setHover] = useState<string | null>(null);
  const [state, setState] = useState<"idle" | "loading" | "ok" | "err">("idle");
  const data = useRef<{ img: HTMLImageElement; mask: Uint8ClampedArray; w: number; h: number } | null>(null);

  const lut = useMemo(() => {
    const t = new Uint8ClampedArray(256 * 4);
    for (let v = 1; v < 32; v++) {
      const g = groupOfLabel(v);
      if (g && groups[g.key]) {
        t.set([...g.color, 255], v * 4);
      }
    }
    return t;
  }, [groups]);

  useEffect(() => {
    data.current = null;
    if (!point || !hasImage) {
      setState("idle");
      draw();
      return;
    }
    let live = true;
    setState("loading");
    Promise.all([loadImg(imgUrl(site, point.id)), loadImg(imgUrl(site, point.id, "mask"))])
      .then(([img, m]) => {
        if (!live) return;
        const c = document.createElement("canvas");
        c.width = img.naturalWidth;
        c.height = img.naturalHeight;
        const ctx = c.getContext("2d")!;
        ctx.imageSmoothingEnabled = false;
        ctx.drawImage(m, 0, 0, c.width, c.height);
        const md = ctx.getImageData(0, 0, c.width, c.height).data;
        const mask = new Uint8ClampedArray(c.width * c.height);
        for (let i = 0; i < mask.length; i++) mask[i] = md[i * 4];
        data.current = { img, mask, w: c.width, h: c.height };
        setState("ok");
      })
      .catch(() => live && setState("err"));
    return () => {
      live = false;
    };
  }, [site, point?.id, hasImage]);

  useEffect(draw, [state, alpha, lut]);

  function draw() {
    const cv = canvas.current;
    if (!cv) return;
    const d = data.current;
    const ctx = cv.getContext("2d")!;
    if (!d) {
      ctx.clearRect(0, 0, cv.width, cv.height);
      return;
    }
    cv.width = d.w;
    cv.height = d.h;
    ctx.drawImage(d.img, 0, 0);
    const base = ctx.getImageData(0, 0, d.w, d.h);
    const px = base.data;
    for (let i = 0, j = 0; i < d.mask.length; i++, j += 4) {
      const v = d.mask[i];
      if (!v) continue;
      const k = v * 4;
      if (!lut[k + 3]) continue;
      px[j] = px[j] * (1 - alpha) + lut[k] * alpha;
      px[j + 1] = px[j + 1] * (1 - alpha) + lut[k + 1] * alpha;
      px[j + 2] = px[j + 2] * (1 - alpha) + lut[k + 2] * alpha;
    }
    ctx.putImageData(base, 0, 0);
  }

  function onMove(e: React.MouseEvent<HTMLCanvasElement>) {
    const d = data.current;
    if (!d) return;
    const r = e.currentTarget.getBoundingClientRect();
    // canvas is object-fit: contain inside the box
    const scale = Math.min(r.width / d.w, r.height / d.h);
    const ox = (r.width - d.w * scale) / 2;
    const oy = (r.height - d.h * scale) / 2;
    const x = Math.floor((e.clientX - r.left - ox) / scale);
    const y = Math.floor((e.clientY - r.top - oy) / scale);
    if (x < 0 || y < 0 || x >= d.w || y >= d.h) return setHover(null);
    const g = groupOfLabel(d.mask[y * d.w + x]);
    setHover(g ? g.name : null);
  }

  const pt = point as Evidence | null;
  return (
    <div>
      <div className="viewer">
        <canvas ref={canvas} onMouseMove={onMove} onMouseLeave={() => setHover(null)} />
        {pt && (
          <span className="tag">
            <span className="mono">{pt.id}</span> · {ZONE_LABEL[pt.zone] ?? pt.zone}
            {pt.walk_m != null && pt.kind === "frame" ? ` · ${Math.round(pt.walk_m)} m into walk` : pt.kind === "photo" ? " · photo" : ""}
          </span>
        )}
        {hover && <span className="hover-tag">{hover}</span>}
        {state !== "ok" && (
          <div className="empty">
            {!point && "Click a point on the map or a thumbnail below"}
            {point && !hasImage && "Metrics only: this point is not in the published image sample (privacy: only a face-blurred sample is released)"}
            {state === "loading" && "Loading…"}
            {state === "err" && "Image not available"}
          </div>
        )}
      </div>
      <div className="viewer-tools">
        <span>Mask</span>
        <input type="range" min={0} max={0.9} step={0.05} value={alpha} onChange={(e) => setAlpha(+e.target.value)} />
        <span className="tnum">{Math.round(alpha * 100)}%</span>
      </div>
      <div className="legend">
        {GROUPS.map((g) => (
          <button key={g.key} className={groups[g.key] ? "" : "off"} onClick={() => setGroups({ ...groups, [g.key]: !groups[g.key] })}>
            <span className="sw" style={{ background: `rgb(${g.color.join(",")})` }} />
            {g.name}
          </button>
        ))}
      </div>
      {point && (
        <div className="metrics-row">
          <div className="metric"><small>Blank wall</small><b>{fmtPct(point.blank_wall_ratio)}</b></div>
          <div className="metric"><small>Greenery</small><b>{fmtPct(point.greenery)}</b></div>
          <div className="metric"><small>Fence</small><b>{fmtPct(point.fence_share)}</b></div>
          <div className="metric"><small>People</small><b>{point.people_count}</b></div>
        </div>
      )}
    </div>
  );
}
