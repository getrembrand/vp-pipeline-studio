#!/usr/bin/env python3
"""Builds the minimal proof-of-concept folder: only what the pipeline and the demo use.

Per shot, six files and one small text file are kept. Everything else a full delivery
holds (depth, normals, camera track, on-set comp, stage reference, extra stills) is left
out, because neither model nor the composite reads it.

    <shot>/
      shot.json                         frame rate, length, which frame the keyframe shows
      plate/<shot>_plate.mov            the filmed foreground            -> the composite
      matte/<shot>_matte.mov            where the foreground is          -> the composite
      lumen/<shot>_lumen.mov            the original background video    -> both models
      keyframe/<..>_lumen.png           the original background frame    -> keyframe model
      keyframe/<..>_pathtrace.png       PLACEHOLDER OUTPUT of keyframe generation
      pathtrace/<shot>_pathtrace.mov    PLACEHOLDER OUTPUT of keyframe propagation

The two placeholder outputs are what the app hands back while the models are not connected.
Once they are, those two files are no longer needed.

Files are copied as they are: nothing is re-encoded, re-timed or scaled. Needs Python 3.10+.

    python tools/poc/build_minimal_poc.py \\
        --source samples/Bekasi_BPJS_2shots_20261130 \\
        --out samples/POC_Bekasi

Shots are added to --out if it already exists. To add shots that have no path-traced still
or video (they stop at the step whose output is missing), give --partial:

    python tools/poc/build_minimal_poc.py --partial \\
        --source samples/Whisper_POC_Bekasi \\
        --out samples/POC_Bekasi --shots A_CAM1_t4 A_CAM1_t5 B_CAM1_t2
"""

import argparse
import json
import shutil
from pathlib import Path

# (folder in the shot, ending of the file name) for every file that is kept.
KEPT = (
    ("plate", "_plate.mov"),
    ("matte", "_matte.mov"),
    ("lumen", "_lumen.mov"),
    ("keyframe", "_lumen.png"),
    ("keyframe", "_pathtrace.png"),
    ("pathtrace", "_pathtrace.mov"),
)
# The two placeholder outputs. With --partial a shot may lack them; it then stops at the
# step whose output is missing. The other four are always required.
PLACEHOLDER_OUTPUTS = {"_pathtrace.png": "keyframe generation", "_pathtrace.mov": "propagation"}


def find(folder: Path, ending: str) -> Path | None:
    matches = sorted(path for path in folder.glob("*") if path.name.endswith(ending))
    return matches[0] if matches else None


def shot_info(shot_dir: Path) -> dict[str, object]:
    """The few values the app needs, taken from the delivery's own render info file."""
    source = find(shot_dir / "unreal", "render_info.json")
    info = json.loads(source.read_text(encoding="utf-8")) if source else {}
    return {
        "shot": shot_dir.name,
        "fps": info.get("fps", 25),
        "frames": (info.get("delivered_range") or {}).get("frames"),
        "keyframe_frame": (info.get("keyframe") or {}).get("frame_index_in_videos", 0),
        "keyframe_timecode": (info.get("keyframe") or {}).get("timecode"),
        "set": str((info.get("lumen") or {}).get("map") or "").rsplit("/", 1)[-1],
        "screen": info.get("screen") or "green",
    }


def build(source: Path, out: Path, shots: list[str], partial: bool) -> None:
    names = shots or sorted(p.name for p in source.iterdir() if (p / "plate").is_dir())
    if not names:
        raise SystemExit(f"No shots found in {source}.")
    existing = [name for name in names if (out / name).exists()]
    if existing:
        raise SystemExit(f"Already in {out}: {', '.join(existing)}. Remove them first.")

    total = 0
    for name in names:
        shot_dir = source / name
        target = out / name
        files = [(folder, ending, find(shot_dir / folder, ending)) for folder, ending in KEPT]
        missing = [(folder, ending) for folder, ending, file in files if file is None]
        for folder, ending in missing:
            if not partial or ending not in PLACEHOLDER_OUTPUTS:
                raise SystemExit(
                    f"{name}: no {folder}/*{ending}. The shot cannot run end to end."
                    + (" Give --partial to include it anyway." if not partial else "")
                )
        for folder, _, file in files:
            if file is None:
                continue
            (target / folder).mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, target / folder / file.name)
            total += file.stat().st_size
        (target / "shot.json").write_text(
            json.dumps(shot_info(shot_dir), indent=2) + "\n", encoding="utf-8"
        )
        stops = [PLACEHOLDER_OUTPUTS[ending] for _, ending in missing]
        note = f" (stops at {stops[0]})" if stops else ""
        print(f"{name}: {len(files) - len(missing)} files + shot.json{note}")

    (out / "README.md").write_text(README.format(shots=shot_table(out)), encoding="utf-8")
    print(f"{out}: {len(names)} shots added, {total / 1_048_576:.0f} MB")


def shot_table(out: Path) -> str:
    """One line per shot in the folder, saying how far it can run."""
    lines = []
    for shot in sorted(p for p in out.iterdir() if (p / "plate").is_dir()):
        if find(shot / "keyframe", "_pathtrace.png") is None:
            reach = "Stops at keyframe generation: no path-traced still"
        elif find(shot / "pathtrace", "_pathtrace.mov") is None:
            reach = "Keyframe step only: no path-traced video to propagate"
        else:
            reach = "Runs end to end"
        lines.append(f"| `{shot.name}` | {reach} |")
    return "\n".join(lines)


README = """# POC folder

| Shot | How far it runs |
| --- | --- |
{shots}

Only what the pipeline and the demo use. Built by `tools/poc/build_minimal_poc.py`.

| File | What it is | Used by |
| --- | --- | --- |
| `plate/<shot>_plate.mov` | The filmed foreground | The composite |
| `matte/<shot>_matte.mov` | Where the foreground is | The composite |
| `lumen/<shot>_lumen.mov` | The original background video | Both models |
| `keyframe/<...>_lumen.png` | The original background at the keyframe's frame | Keyframe generation |
| `keyframe/<...>_pathtrace.png` | Path-traced still of that frame | Handed back as the keyframe model's output until the model is connected |
| `pathtrace/<shot>_pathtrace.mov` | Path-traced video of the shot | Handed back as the propagation model's output until the model is connected |
| `shot.json` | Frame rate, length, which frame the keyframe shows | Reading the shot |

Length and format are not given anywhere: the app reads them from the plate file.
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--source", type=Path, required=True, help="a full delivery folder")
    parser.add_argument("--out", type=Path, required=True, help="the folder to create")
    parser.add_argument("--shots", nargs="*", default=[], help="shot names; default: all")
    parser.add_argument(
        "--partial",
        action="store_true",
        help="also take shots that lack a path-traced still or video",
    )
    args = parser.parse_args()
    build(args.source, args.out, args.shots, args.partial)
