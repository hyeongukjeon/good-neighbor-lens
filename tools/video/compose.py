"""Assemble the demo video: scene clips + narration + burned-in subtitles.

python tools/video/compose.py  ->  outputs/video/good-neighbor-lens-demo.mp4 (+ .srt)
Needs: outputs/video/clips/<scene>.webm (record.mjs) and outputs/video/audio/<scene>.mp3/.srt (tts.py).
"""
import json
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).parent
V = HERE.parents[1] / "outputs" / "video"
LEAD = 0.45  # narration starts this long after the cut
FADE = 0.25


def run(*args: str, cwd: Path | None = None) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, cwd=cwd)


def dur(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def ts(sec: float) -> str:
    ms = round(sec * 1000)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def parse_srt(text: str):
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.strip().splitlines()
        if len(lines) < 3:
            continue
        a, b = lines[1].split(" --> ")
        to_s = lambda t: sum(float(x) * f for x, f in zip(t.replace(",", ".").split(":"), (3600, 60, 1)))
        yield to_s(a), to_s(b), " ".join(lines[2:])


def main() -> None:
    cfg = json.loads((HERE / "narration.json").read_text(encoding="utf-8"))
    tmp = V / "tmp"
    tmp.mkdir(exist_ok=True)
    parts, subs, t = [], [], 0.0
    for s in cfg["scenes"]:
        sid = s["id"]
        mp3 = V / "audio" / f"{sid}.mp3"
        need = LEAD + dur(mp3) + 0.6
        # normalise the clip to 30 fps h264 first (screencast webm has no duration header)
        raw = tmp / f"{sid}_v.mp4"
        run("-i", str(V / "clips" / f"{sid}.webm"), "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-crf", "16",
            "-preset", "medium", str(raw))
        L = max(dur(raw), need)
        out = tmp / f"{sid}.mp4"
        run("-i", str(raw), "-i", str(mp3),
            "-filter_complex",
            f"[0:v]tpad=stop_mode=clone:stop_duration={L:.2f},trim=duration={L:.2f},"
            f"fade=t=in:st=0:d={FADE},fade=t=out:st={L - FADE:.2f}:d={FADE}[v];"
            f"[1:a]adelay={int(LEAD * 1000)}|{int(LEAD * 1000)},apad,atrim=duration={L:.2f},aresample=48000[a]",
            "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-r", "30",
            "-c:a", "aac", "-b:a", "192k", "-ac", "2", str(out))
        for a, b, txt in parse_srt((V / "audio" / f"{sid}.srt").read_text(encoding="utf-8")):
            subs.append((t + LEAD + a, t + LEAD + b, txt))
        parts.append(out)
        print(sid, f"{t:.1f}s +{L:.1f}s")
        t += L

    srt = "\n".join(f"{i}\n{ts(a)} --> {ts(min(b, subs[i][0] if i < len(subs) else b))}\n{txt}\n"
                    for i, (a, b, txt) in enumerate(subs, 1))
    (V / "good-neighbor-lens-demo.srt").write_text(srt, encoding="utf-8")
    (tmp / "subs.srt").write_text(srt, encoding="utf-8")
    (tmp / "list.txt").write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    run("-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "joined.mp4", cwd=tmp)
    style = ("FontName=Inter,FontSize=15,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BackColour=&H99302E10,"
             "BorderStyle=4,Outline=0,Shadow=0,MarginV=26,Alignment=2")
    run("-i", "joined.mp4", "-vf", f"subtitles=subs.srt:force_style='{style}'", "-c:v", "libx264", "-crf", "18",
        "-preset", "medium", "-c:a", "copy", "-movflags", "+faststart", str(V / "good-neighbor-lens-demo.mp4"), cwd=tmp)
    print("total", f"{t:.1f}s", V / "good-neighbor-lens-demo.mp4")


main()
