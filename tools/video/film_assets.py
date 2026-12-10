#!/usr/bin/env python3
"""Makes the clips the POC film's result scenes play. Run ON the POC machine, in the
backend's environment, after the shots have been run:

    backend/.venv/bin/python tools/video/film_assets.py <runs.json> <out folder>

For each shot it writes <shot>_before.mp4 (the plate over the Lumen background) and
<shot>_after.mp4 (the plate over the new background), both 1920x1080, composited the way
the app's viewer does it (same filters, at full size), and film_data.json with the
measured times read from the jobs. Nothing is typed in by hand.
"""

import json
import subprocess
import sys
from pathlib import Path

from vp_studio.adapters.package import proxies

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "samples" / "POC_Bekasi"
SIZE = "1920:1080"
ENCODE = ["-c:v", "libx264", "-preset", "slow", "-crf", "18", "-g", "5", "-bf", "0",
          "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart"]  # fmt: skip
WORDS = ["Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"]


def seconds(text: str | None) -> float:
    return float(str(text or "0").split()[0])


def composite(shot: str, background: Path, target: Path, blue: bool) -> None:
    plate = next((SAMPLES / shot / "plate").glob("*.mov"))
    matte = next((SAMPLES / shot / "matte").glob("*.mov"))
    recipe = proxies._COMP_FILTER_BLUE if blue else proxies._COMP_FILTER
    command = [
        "ffmpeg", "-loglevel", "error", "-y", "-i", str(plate), "-i", str(background),
        "-i", str(matte), "-filter_complex", recipe.replace(proxies._SIZE, SIZE),
        "-map", "[out]", *ENCODE, str(target),
    ]  # fmt: skip
    subprocess.run(command, check=True)


def main() -> int:
    runs, out = json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    shots = []
    for run in runs:
        shot = run["shot"]
        if run["status"] not in ("awaiting_review", "approved"):
            print(f"{shot}: left out, its job is {run['status']}")
            continue
        info = json.loads((SAMPLES / shot / "shot.json").read_text())
        lumen = next((SAMPLES / shot / "lumen").glob("*.mov"))
        # The job names the composite; the new background is beside it.
        new_background = Path(run["background"].replace("_comp.mov", "_bg.mov"))
        blue = info.get("screen") == "blue"
        composite(shot, lumen, out / f"{shot}_before.mp4", blue)
        composite(shot, new_background, out / f"{shot}_after.mp4", blue)
        shots.append({
            "name": shot,
            "label": "Rumah Bekasi · " + ("day" if "day" in str(info.get("set", "")).lower() else "night"),
            "frames": int(info.get("frames", 125)),
            "keyframe_seconds": seconds(run["keyframe"].get("Generation time")),
            "propagation_seconds": seconds(run["propagate"].get("Processing time")),
            "checks_passed": sum(1 for _label, passed in run["qc"] if passed),
            "checks": len(run["qc"]),
            "before": f"{shot}_before.mp4",
            "after": f"{shot}_after.mp4",
        })  # fmt: skip
        print(f"{shot}: done")
    data = {
        "shots": shots,
        "count_word": WORDS[len(shots)] if len(shots) < 10 else str(len(shots)),
    }
    (out / "film_data.json").write_text(json.dumps(data, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
