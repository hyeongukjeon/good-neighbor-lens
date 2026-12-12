"""Narration audio + subtitles for the demo video (edge-tts neural voice).

python tools/video/tts.py  ->  outputs/video/audio/<scene>.mp3, <scene>.srt, durations.json
Only the narration text in narration.json is sent to the TTS service.
"""
import asyncio
import json
import subprocess
from pathlib import Path

import edge_tts

HERE = Path(__file__).parent
OUT = HERE.parents[1] / "outputs" / "video" / "audio"


def duration(p: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
        capture_output=True, text=True, check=True,
    )
    return float(r.stdout.strip())


async def main() -> None:
    cfg = json.loads((HERE / "narration.json").read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    durs = {}
    for s in cfg["scenes"]:
        mp3, srt = OUT / f"{s['id']}.mp3", OUT / f"{s['id']}.srt"
        comm = edge_tts.Communicate(s["text"], cfg["voice"], rate=cfg["rate"])
        sub = edge_tts.SubMaker()
        with mp3.open("wb") as f:
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    f.write(chunk["data"])
                elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                    sub.feed(chunk)
        srt.write_text(sub.get_srt(), encoding="utf-8")
        durs[s["id"]] = round(duration(mp3), 2)
        print(s["id"], durs[s["id"]])
    (OUT / "durations.json").write_text(json.dumps(durs, indent=1), encoding="utf-8")
    print("total", round(sum(durs.values()), 1))


asyncio.run(main())
