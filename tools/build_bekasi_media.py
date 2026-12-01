"""Cut the real Rumah Bekasi frames out of the project documents for the demo.

The demo shows real pictures instead of drawings for the Bekasi shots. They are not
rendered here: they are the stills that Rembrand and Whisper already put in their decks.
This script copies them out, crops burned-in captions, and writes web-size JPEGs to
``frontend/public/media/bekasi``. It also measures how much brighter each path-traced
still is than its Lumen still and prints the result for the seed data.

Run with a Python that has Pillow and python-pptx, plus the ``pdfimages`` tool:

    python tools/build_bekasi_media.py ../doc
"""

import json
import subprocess
import sys
import tempfile
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageStat
from pptx import Presentation

OUT = Path(__file__).resolve().parents[1] / "frontend" / "public" / "media" / "bekasi"
MAX_WIDTH = 1280

CLIP_DECK = (
    "Rembrand_ Path-Traced Realism for Virtual Production (Executive Summary) 11-07 "
    "Rembrand 12-Clip Comparison.pptx"
)
FEEDBACK_DECK = "Response_Feedback - 08-11 results and ground truth (10-11-2026).pptx"
ROUND_105 = "Round 105 - Path-traced frames for 12 Whisper shots (16 Nov 2026).pdf"
STATUS_1124 = "virtual-production-11-24-status-lumen-pathtrace.pdf"

# 12-clip deck: (shot folder, slide with the 9-method strip, slide with the four stills).
MODEL_SHOTS = [("shot38", 7, 8), ("shot42", 19, 20), ("shot45", 21, 22)]
STILL_NAMES = ["lumen", "keyframe_path_traced", "base_model", "keyframe_image_lora"]
STILL_BOX = (0, 0, 1280, 720)  # the caption bar sits below this
# Strip tiles are 384 px wide; these are the picture rows inside the 1920x564 strip.
TILE_WIDTH, ROW_1, ROW_2 = 384, (87, 303), (347, 563)
STRIP_TILES = {"result_path_traced": (3, ROW_1), "result_image_lora": (0, ROW_2)}

# Feedback deck: slide -> shot folder. Left half is the original comp, right half the result.
COMP_SLIDES = {15: "shot38", 16: "b001_0014", 17: "b001_0017"}
COMP_LABEL_HEIGHT = 44  # burned-in "Original comp" / "Result" label

# Round 105: page of comparison 1 and of comparison 2 for each shot.
ROUND_105_PAGES = {"shot38": (12, 25), "shot42": (13, 26), "shot45": (14, 27)}

# 24 Nov status deck: page -> take. Each page holds the Lumen still, then the path-traced one.
STATUS_PAGES = {
    9: "BPJS-UE-A002_03",
    10: "BPJS-UE-A002_16",
    11: "BPJS-UE-A002_25",
    12: "BPJS-UE-B002_20",
    13: "BPJS-UE-B002_22",
    14: "BPJS-UE-B002_23",
    15: "BPJS-UE-B002_09",
}


def save(image: Image.Image, folder: str, name: str) -> Path:
    target = OUT / folder / f"{name}.jpg"
    target.parent.mkdir(parents=True, exist_ok=True)
    image = image.convert("RGB")
    if image.width > MAX_WIDTH:
        image = image.resize((MAX_WIDTH, round(image.height * MAX_WIDTH / image.width)), Image.LANCZOS)
    image.save(target, quality=88)
    return target


def slide_pictures(deck: Path, slide_number: int) -> list[Image.Image]:
    """Pictures of one slide, top-to-bottom then left-to-right."""
    slide = Presentation(str(deck)).slides[slide_number - 1]
    shapes = [shape for shape in slide.shapes if shape.shape_type == 13]
    shapes.sort(key=lambda shape: (shape.top, shape.left))
    return [Image.open(BytesIO(shape.image.blob)) for shape in shapes]


def pdf_pictures(pdf: Path, page: int) -> list[Image.Image]:
    with tempfile.TemporaryDirectory() as work:
        subprocess.run(
            ["pdfimages", "-png", "-f", str(page), "-l", str(page), str(pdf), f"{work}/p"],
            check=True,
        )
        return [Image.open(path).copy() for path in sorted(Path(work).glob("p-*.png"))]


def crop_16_by_9(image: Image.Image) -> Image.Image:
    width = round(image.height * 16 / 9)
    left = (image.width - width) // 2
    return image.crop((left, 0, left + width, image.height))


_TO_LINEAR = [
    round(255 * (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4))
    for v in (level / 255 for level in range(256))
]


def luminance(path: Path) -> float:
    """Mean linear luminance of a still (Rec.709 weights)."""
    linear = Image.open(path).convert("RGB").point(_TO_LINEAR * 3)
    red, green, blue = ImageStat.Stat(linear).mean
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def brighter_percent(target: Path, base: Path) -> int:
    return round((luminance(target) / luminance(base) - 1) * 100)


def main(doc_dir: Path) -> None:
    measured: dict[str, int] = {}

    for folder, strip_slide, stills_slide in MODEL_SHOTS:
        for name, picture in zip(STILL_NAMES, slide_pictures(doc_dir / CLIP_DECK, stills_slide)):
            save(picture.crop(STILL_BOX), folder, name)
        strip = slide_pictures(doc_dir / CLIP_DECK, strip_slide)[0]
        for name, (column, (top, bottom)) in STRIP_TILES.items():
            left = column * TILE_WIDTH
            save(strip.crop((left, top, left + TILE_WIDTH, bottom)), folder, name)

    for slide_number, folder in COMP_SLIDES.items():
        both = slide_pictures(doc_dir / FEEDBACK_DECK, slide_number)[0]
        half = both.width // 2
        for name, left in (("comp_v1", 0), ("comp_v2", half)):
            picture = both.crop((left, COMP_LABEL_HEIGHT, left + half, both.height))
            save(crop_16_by_9(picture), folder, name)

    for folder, (first_page, second_page) in ROUND_105_PAGES.items():
        stage, _lumen_before, pathtrace_after = pdf_pictures(doc_dir / ROUND_105, first_page)
        lumen_before, pathtrace_before, _lumen_after, _ = pdf_pictures(doc_dir / ROUND_105, second_page)
        save(stage, folder, "stage")
        save(lumen_before, folder, "tuning_lumen")
        save(pathtrace_before, folder, "tuning_pathtrace_before")
        save(pathtrace_after, folder, "tuning_pathtrace_after")

    for page, take in STATUS_PAGES.items():
        lumen, pathtrace = pdf_pictures(doc_dir / STATUS_1124, page)
        lumen_path = save(lumen, f"takes/{take}", "lumen")
        pathtrace_path = save(pathtrace, f"takes/{take}", "pathtrace")
        measured[take] = brighter_percent(pathtrace_path, lumen_path)

    print(json.dumps(measured, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
