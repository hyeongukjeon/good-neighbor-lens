// SAM 3 prompt classes, in label-map order (value = index + 1). Keep in sync with pipeline/frontage.py
export const PROMPTS = [
  "sidewalk",
  "building",
  "wall",
  "window",
  "glass curtain wall",
  "fence",
  "security gate",
  "shrub",
  "street tree",
  "bench",
  "air conditioner outdoor unit",
  "cooling tower",
  "generator",
  "person",
] as const;

export interface LabelGroup {
  key: string;
  name: string;
  color: [number, number, number];
  members: string[];
  on: boolean;
}

export const GROUPS: LabelGroup[] = [
  { key: "wall", name: "Blank wall / building", color: [128, 132, 146], members: ["building", "wall"], on: true },
  { key: "window", name: "Window / glass", color: [64, 156, 255], members: ["window", "glass curtain wall"], on: true },
  { key: "fence", name: "Fence / gate", color: [255, 140, 26], members: ["fence", "security gate"], on: true },
  { key: "green", name: "Trees / shrubs", color: [46, 170, 92], members: ["street tree", "shrub"], on: true },
  { key: "equip", name: "Exposed equipment", color: [232, 32, 64], members: ["air conditioner outdoor unit", "cooling tower", "generator"], on: true },
  { key: "bench", name: "Bench / seating", color: [176, 96, 255], members: ["bench"], on: true },
  { key: "person", name: "People (blurred)", color: [0, 205, 220], members: ["person"], on: true },
  { key: "sidewalk", name: "Sidewalk", color: [236, 196, 110], members: ["sidewalk"], on: false },
];

export function groupOfLabel(v: number): LabelGroup | null {
  if (v <= 0) return null;
  const name = PROMPTS[v - 1];
  return GROUPS.find((g) => g.members.includes(name)) ?? null;
}
