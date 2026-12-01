"""Build a small sample shot folder, to try "Open shot folder" without real files.

It writes ``samples/demo_package`` in the layout the importer reads (see
``backend/src/vp_studio/adapters/package/loader.py``). The content is NOT a real delivery:

* Plates and comps are the test clips made by ``tools/build_test_clips.py``: one still from
  the project decks, held for the shot's length, with a frame counter.
* Mattes and camera tracks are text placeholders. They only prove a file is present.
* Two shots have a gap on purpose, so the pre-flight check has something to report:
  ``B_B001_0014`` has no matte, and ``B_B001_0017`` has no Unreal take in its metadata.

Run after ``tools/build_test_clips.py``. Needs only the standard library:

    python tools/build_sample_package.py
"""

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "frontend" / "public" / "media" / "bekasi"
OUT = ROOT / "samples" / "demo_package"
NIGHT_TAKES = "Bekasi_Exterior/Bekasi_House_EXT_Night"
PLACEHOLDER = "PLACEHOLDER. Not a real {what}. It only shows that a file is present.\n"

# shot name -> (media folder, has matte, Unreal take or None)
SHOTS = {
    "B_B001_0004": ("shot38", True, f"{NIGHT_TAKES}/B001_0004"),
    "B_B001_0014": ("b001_0014", False, f"{NIGHT_TAKES}/B001_0014"),
    "B_B001_0017": ("b001_0017", True, None),
}
PREVIEWS = {
    "04_lumen": ["lumen.jpg"],
    "05_keyframe": ["keyframe_path_traced.jpg", "keyframe_image_lora.jpg"],
    "06_model": ["result_path_traced.jpg", "result_image_lora.jpg"],
    "08_comp": ["comp_v1.jpg", "comp_v1.mp4", "comp_v2.jpg", "comp_v2.mp4"],
}


def build_shot(name: str, media: Path, has_matte: bool, take: str | None) -> None:
    shot = OUT / "shots" / name
    for folder in ("01_plate", "02_matte", "03_unreal", "07_pathtrace", *PREVIEWS):
        (shot / folder).mkdir(parents=True)

    shutil.copy(media / "comp_v1.mp4", shot / "01_plate" / f"{name}_plate.mp4")
    if has_matte:
        (shot / "02_matte" / f"{name}_matte.PLACEHOLDER.txt").write_text(
            PLACEHOLDER.format(what="matte"), encoding="utf-8"
        )
    (shot / "03_unreal" / f"{name}_camera_track.PLACEHOLDER.txt").write_text(
        PLACEHOLDER.format(what="camera track"), encoding="utf-8"
    )
    for folder, files in PREVIEWS.items():
        for file_name in files:
            if (media / file_name).is_file():
                shutil.copy(media / file_name, shot / folder / file_name)

    meta = {"set": "Rumah Bekasi (night)", "camera": "B", "colourspace": "Rec.709", "marked": True}
    if take:
        meta["unreal_take"] = take
    (shot / "09_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    for name, (media_folder, has_matte, take) in SHOTS.items():
        build_shot(name, MEDIA / media_folder, has_matte, take)

    manifest = {
        "name": "Sample shot folder - Rumah Bekasi (test clips)",
        "fps": 25,
        "start_timecode": "01:00:00:00",
        "shots": list(SHOTS),
        "unreal_takes": [f"{NIGHT_TAKES}/B001_{number}" for number in ("0004", "0014", "0017")],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (OUT / "README.txt").write_text(__doc__ or "", encoding="utf-8")
    size = sum(path.stat().st_size for path in OUT.rglob("*") if path.is_file())
    print(f"Wrote {OUT.relative_to(ROOT)} ({size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
