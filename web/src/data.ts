import { useEffect, useState } from "react";

const cache = new Map<string, Promise<any>>();

export function load<T>(path: string): Promise<T> {
  if (!cache.has(path)) {
    cache.set(
      path,
      fetch(`/data/${path}`).then((r) => {
        if (!r.ok) throw new Error(`${path}: ${r.status}`);
        return r.json();
      }),
    );
  }
  return cache.get(path)!;
}

export function useData<T>(path: string | null): T | null {
  const [v, setV] = useState<T | null>(null);
  useEffect(() => {
    let live = true;
    setV(null);
    if (!path) return;
    load<T>(path)
      .then((d) => live && setV(d))
      .catch(() => live && setV(null));
    return () => {
      live = false;
    };
  }, [path]);
  return v;
}

export const imgUrl = (site: string, id: string, kind: "img" | "mask" = "img") =>
  `/data/img/${site}/${id}${kind === "img" ? ".jpg" : "_m.png"}`;

export const fmtPct = (v: number | null | undefined, digits = 0) =>
  v === null || v === undefined ? "–" : `${(v * 100).toFixed(digits)}%`;

export const fmtNum = (v: number | null | undefined, digits = 1) =>
  v === null || v === undefined ? "–" : v.toFixed(digits);

export const fmtM = (v: number | null | undefined) =>
  v === null || v === undefined ? "–" : v >= 1000 ? `${(v / 1000).toFixed(1)} km` : `${Math.round(v)} m`;

/** score 0..100 -> colour on a red / amber / green scale tuned for the light basemap */
export function scoreColor(s: number | null | undefined): string {
  if (s === null || s === undefined) return "#9aa3a3";
  if (s < 40) return "#c8553d";
  if (s < 50) return "#e07b39";
  if (s < 60) return "#d9a441";
  if (s < 70) return "#6aa66e";
  return "#2f8f6b";
}

export const ZONE_LABEL: Record<string, string> = {
  dc_frontage: "Data center frontage",
  neighbour: "Neighbour block",
  opposite: "Opposite sidewalk",
  all: "All",
};
