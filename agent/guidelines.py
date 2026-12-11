"""International good-practice benchmarks for data centers at street level.

These are NOT Korean law. Each item maps a public guideline to evidence we can measure.
check(summary) returns pass / watch / fail per item with the numbers used.
"""
from __future__ import annotations

CHECKLIST = [
    {
        "id": "equipment_screened",
        "title": "Cooling and power equipment enclosed or screened from the street",
        "source": "Fairfax County Zoning Ordinance Amendment on data centers (2024); ULI Local Guidelines for Data Center Development (2024)",
        "evidence": "Share of street images where SAM 3 finds a visible outdoor AC unit, cooling tower or generator",
    },
    {
        "id": "residential_setback",
        "title": "Setback from residential property (Fairfax 200 ft / 61 m; Loudoun best practice 500 ft / 152 m)",
        "source": "Fairfax County ZOA 2024; Loudoun County 15 Best Practices for Communities Considering Data Centers",
        "evidence": "OSM distance from the data center footprint to the nearest residential building or zone",
    },
    {
        "id": "windows_principal_facade",
        "title": "Windows / active uses on principal facades instead of blank walls",
        "source": "Loudoun County 15 Best Practices; ULI 2024",
        "evidence": "Facade-weighted blank-wall ratio and window ratio on the data center frontage",
    },
    {
        "id": "natural_screening",
        "title": "Natural screening: street trees, hedges, landscaped buffer",
        "source": "Loudoun County 15 Best Practices; Fairfax ZOA 2024 (landscaping and screening)",
        "evidence": "Mean greenery share (trees + shrubs) in frontage images",
    },
    {
        "id": "permeable_edge",
        "title": "Avoid long fenced / walled edges facing the sidewalk",
        "source": "ULI 2024 (site design and community integration)",
        "evidence": "Fence and security-gate share of the street edge",
    },
    {
        "id": "public_life",
        "title": "People still walk and linger along the frontage",
        "source": "Gehl Institute Public Life Data Protocol (method); compared with the neighbour block or opposite sidewalk",
        "evidence": "Pedestrians met per 100 m walked and people sitting, data center frontage vs control",
    },
    {
        "id": "transit_proximity",
        "title": "Location relative to transit (Fairfax: within 1 mile of Metro needs extra review)",
        "source": "Fairfax County ZOA 2024. Reported for context; Seoul's dense transit network makes this a weak criterion",
        "evidence": "OSM distance to the nearest subway station",
    },
]


def _status(value, good, bad, higher_is_better=True):
    if value is None:
        return "no_data"
    if higher_is_better:
        return "pass" if value >= good else ("fail" if value < bad else "watch")
    return "pass" if value <= good else ("fail" if value > bad else "watch")


def check(summary: dict) -> list[dict]:
    f = summary["frontage"].get("dc_frontage") or summary["frontage"]["all"] or {}
    ctrl = summary["frontage"].get("neighbour") or summary["frontage"].get("opposite") or {}
    ctx = summary["context"]
    pl = summary["public_life"]
    p_dc = (pl["by_zone"].get("dc_frontage") or pl.get("all") or {}).get("per_100m")
    p_ctrl = (pl["by_zone"].get("neighbour") or pl["by_zone"].get("opposite") or {}).get("per_100m")
    res = []
    for item in CHECKLIST:
        r = {k: item[k] for k in ("id", "title", "source", "evidence")}
        if item["id"] == "equipment_screened":
            v = f.get("equipment_share")
            r.update(value=v, status=_status(v, 0.03, 0.12, higher_is_better=False),
                     detail=f"{f.get('images_with_equipment', 0)} of {f.get('n_images', 0)} frontage images show equipment")
        elif item["id"] == "residential_setback":
            v = ctx.get("dist_residential_m")
            r.update(value=v, status=_status(v, 152, 61),
                     detail=f"nearest residential {v} m; {ctx.get('residential_buildings_within_61m')} residential buildings within 61 m, "
                            f"{ctx.get('residential_buildings_within_152m')} within 152 m")
        elif item["id"] == "windows_principal_facade":
            v = f.get("blank_wall_ratio")
            r.update(value=v, status=_status(v, 0.6, 0.85, higher_is_better=False),
                     detail=f"blank-wall ratio {v}, window ratio {f.get('window_ratio')} (control block {ctrl.get('blank_wall_ratio')})")
        elif item["id"] == "natural_screening":
            v = f.get("greenery")
            r.update(value=v, status=_status(v, 0.20, 0.08),
                     detail=f"greenery share {v} (control {ctrl.get('greenery')})")
        elif item["id"] == "permeable_edge":
            v = f.get("fence_share")
            r.update(value=v, status=_status(v, 0.10, 0.30, higher_is_better=False),
                     detail=f"fence/gate share of street edge {v} (control {ctrl.get('fence_share')})")
        elif item["id"] == "public_life":
            ratio = round(p_dc / p_ctrl, 2) if p_dc is not None and p_ctrl else None
            st = "no_data" if p_dc is None else ("pass" if (ratio or 1) >= 0.8 else ("fail" if (ratio or 1) < 0.5 else "watch"))
            r.update(value=p_dc, status=st,
                     detail=f"{p_dc} pedestrians / 100 m at the frontage vs {p_ctrl} at the control (ratio {ratio})")
        elif item["id"] == "transit_proximity":
            v = ctx.get("dist_subway_m")
            r.update(value=v, status="info", detail=f"nearest subway {v} m")
        res.append(r)
    return res
