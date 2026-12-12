"""Shot list for the 3D film: one Blender spec per narration scene.

python tools/film/shots.py  ->  outputs/film/shots/<id>/spec.json and outputs/film/timeline.json
Each shot lasts its narration plus a breath; the HTML overlay reads timeline.json and each shot's anchors.json.
"""
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FILM = REPO / "outputs" / "film"
durs = json.loads((FILM / "audio" / "durations.json").read_text(encoding="utf-8"))
PAD = {"i01_globe": 3.2, "i02_loop": 3.4, "i03_rules": 3.6, "s01_seoul": 6.08, "s02_dive": 3.2, "s03_walk": 3.6, "s04_sam": 3.6, "s05_people": 3.4, "s06_rings": 3.0,
       "s07_agent": 3.8, "s08_l05": 3.0, "s09_rank": 4.2, "s10_end": 4.5}
LEAD = 0.6  # narration starts this long into its shot


def cam(t, target, dist, elev, azim, lens=50):
    return {"t": t, "target": target, "dist": dist, "elev": elev, "azim": azim, "lens": lens}


def dur(sid):
    return round(LEAD + durs[sid] + PAD[sid], 2)


SITES = ["L05", "E17", "E28", "E21", "L21", "L19", "E25", "L06", "L02", "L01"]
_L19 = json.loads((FILM / "data" / "L19.json").read_text(encoding="utf-8"))
# label each setback band where it crosses the south side (x ~ 0)
RING_S = {r: [0, min(y for x, y in ring if abs(x) < 25), 0.3] for r, ring in _L19["setback"].items()}
SCORE = {x["site"]: x["score"] for x in json.loads((REPO / "web" / "public" / "data" / "sites.json").read_text(encoding="utf-8"))}
site_anchors = [{"name": s, "of": "site", "site": s, "z": 33} for s in SITES]
pt = lambda name, pid, z=2: {"name": name, "of": "point", "id": pid, "z": z}  # noqa: E731

shots = {
    "i01_globe": {"scene": "world", "hubs": {"t0": 0.8, "step": 0.11}, "arcs": {"t0": 3.2, "step": 0.09}, "spin": [55, -122],
                  "anchors": [{"name": "seoul", "of": "object", "obj": "Hub_Seoul", "dz": 12.5}],
                  "cam": [cam(0, [0, 0, 0], 720, 18, 0, 50), cam(dur("i01_globe"), [0, 0, 6], 600, 26, 0, 50)]},
    "i02_loop": {"scene": "forge", "grow": {"t0": 1.2, "per_ring": 1.15, "jitter": 0.5},
                 "anchors": [{"name": "seed", "xyz": [0, 0, 17]}, {"name": "arm", "xyz": [26.5, -9.5, 12]}],
                 "cam": [cam(0, [0, 0, 6], 62, 22, 215, 40), cam(4.5, [0, 0, 6], 95, 28, 222, 40),
                         cam(dur("i02_loop"), [10, 0, 0], 430, 46, 236, 40)]},
    "i03_rules": {"scene": "forge", "grow": {"t0": 1.2, "per_ring": 1.15, "jitter": 0.5}, "shift": 0,
                  "rule": {"t_line": 0, "t_retract": 0},
                  "anchors": [{"name": "line", "xyz": [140, -40, 0.5]}, {"name": "homes", "xyz": [190, 30, 8]}],
                  "cam": [cam(0, [10, 0, 0], 430, 46, 236, 40), cam(dur("i03_rules"), [118, 0, 0], 250, 40, 205, 40)]},
    "s01_seoul": {"scene": "seoul", "pins": {"t0": 1.6, "step": 0.22}, "anchors": site_anchors,
                  "cam": [cam(0, [0, 0, 0], 560, 62, 250, 45), cam(dur("s01_seoul"), [-30, 5, 0], 470, 55, 262, 45)]},
    "s02_dive": {"scene": "L19", "dc_glow": 0.55, "show_walk": False, "anchors": [{"name": "dc", "of": "dc_top", "dz": 6}],
                 "cam": [cam(0, [0, 0, 0], 1500, 78, 200, 50), cam(dur("s02_dive"), [0, -10, 0], 620, 50, 238, 50)]},
    "s03_walk": {"scene": "L19", "walk": {"t0": 0.8, "t1": 9.5},
                 "anchors": [{"name": "dc", "of": "dc_top", "dz": 6}, pt("a", "IMG_0317_f0010"), pt("b", "IMG_0327_f0016"),
                             pt("c", "IMG_0328_f0015"), pt("d", "IMG_0338_f0013")],
                 "cam": [cam(0, [0, -10, 0], 620, 50, 238), cam(dur("s03_walk"), [0, -10, 0], 560, 47, 262)]},
    "s04_sam": {"scene": "L19", "anchors": [pt("img", "IMG_0317_f0010", 8), {"name": "dc", "of": "dc_top", "dz": 0}],
                "cam": [cam(0, [40, 30, 0], 330, 42, 352, 45), cam(dur("s04_sam"), [42, 25, 0], 290, 38, 8, 45)]},
    "s05_people": {"scene": "L19", "people": True, "dof": 5.6,
                   "anchors": [pt("dcside", "IMG_0327_f0010", 3), pt("opp", "IMG_0328_f0024", 3)],
                   "people_scale": 1.0, "cam": [cam(0, [-60, -50, 0], 200, 84, 262, 40), cam(dur("s05_people"), [-38, -52, 0], 180, 80, 272, 40)]},
    "s06_rings": {"scene": "L19", "rings": {"t0": 1.2},
                  "anchors": [{"name": "dc", "of": "dc_top", "dz": 6}, {"name": "r61", "xyz": RING_S["61"]},
                              {"name": "r152", "xyz": RING_S["152"]}],
                  "cam": [cam(0, [0, -15, 0], 900, 64, 240, 40), cam(dur("s06_rings"), [0, -15, 0], 860, 62, 252, 40)]},
    "s07_agent": {"scene": "L19", "people": True, "anchors": [{"name": "dc", "of": "dc_top", "dz": 6}],
                  "cam": [cam(0, [0, -10, 20], 520, 42, 280), cam(dur("s07_agent"), [0, -10, 20], 520, 40, 318)]},
    "s08_l05": {"scene": "L05", "people": True, "walk": {"t0": 0.5, "t1": 4.0}, "dc_glow": 0.45,
                "anchors": [{"name": "dc", "of": "dc_top", "dz": 6}],
                "cam": [cam(0, [20, 10, 0], 520, 46, 215), cam(dur("s08_l05"), [20, 10, 0], 470, 42, 232)]},
    "s09_rank": {"scene": "seoul", "bars": {"t0": 1.0, "step": 0.18, "k": 1.1},
                 "anchors": [dict(a, z=round(SCORE[a["site"]] * 1.1 + 1.65 + 3, 1)) for a in site_anchors],
                 "cam": [cam(0, [-30, 5, 0], 470, 40, 262, 45), cam(dur("s09_rank"), [-30, 5, 0], 500, 36, 276, 45)]},
    "s10_end": {"scene": "seoul", "bars": {"t0": -5, "step": 0, "k": 1.1}, "anchors": [],
                "cam": [cam(0, [-30, 5, 0], 500, 36, 276, 45), cam(dur("s10_end"), [-30, 5, 0], 520, 34, 282, 45)]},
}

# i03 continues i02's world: same seed, story time shifted; the rule appears early in i03
shots["i03_rules"]["shift"] = dur("i02_loop")
shots["i03_rules"]["rule"] = {"t_line": dur("i02_loop") + 1.4, "t_retract": dur("i02_loop") + 3.4}
timeline, t = [], 0.0
for sid, spec in shots.items():
    spec["dur"] = dur(sid)
    spec["fps"] = 30
    d = FILM / "shots" / sid
    d.mkdir(parents=True, exist_ok=True)
    (d / "spec.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")
    timeline.append({"id": sid, "start": round(t, 2), "dur": spec["dur"], "voice_at": round(t + LEAD, 2), "voice_dur": durs[sid]})
    t += spec["dur"]
(FILM / "timeline.json").write_text(json.dumps({"total": round(t, 2), "shots": timeline}, indent=1), encoding="utf-8")
print(f"total {t:.1f}s", [(s["id"], s["dur"]) for s in timeline])
