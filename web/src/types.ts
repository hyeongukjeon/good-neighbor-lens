export type Zone = "dc_frontage" | "neighbour" | "opposite";

export interface SiteRow {
  site: string;
  area: string;
  area_ko: string;
  lat: number;
  lon: number;
  rank: number;
  score: number | null;
  score_parts: Record<string, number>;
  blank_wall_ratio: number | null;
  greenery: number | null;
  fence_share: number | null;
  equipment_share: number | null;
  ped_per_100m: number | null;
  ped_per_100m_neighbour: number | null;
  dist_residential_m: number | null;
  dist_school_m: number | null;
  dist_subway_m: number | null;
}

export interface PointRow {
  id: string;
  kind: "photo" | "frame";
  lat: number;
  lon: number;
  zone: Zone;
  video?: string | null;
  walk_m?: number | null;
  blank_wall_ratio: number | null;
  window_ratio: number | null;
  fence_share: number | null;
  greenery: number;
  equipment_count: number;
  people_count: number;
  bench_count: number;
}

export interface Evidence extends PointRow {
  w: number;
  h: number;
}

export interface FrontageAgg {
  n_images: number;
  blank_wall_ratio: number | null;
  window_ratio: number | null;
  fence_share: number | null;
  greenery: number | null;
  sidewalk: number | null;
  facade_share: number | null;
  images_with_equipment: number;
  equipment_share: number;
  images_with_bench: number;
}

export interface LifeAgg {
  walk_m: number;
  people: number;
  sitting: number;
  per_100m: number | null;
  sitting_per_100m: number | null;
}

export interface Summary {
  site: string;
  area_en: string;
  area_ko: string;
  good_neighbor_score: number | null;
  score_parts: Record<string, number>;
  context: Record<string, any>;
  frontage: Record<string, FrontageAgg | null>;
  public_life: { by_zone: Record<string, LifeAgg>; all: LifeAgg | null; by_video: Record<string, any> };
}

export interface CheckItem {
  id: string;
  title: string;
  source: string;
  evidence: string;
  value: number | null;
  status: "pass" | "watch" | "fail" | "no_data" | "info";
  detail: string;
}

export interface Intervention {
  id: string;
  title: string;
  problem: string;
  action: string;
  location: string;
  evidence_ids: string[];
  guideline_ids: string[];
  impact: "high" | "medium" | "low";
  effort: "low" | "medium" | "high";
  status: string;
}

export interface Finding {
  text: string;
  evidence_ids: string[];
  kind: "concern" | "strength" | "context";
}

export interface Brief {
  site: string;
  question: string;
  model: string;
  generated_at: string;
  brief: {
    headline: string;
    verdict: "good_neighbor" | "mixed" | "poor_neighbor";
    summary: string;
    findings: Finding[];
    caveats: string;
  } | null;
  interventions: Intervention[];
  checklist: CheckItem[];
  trace: { type: "tool" | "note"; name?: string; input?: any; summary?: any; text?: string }[];
  est_cost_usd?: number;
}

export interface Decision {
  status: "approved" | "edited" | "rejected" | "proposed";
  note?: string;
  action?: string;
  at?: string;
}
