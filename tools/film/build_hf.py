"""Assemble the HyperFrames project for the 3D film.

python tools/film/build_hf.py  ->  outputs/film/hf/ (index.html + assets/)
Copies the rendered shot clips, narration, fonts and the evidence image, and writes assets/data.js with the
timeline, per-frame anchors, captions and the numbers the panels show (all from the published data).
Then: cd outputs/film/hf && npx hyperframes check && npx hyperframes render
"""
import json
import re
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
FILM = REPO / "outputs" / "film"
PUB = REPO / "web" / "public" / "data"
HF = FILM / "hf"
A = HF / "assets"

PROMPTS = ["sidewalk", "building", "wall", "window", "glass curtain wall", "fence", "security gate", "shrub",
           "street tree", "bench", "air conditioner outdoor unit", "cooling tower", "generator", "person"]
# film palette for the mask: the blank wall is the story, so it takes the neon
MASK = {"building": (255, 78, 0, 150), "wall": (255, 78, 0, 150), "window": (70, 150, 255, 150),
        "glass curtain wall": (70, 150, 255, 150), "street tree": (40, 175, 95, 150), "shrub": (40, 175, 95, 150),
        "fence": (255, 200, 40, 150), "security gate": (255, 200, 40, 150), "person": (0, 210, 225, 170),
        "air conditioner outdoor unit": (230, 30, 70, 170), "cooling tower": (230, 30, 70, 170), "generator": (230, 30, 70, 170)}


def srt_cues(text, offset):
    out = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.strip().splitlines()
        if len(lines) < 3:
            continue
        a, b = lines[1].split(" --> ")
        sec = lambda t: sum(float(x) * f for x, f in zip(t.replace(",", ".").split(":"), (3600, 60, 1)))  # noqa: E731
        out.append([round(offset + sec(a), 2), round(offset + sec(b), 2), " ".join(lines[2:])])
    for i in range(len(out) - 1):
        out[i][1] = min(out[i][1], out[i + 1][0])
    return out


def main():
    A.mkdir(parents=True, exist_ok=True)
    (A / "audio").mkdir(exist_ok=True)
    (A / "fonts").mkdir(exist_ok=True)
    (A / "img").mkdir(exist_ok=True)
    tl = json.loads((FILM / "timeline.json").read_text(encoding="utf-8"))
    anchors, captions = {}, []
    for s in tl["shots"]:
        sid = s["id"]
        clip = FILM / "shots" / sid / "clip.mp4"
        if clip.exists():
            shutil.copy(clip, A / f"{sid}.mp4")
        an = FILM / "shots" / sid / "anchors.json"
        if an.exists():
            anchors[sid] = json.loads(an.read_text(encoding="utf-8"))
        shutil.copy(FILM / "audio" / f"{sid}.mp3", A / "audio" / f"{sid}.mp3")
        captions += srt_cues((FILM / "audio" / f"{sid}.srt").read_text(encoding="utf-8"), s["voice_at"])

    nm = REPO / "web" / "node_modules" / "@fontsource-variable"
    shutil.copy(nm / "inter" / "files" / "inter-latin-wght-normal.woff2", A / "fonts" / "inter.woff2")
    shutil.copy(nm / "jetbrains-mono" / "files" / "jetbrains-mono-latin-wght-normal.woff2", A / "fonts" / "mono.woff2")

    # evidence image (published, face-blurred) + a film-coloured mask from its label map
    for iid in ("IMG_0317_f0010", "IMG_0327_f0016", "IMG_0328_f0015", "IMG_0338_f0013", "IMG_0317_f0029"):
        src = PUB / "img" / "L19" / f"{iid}.jpg"
        if src.exists():
            shutil.copy(src, A / "img" / f"{iid}.jpg")
    lab = np.array(Image.open(PUB / "img" / "L19" / "IMG_0317_f0010_m.png"))
    rgba = np.zeros((*lab.shape[:2], 4), np.uint8)
    for i, name in enumerate(PROMPTS):
        if name in MASK:
            rgba[lab == i + 1] = MASK[name]
    Image.fromarray(rgba).save(A / "img" / "mask_f0010.png")

    b = json.loads((PUB / "briefs" / "L19.json").read_text(encoding="utf-8"))
    s19 = json.loads((PUB / "summary" / "L19.json").read_text(encoding="utf-8"))
    s05 = json.loads((PUB / "summary" / "L05.json").read_text(encoding="utf-8"))
    pts = json.loads((PUB / "points" / "L19.json").read_text(encoding="utf-8"))
    sites = json.loads((PUB / "sites.json").read_text(encoding="utf-8"))
    data = {
        "timeline": tl, "anchors": anchors, "captions": captions,
        "sites": [{k: x[k] for k in ("site", "area", "score", "rank")} for x in sites],
        "l19": {"photos": sum(p["kind"] == "photo" for p in pts), "frames": sum(p["kind"] == "frame" for p in pts),
                "walk_m": s19["public_life"]["all"]["walk_m"],
                "blank": s19["frontage"]["dc_frontage"]["blank_wall_ratio"], "window": s19["frontage"]["dc_frontage"]["window_ratio"],
                "ped_dc": s19["public_life"]["by_zone"]["dc_frontage"]["per_100m"], "ped_opp": s19["public_life"]["by_zone"]["opposite"]["per_100m"],
                "score": s19["good_neighbor_score"]},
        "l05": {"ped_dc": s05["public_life"]["by_zone"]["dc_frontage"]["per_100m"], "score": s05["good_neighbor_score"],
                "window": s05["frontage"]["dc_frontage"]["window_ratio"]},
        "checklist": [{"id": c["id"], "status": c["status"]} for c in b["checklist"]],
        "tools": [t["name"] for t in b["trace"] if t.get("type") == "tool"],
        "headline": b["brief"]["headline"],
        "recs": [{"id": iv["id"].split("-")[-1], "title": iv["title"], "impact": iv["impact"]} for iv in b["interventions"]],
    }
    (A / "data.js").write_text("window.FILM = " + json.dumps(data, ensure_ascii=False) + ";\n", encoding="utf-8")
    clips = []
    for i, s in enumerate(tl["shots"]):
        clips.append(f'  <video id="v_{s["id"]}" class="clip" data-start="{s["start"]}" data-duration="{s["dur"]}" data-track-index="0" '
                     f'src="assets/{s["id"]}.mp4" muted playsinline></video>')
        clips.append(f'  <audio id="a_{s["id"]}" data-start="{s["voice_at"]}" data-duration="{s["voice_dur"]}" data-track-index="2" '
                     f'data-volume="1" src="assets/audio/{s["id"]}.mp3"></audio>')
    bed = FILM / "audio" / "bed.mp3"  # soft synthesized pad (ffmpeg aevalsrc), under the voice
    if bed.exists():
        shutil.copy(bed, A / "audio" / "bed.mp3")
        clips.append(f'  <audio id="a_bed" data-start="0" data-duration="{tl["total"]}" data-track-index="3" data-volume="0.22" src="assets/audio/bed.mp3"></audio>')
    html = (Path(__file__).parent / "hf_index.html").read_text(encoding="utf-8")
    html = html.replace("__TOTAL__", str(tl["total"])).replace("<!--CLIPS-->", "\n".join(clips))
    (HF / "index.html").write_text(html, encoding="utf-8")
    (HF / "package.json").write_text(json.dumps({"name": "gnl-film", "private": True, "type": "module"}, indent=1), encoding="utf-8")
    (HF / "meta.json").write_text(json.dumps({"id": "gnl-film", "name": "Good Neighbor Lens film"}), encoding="utf-8")
    print("built", HF, "total", tl["total"], "s,", len(captions), "captions,", len(anchors), "anchor sets")


main()
