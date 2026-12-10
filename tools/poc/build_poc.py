#!/usr/bin/env python3
"""Builds the proof-of-concept shot folder that VP Pipeline Studio opens.

It reads stage footage exactly as Whisper delivers it and writes one tidy folder per shot:

    Whisper's rushes (input)                       POC folder (output)
    <rushes>/CAM A/RAW/A001_12011318_C063.mov  ->  <shot>/plate/<shot>_plate.mov
    <rushes>/CAM A/MATTE/...-MATTE-A001_0004   ->  <shot>/matte/<shot>_matte.mov
    <rushes>/CAM A/BG/...-BG-A001_0004         ->  <shot>/lumen/<shot>_lumen.mov
    <rushes>/CAM A/COMP/...-COMP-A001_0004     ->  <shot>/comp/<shot>_comp_stage.mov
    <stills>/PT_stills_1080/<take>_PT.png      ->  <shot>/keyframe/..._pathtrace.png
    <stills>/Lumen_stills_1080/<take>_Lumen.png->  <shot>/keyframe/..._lumen.png
    one row of the technical appendix sheet    ->  <shot>/unreal/<shot>_unreal_render_info.json

The four rush layers of a take do not start on the same frame. The sheet gives, per layer,
the frame that carries the take's chosen timecode; every layer is cut around that frame, so
frame N of the plate, matte, background and stage comp show the same instant. Nothing is
re-timed, scaled or graded: frames are copied as they are.

Finished shots that already have a path-traced video (the model's target) are linked in
beside the stage takes with --finished, so one folder shows both: real stage takes up to
the model, and shots with a finished result.

Needs Python 3.10+, ffmpeg and ffprobe. No other packages.

    python tools/poc/build_poc.py \
        --rushes samples/rushes/Bekasi_e2e_20261201 \
        --sheet  ".../Bekasi_e2e_technical_appendix_04-12-2026.xlsx" \
        --stills ".../whisper-virtualproduction-12-04-2026" \
        --takes  A_CAM1_t4 A_CAM1_t5 B_CAM1_t2 \
        --finished samples/Bekasi_BPJS_2shots_20261130 \
        --out    samples/Whisper_POC_Bekasi
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

FPS = 25
FRAMES = 125  # five seconds, the length of the finished shots
KEYFRAME_INDEX = 62  # the chosen frame sits in the middle
LAYERS = {"plate": "RAW", "matte": "MATTE", "lumen": "BG", "comp": "COMP"}
_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


@dataclass
class Take:
    take_id: str  # A_CAM1_t4
    camera: str
    unreal_take: str
    frame: int  # the chosen frame, as a frame count of its timecode
    timecode: str
    hfov: str
    focal_mm: str
    shot_class: str
    lumen_map: str
    pt_map: str
    pt_wind_map: str
    clips: dict[
        str, tuple[str, int]
    ]  # RAW/MATTE/BG/COMP -> (path under rushes, frame index)
    notes: str


# ----------------------------------------------------------------------------- sheet


def read_takes(sheet: Path) -> dict[str, Take]:
    """Read the 'Takes' tab of Whisper's technical appendix, without extra packages."""
    with zipfile.ZipFile(sheet) as book:
        strings = [
            "".join(node.text or "" for node in item.iter(f"{_NS}t"))
            for item in ET.fromstring(book.read("xl/sharedStrings.xml"))
        ]
        names = [
            s.get("name")
            for s in ET.fromstring(book.read("xl/workbook.xml")).find(f"{_NS}sheets")
        ]
        index = next(
            i for i, name in enumerate(names, 1) if (name or "").lower() == "takes"
        )
        rows = []
        for row in ET.fromstring(book.read(f"xl/worksheets/sheet{index}.xml")).find(
            f"{_NS}sheetData"
        ):
            cells: dict[str, str] = {}
            for cell in row:
                value = cell.find(f"{_NS}v")
                if value is None or value.text is None:
                    continue
                column = "".join(ch for ch in cell.get("r", "") if ch.isalpha())
                cells[column] = (
                    strings[int(value.text)] if cell.get("t") == "s" else value.text
                )
            rows.append(cells)

    header = {title.strip(): column for column, title in rows[0].items()}

    def col(prefix: str) -> str:
        return next(
            column for title, column in header.items() if title.startswith(prefix)
        )

    takes: dict[str, Take] = {}
    for cells in rows[1:]:
        take_id = cells.get(col("Take id"), "").strip()
        if not take_id:
            continue
        takes[take_id] = Take(
            take_id=take_id,
            camera=cells.get(col("Cam"), ""),
            unreal_take=cells.get(col("UE take asset"), ""),
            frame=int(float(cells[col("Frame (start")])),
            timecode=cells.get(col("TC"), ""),
            hfov=cells.get(col("HFOV"), ""),
            focal_mm=cells.get(col("Focal"), ""),
            shot_class=cells.get(col("Class"), ""),
            lumen_map=cells.get(col("Lumen map"), ""),
            pt_map=cells.get(col("PT map"), ""),
            pt_wind_map=cells.get(col("PT wind map"), ""),
            clips={
                layer: (
                    cells[col(f"{layer} clip")],
                    int(float(cells[col(f"{layer} frame")])),
                )
                for layer in ("RAW", "MATTE", "BG", "COMP")
            },
            notes=cells.get(col("Notes"), "")
            if any(t.startswith("Notes") for t in header)
            else "",
        )
    return takes


# ------------------------------------------------------------------------- timecode


def frames_to_timecode(frames: int) -> str:
    seconds, ff = divmod(frames, FPS)
    minutes, ss = divmod(seconds, 60)
    hh, mm = divmod(minutes, 60)
    return f"{hh:02d}:{mm:02d}:{ss:02d}:{ff:02d}"


# --------------------------------------------------------------------------- ffmpeg


def frame_count(path: Path) -> int:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
         "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    return int(out.stdout.strip().split(",")[0])


def cut(source: Path, target: Path, first: int, frames: int, timecode: str) -> None:
    """Copy `frames` frames starting at frame `first`, untouched, with a start timecode."""
    target.parent.mkdir(parents=True, exist_ok=True)
    start = (
        first + 0.5
    ) / FPS  # half a frame in: lands on frame `first`, never the next
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{start:.4f}", "-i", str(source),
         "-frames:v", str(frames), "-map", "0:v:0", "-c", "copy", "-an",
         "-timecode", timecode, str(target)],
        check=True,
    )  # fmt: skip
    made = frame_count(target)
    if made != frames:
        raise SystemExit(
            f"{target.name}: expected {frames} frames, ffmpeg wrote {made}."
        )


def still(source: Path, target: Path, index: int) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{(index + 0.5) / FPS:.4f}",
         "-i", str(source), "-frames:v", "1", str(target)],
        check=True,
    )  # fmt: skip


def screen_colour(plate: Path, index: int) -> str:
    """ "blue" or "green": the stage screen behind the actors, from the frame's average colour."""
    out = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-ss", f"{(index + 0.5) / FPS:.4f}", "-i", str(plate),
         "-frames:v", "1", "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, check=True,
    )  # fmt: skip
    _red, green, blue = out.stdout[:3]
    return "blue" if blue > green else "green"


# ----------------------------------------------------------------------------- build


def build_take(take: Take, rushes: Path, stills: Path, out: Path) -> dict[str, object]:
    shot = out / take.take_id
    sources = {layer: rushes / path for layer, (path, _) in take.clips.items()}
    missing = [str(path) for path in sources.values() if not path.is_file()]
    if missing:
        raise SystemExit(
            f"{take.take_id}: rush files not found:\n  " + "\n  ".join(missing)
        )

    # The window every layer can give: KEYFRAME_INDEX frames before the chosen frame and
    # the rest after it, shortened if a clip is too short on either side.
    before = min(KEYFRAME_INDEX, *(index for _, index in take.clips.values()))
    after = min(
        FRAMES - KEYFRAME_INDEX,
        *(
            frame_count(sources[layer]) - index
            for layer, (_, index) in take.clips.items()
        ),
    )
    frames = before + after
    start_timecode = frames_to_timecode(take.frame - before)
    tc_label = take.timecode.replace(":", "-")

    for folder, layer in LAYERS.items():
        suffix = "comp_stage" if folder == "comp" else folder
        cut(
            sources[layer],
            shot / folder / f"{take.take_id}_{suffix}.mov",
            take.clips[layer][1] - before,
            frames,
            start_timecode,
        )

    keyframes = shot / "keyframe"
    keyframes.mkdir(parents=True, exist_ok=True)
    for old in keyframes.glob("*"):
        old.unlink()
    prefix = f"{take.take_id}_keyframe_{tc_label}"
    path_traced = stills / "PT_stills_1080" / f"{take.take_id}_PT.png"
    lumen_still = stills / "Lumen_stills_1080" / f"{take.take_id}_Lumen.png"
    if path_traced.is_file():
        shutil.copy2(path_traced, keyframes / f"{prefix}_pathtrace.png")
    if lumen_still.is_file():
        shutil.copy2(lumen_still, keyframes / f"{prefix}_lumen.png")
    still(
        shot / "plate" / f"{take.take_id}_plate.mov",
        keyframes / f"{prefix}_plate.png",
        before,
    )
    still(
        shot / "matte" / f"{take.take_id}_matte.mov",
        keyframes / f"{prefix}_matte.png",
        before,
    )

    info = {
        "shot": take.take_id,
        "screen": screen_colour(shot / "plate" / f"{take.take_id}_plate.mov", before),
        "take_sequence": take.unreal_take,
        "fps": FPS,
        "camera": {"name": take.camera, "hfov_deg": take.hfov, "focal_mm": take.focal_mm,
                   "class": take.shot_class,
            "recorded_in_take": True},
        "lumen": {"map": take.lumen_map, "source": "stage background recorded on the shoot"},
        "pathtrace": {"still_map": take.pt_map, "video_map": take.pt_wind_map,
                      "video": None, "keyframe_still": path_traced.is_file()},
        "delivered_range": {"frames": frames, "start_timecode": start_timecode,
                            "first_frame": take.frame - before},
        "keyframe": {"frame_index_in_videos": before, "timecode": take.timecode,
                     "frame": take.frame},
        "source_clips": {
            layer: {"file": path, "frame_of_keyframe": index, "first_frame_used": index - before}
            for layer, (path, index) in take.clips.items()
        },
        "notes": take.notes,
    }  # fmt: skip
    unreal = shot / "unreal"
    unreal.mkdir(parents=True, exist_ok=True)
    (unreal / f"{take.take_id}_unreal_render_info.json").write_text(
        json.dumps(info, indent=2) + "\n", encoding="utf-8"
    )
    return {
        "shot": take.take_id,
        "kind": "stage take",
        "frames": frames,
        "timecode": start_timecode,
        "keyframe_timecode": take.timecode,
        "path_traced_keyframe": path_traced.is_file(),
        "finished_background": False,
    }


def link_finished(folder: Path, out: Path) -> list[dict[str, object]]:
    """Link shots that already have a path-traced video into the POC folder."""
    entries: list[dict[str, object]] = []
    for shot in sorted(p for p in folder.iterdir() if (p / "plate").is_dir()):
        link = out / shot.name
        if link.is_symlink() or link.exists():
            if not link.is_symlink():
                raise SystemExit(f"{link} exists and is not a link; remove it first.")
            link.unlink()
        link.symlink_to(shot.resolve(), target_is_directory=True)
        entries.append({
            "shot": shot.name,
            "kind": "finished shot",
            "linked_from": str(shot.resolve()),
            "path_traced_keyframe": any((shot / "keyframe").glob("*_pathtrace.png")),
            "finished_background": any((shot / "pathtrace").glob("*.mov")),
        })  # fmt: skip
    return entries


_README = """# {name}

Proof-of-concept shots for VP Pipeline Studio. Built by `tools/poc/build_poc.py`; do not
edit by hand, run the tool again instead.

Open it in the app: **Open shot folder** and give this folder's path.

## What is in it

| Shot | Kind | Frames | Path-traced keyframe | Finished background |
|---|---|---|---|---|
{rows}

- **Stage take**: cut from Whisper's rushes of the stage test. Plate, matte, stage
  background and stage comp are the recorded files, frame-aligned by the take's timecode.
  It has a path-traced keyframe when Whisper delivered one. It has no finished background
  yet: that is what the model returns.
- **Finished shot**: a shot that also has the path-traced video of the same frames, shown
  as the result.

## One folder per shot

    <shot>/plate/      the filmed plate (camera original)
    <shot>/matte/      the stage matte
    <shot>/lumen/      the Lumen background of the same frames
    <shot>/comp/       the composite recorded on stage (reference only)
    <shot>/keyframe/   stills of one frame; "..._pathtrace.png" is the keyframe
    <shot>/pathtrace/  the finished background (finished shots only)
    <shot>/unreal/     take, maps, frame numbers and where every file came from
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--rushes", type=Path, required=True, help="folder holding 'CAM A', 'CAM B'"
    )
    parser.add_argument(
        "--sheet", type=Path, required=True, help="Whisper's technical appendix .xlsx"
    )
    parser.add_argument(
        "--stills",
        type=Path,
        required=True,
        help="folder holding PT_stills_1080 and Lumen_stills_1080",
    )
    parser.add_argument(
        "--takes", nargs="+", required=True, help="take ids, e.g. A_CAM1_t4"
    )
    parser.add_argument(
        "--finished", type=Path, help="folder of finished shots to link in"
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            return _fail(f"{tool} is not installed.")
    takes = read_takes(args.sheet)
    unknown = [take for take in args.takes if take not in takes]
    if unknown:
        return _fail(f"Not in the sheet's Takes tab: {', '.join(unknown)}")

    args.out.mkdir(parents=True, exist_ok=True)
    entries: list[dict[str, object]] = []
    if args.finished:
        entries += link_finished(args.finished, args.out)
    for take_id in args.takes:
        print(f"building {take_id} ...", flush=True)
        entries.append(build_take(takes[take_id], args.rushes, args.stills, args.out))

    manifest = {
        "name": args.out.name,
        "fps": FPS,
        "sheet": args.sheet.name,
        "shots": entries,
    }
    (args.out / "MANIFEST.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    rows = "\n".join(
        f"| {e['shot']} | {e['kind']} | {e.get('frames', FRAMES)} | "
        f"{'yes' if e['path_traced_keyframe'] else 'no'} | "
        f"{'yes' if e['finished_background'] else 'not yet'} |"
        for e in entries
    )
    (args.out / "README.md").write_text(
        _README.format(name=args.out.name, rows=rows), encoding="utf-8"
    )
    print(f"done: {len(entries)} shots in {args.out}")
    return 0


def _fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
