"""Good Neighbor Lens agent: Claude (tool use) audits one data center site and writes a brief.

Every number the agent uses comes from a tool (cached pipeline outputs); every finding and
intervention carries evidence ids that the web app links to images / map points.
A human approves, edits or rejects each intervention in the web app.

Usage: python -m agent.agent L19 [L06 ...] | all | audit
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import sys
from pathlib import Path

import anthropic

from agent.guidelines import check
from pipeline.config import CACHE, PUBLIC, SITES

MODEL = "claude-sonnet-5-5"
MAX_IMAGES = 4
BRIEFS = PUBLIC / "briefs"

SYSTEM = """You are Good Neighbor Lens, an urban-design audit agent. You assess how one data center in Seoul meets the street and write a short, evidence-based "Good Neighbor brief" for a city planner, who will approve, edit or reject each recommendation.

Evidence you can use, all through tools:
- frontage metrics from SAM 3 text-prompt segmentation of geotagged street photos and walking-video frames (blank-wall ratio, window ratio, fence share, greenery, visible equipment), split into the data center frontage and a control (neighbour block or opposite sidewalk);
- public life from the walking videos: unique pedestrians met per 100 m walked and people sitting, per zone;
- OpenStreetMap context: distances to homes, schools, transit, land use;
- a checklist of international good-practice benchmarks (Fairfax County, Loudoun County, ULI, Gehl PLDP). These are benchmarks, not Korean law; never call them legal requirements.
- view_image lets you look at up to 4 face-blurred evidence images with their segmentation overlay. Use it to confirm what the numbers suggest before you recommend a physical change.

Rules:
- Call get_site_summary and check_guidelines first. Ground every claim in a tool result and cite evidence ids (image ids like IMG_0334 or IMG_0317_f0012, or checklist ids). Do not invent numbers.
- Metrics come from automated segmentation of a short walk on one day: say so where it matters, and prefer comparisons (frontage vs control, this site vs the 10-site median) over absolute claims.
- Refer to the site only by its code and district (for example "L19, Mokdong"). Never name or guess the operator.
- Propose 2 to 4 interventions with propose_intervention, ranked by impact on the street, each concrete and located (which face, which stretch), each linked to evidence.
- Finish by calling write_brief exactly once. Keep the brief plain and short: a planner should read it in two minutes."""

TOOLS = [
    {
        "name": "get_site_summary",
        "description": "Frontage metrics by zone (dc_frontage / neighbour / opposite / all), public life by zone and by video, OSM context and the Good Neighbor Score with its parts for one site.",
        "input_schema": {"type": "object", "properties": {"site": {"type": "string"}}, "required": ["site"], "additionalProperties": False},
    },
    {
        "name": "check_guidelines",
        "description": "Evaluate the site against the good-practice checklist. Returns pass / watch / fail / no_data per item with the value and source.",
        "input_schema": {"type": "object", "properties": {"site": {"type": "string"}}, "required": ["site"], "additionalProperties": False},
    },
    {
        "name": "compare_sides",
        "description": "Data center frontage versus control (neighbour block or opposite sidewalk): side-by-side metrics and differences.",
        "input_schema": {"type": "object", "properties": {"site": {"type": "string"}}, "required": ["site"], "additionalProperties": False},
    },
    {
        "name": "rank_sites",
        "description": "All audited sites ranked by a metric, with the median, to put one site in context. metric: score, blank_wall_ratio, greenery, fence_share, equipment_share, ped_per_100m, dist_residential_m.",
        "input_schema": {"type": "object", "properties": {"metric": {"type": "string"}}, "required": ["metric"], "additionalProperties": False},
    },
    {
        "name": "list_evidence",
        "description": "Evidence images available for a site (face-blurred, published), with zone, position along the walk and key metrics. Optional sort: blank_wall_ratio, equipment_count, greenery, fence_share, people_count.",
        "input_schema": {
            "type": "object",
            "properties": {"site": {"type": "string"}, "sort": {"type": "string"}, "zone": {"type": "string"}},
            "required": ["site"],
            "additionalProperties": False,
        },
    },
    {
        "name": "view_image",
        "description": "Look at one evidence image with its SAM 3 overlay (grey = building/wall, blue = window, orange = fence/gate, green = trees/shrubs, red = equipment, cyan = people). At most 4 per site.",
        "input_schema": {"type": "object", "properties": {"site": {"type": "string"}, "image_id": {"type": "string"}}, "required": ["site", "image_id"], "additionalProperties": False},
    },
    {
        "name": "propose_intervention",
        "description": "Record one recommended design change for the planner to approve, edit or reject.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Short imperative title, e.g. 'Screen the rooftop condensers on the east face'"},
                "problem": {"type": "string", "description": "What the evidence shows, with numbers"},
                "action": {"type": "string", "description": "The concrete design change"},
                "location": {"type": "string", "description": "Where: face / street / stretch"},
                "evidence_ids": {"type": "array", "items": {"type": "string"}},
                "guideline_ids": {"type": "array", "items": {"type": "string"}},
                "impact": {"type": "string", "enum": ["high", "medium", "low"]},
                "effort": {"type": "string", "enum": ["low", "medium", "high"]},
            },
            "required": ["title", "problem", "action", "location", "evidence_ids", "guideline_ids", "impact", "effort"],
            "additionalProperties": False,
        },
    },
    {
        "name": "write_brief",
        "description": "Finish: write the Good Neighbor brief. Call once, after proposing interventions.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "headline": {"type": "string", "description": "One sentence verdict"},
                "verdict": {"type": "string", "enum": ["good_neighbor", "mixed", "poor_neighbor"]},
                "summary": {"type": "string", "description": "3-5 sentences"},
                "findings": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string"},
                            "evidence_ids": {"type": "array", "items": {"type": "string"}},
                            "kind": {"type": "string", "enum": ["concern", "strength", "context"]},
                        },
                        "required": ["text", "evidence_ids", "kind"],
                        "additionalProperties": False,
                    },
                },
                "caveats": {"type": "string"},
            },
            "required": ["headline", "verdict", "summary", "findings", "caveats"],
            "additionalProperties": False,
        },
    },
]
TOOLS[-1]["cache_control"] = {"type": "ephemeral"}


# ---------------------------------------------------------------- tool implementations
def _summary(site):
    return json.loads((CACHE / "summary" / f"{site}.json").read_text(encoding="utf-8"))


def _evidence(site):
    p = PUBLIC / "evidence" / f"{site}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def compare_sides(site):
    s = _summary(site)
    f = s["frontage"]
    dc = f.get("dc_frontage") or {}
    ctrl_name = "opposite" if "opposite" in f else "neighbour"
    ctrl = f.get(ctrl_name) or {}
    keys = ["blank_wall_ratio", "window_ratio", "fence_share", "greenery", "equipment_share", "n_images"]
    rows = {k: {"dc_frontage": dc.get(k), ctrl_name: ctrl.get(k)} for k in keys}
    pz = s["public_life"]["by_zone"]
    rows["ped_per_100m"] = {"dc_frontage": (pz.get("dc_frontage") or {}).get("per_100m"), ctrl_name: (pz.get(ctrl_name) or {}).get("per_100m")}
    rows["sitting_per_100m"] = {"dc_frontage": (pz.get("dc_frontage") or {}).get("sitting_per_100m"), ctrl_name: (pz.get(ctrl_name) or {}).get("sitting_per_100m")}
    return {"site": site, "control": ctrl_name, "metrics": rows}


def rank_sites(metric):
    sites = json.loads((PUBLIC / "sites.json").read_text(encoding="utf-8"))
    key = "score" if metric == "score" else metric
    vals = [(x["site"], x["area"], x.get(key)) for x in sites if x.get(key) is not None]
    rev = key in ("score", "greenery", "ped_per_100m", "dist_residential_m")
    vals.sort(key=lambda t: t[2], reverse=rev)
    nums = sorted(v for _, _, v in vals)
    med = nums[len(nums) // 2] if nums else None
    return {"metric": key, "best_first": [{"site": a, "area": b, "value": v} for a, b, v in vals], "median": med}


def list_evidence(site, sort=None, zone=None):
    ev = _evidence(site)
    if zone:
        ev = [e for e in ev if e["zone"] == zone]
    if sort:
        ev = sorted(ev, key=lambda e: (e.get(sort) is None, -(e.get(sort) or 0)))
    return [{k: e.get(k) for k in ("id", "kind", "zone", "walk_m", "blank_wall_ratio", "window_ratio", "fence_share", "greenery", "equipment_count", "people_count")} for e in ev[:20]]


class Run:
    def __init__(self, site):
        self.site = site
        self.images = 0
        self.interventions = []
        self.brief = None
        self.trace = []

    def call(self, name, args):
        site = args.get("site", self.site)
        if site not in SITES:
            return {"error": f"unknown site {site}"}
        if name == "get_site_summary":
            s = _summary(site)
            s["context"].pop("attribution", None)
            return s
        if name == "check_guidelines":
            return check(_summary(site))
        if name == "compare_sides":
            return compare_sides(site)
        if name == "rank_sites":
            return rank_sites(args["metric"])
        if name == "list_evidence":
            return list_evidence(site, args.get("sort"), args.get("zone"))
        if name == "view_image":
            if self.images >= MAX_IMAGES:
                return {"error": "image budget used (4 per site)"}
            iid = args["image_id"]
            p = CACHE / "overlay" / site / f"{iid}.jpg"
            if not p.exists():
                return {"error": f"no published image {iid}; use list_evidence"}
            self.images += 1
            return {"_blocks": [{"type": "text", "text": f"{iid} (face-blurred, SAM 3 overlay)"},
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(p.read_bytes()).decode()}}]}
        if name == "propose_intervention":
            iv = {"id": f"{self.site}-R{len(self.interventions) + 1}", **args, "status": "proposed"}
            self.interventions.append(iv)
            return {"recorded": iv["id"]}
        if name == "write_brief":
            self.brief = args
            return {"saved": True}
        return {"error": f"unknown tool {name}"}


def _create(client, **kw):
    try:
        return client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kw)
    except TypeError:
        return client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], extra_body={"fallbacks": "default"}, **kw)


def audit_site(site: str, client: anthropic.Anthropic | None = None, question: str | None = None) -> dict:
    client = client or anthropic.Anthropic()
    run = Run(site)
    area = SITES[site][1]
    q = question or f"Is the data center at {site} ({area}) a good neighbor at street level? What should change first?"
    messages = [{"role": "user", "content": q}]
    usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
    for _ in range(16):
        resp = _create(
            client, model=MODEL, max_tokens=16000,
            system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
            tools=TOOLS, messages=messages, output_config={"effort": "medium"},
        )
        u = resp.usage
        usage["input"] += u.input_tokens
        usage["output"] += u.output_tokens
        usage["cache_read"] += u.cache_read_input_tokens or 0
        usage["cache_write"] += u.cache_creation_input_tokens or 0
        if resp.stop_reason == "refusal":
            raise RuntimeError(f"refusal: {resp.stop_details}")
        messages.append({"role": "assistant", "content": resp.content})
        texts = [b.text for b in resp.content if b.type == "text" and b.text.strip()]
        if texts:
            run.trace.append({"type": "note", "text": " ".join(texts)})
        if resp.stop_reason != "tool_use":
            break
        results = []
        for b in resp.content:
            if b.type != "tool_use":
                continue
            args = dict(b.input) if isinstance(b.input, dict) else json.loads(b.input)
            out = run.call(b.name, args)
            run.trace.append({"type": "tool", "name": b.name, "input": args,
                              "summary": out if b.name in ("propose_intervention", "write_brief") else _short(out)})
            content = out["_blocks"] if isinstance(out, dict) and "_blocks" in out else json.dumps(out, ensure_ascii=False)
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": content, "is_error": isinstance(out, dict) and "error" in out})
        messages.append({"role": "user", "content": results})
        if run.brief is not None and resp.stop_reason == "tool_use" and all(b.name == "write_brief" for b in resp.content if b.type == "tool_use"):
            break
    cost = usage["input"] * 2e-6 + usage["output"] * 10e-6 + usage["cache_read"] * 0.1e-6 + usage["cache_write"] * 2.5e-6
    out = {
        "site": site, "question": q, "model": MODEL,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "brief": run.brief, "interventions": run.interventions,
        "checklist": check(_summary(site)), "trace": run.trace,
        "usage": usage, "est_cost_usd": round(cost, 3),
    }
    BRIEFS.mkdir(parents=True, exist_ok=True)
    (BRIEFS / f"{site}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"[{site}] verdict={run.brief and run.brief['verdict']} interventions={len(run.interventions)} "
          f"images={run.images} cost~${out['est_cost_usd']}", flush=True)
    return out


def _short(out):
    s = "[image]" if isinstance(out, dict) and "_blocks" in out else json.dumps(out, ensure_ascii=False)
    return s if len(s) < 400 else s[:400] + "..."


AUDIT_SYSTEM = """You write the cross-site summary of the Seoul Data Center Street Audit (10 sites, codes only, never operator names). Use rank_sites for several metrics and get_site_summary for the best and worst sites, then call write_brief once: headline = the main pattern, summary = what separates good from poor neighbors, findings = 3-5 comparisons with site codes as evidence ids. Benchmarks are international good practice, not Korean law. Plain, short."""


def audit_all(client=None):
    client = client or anthropic.Anthropic()
    run = Run("L19")
    tools = [t for t in TOOLS if t["name"] in ("get_site_summary", "rank_sites", "write_brief")]
    messages = [{"role": "user", "content": "Summarise the 10-site street audit: which data centers are the best and worst neighbors, and why?"}]
    usage = {"input": 0, "output": 0}
    for _ in range(12):
        resp = _create(client, model=MODEL, max_tokens=16000, system=AUDIT_SYSTEM, tools=tools, messages=messages, output_config={"effort": "medium"})
        usage["input"] += resp.usage.input_tokens
        usage["output"] += resp.usage.output_tokens
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason != "tool_use":
            break
        results = []
        for b in resp.content:
            if b.type == "tool_use":
                out = run.call(b.name, dict(b.input))
                run.trace.append({"type": "tool", "name": b.name, "input": dict(b.input)})
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(out, ensure_ascii=False)})
        messages.append({"role": "user", "content": results})
        if run.brief:
            break
    out = {"brief": run.brief, "trace": run.trace, "usage": usage, "model": MODEL,
           "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    BRIEFS.mkdir(parents=True, exist_ok=True)
    (BRIEFS / "_audit.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print("[audit] done", usage, flush=True)


if __name__ == "__main__":
    args = sys.argv[1:] or ["L19"]
    c = anthropic.Anthropic()
    if args == ["audit"]:
        audit_all(c)
    else:
        for s in (list(SITES) if args == ["all"] else args):
            audit_site(s, c)
