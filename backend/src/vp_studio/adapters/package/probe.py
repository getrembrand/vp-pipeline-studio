"""Reads what a video file really contains, with ``ffprobe`` when it is installed."""

import json
import shutil
import subprocess
from pathlib import Path

from pydantic import BaseModel


class MediaInfo(BaseModel):
    width: int
    height: int
    frame_count: int | None
    codec: str
    bit_depth: int | None
    colourspace: str = "Untagged"  # from the file's colour tags; many files carry none
    timecode: str | None = None  # the file's start timecode, when it has one


def probe(path: Path) -> MediaInfo | None:
    """Describe the first video stream of ``path``. None if it cannot be read."""
    if shutil.which("ffprobe") is None or not path.is_file():
        return None
    command = [
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-of", "json", "-show_entries",
        "stream=width,height,nb_frames,codec_long_name,codec_name,bits_per_raw_sample,pix_fmt,"
        "color_primaries,color_transfer:stream_tags=timecode:format_tags=timecode",
        str(path),
    ]  # fmt: skip
    try:
        output = subprocess.run(command, capture_output=True, text=True, timeout=20, check=True)
        report = json.loads(output.stdout)
        (stream,) = report["streams"]
        tags = {**report.get("format", {}).get("tags", {}), **stream.get("tags", {})}
        return MediaInfo(
            width=stream["width"],
            height=stream["height"],
            frame_count=_integer(stream.get("nb_frames")),
            codec=stream.get("codec_long_name") or stream.get("codec_name") or "Unknown",
            bit_depth=_integer(stream.get("bits_per_raw_sample")) or _depth_of(stream),
            colourspace=_colourspace(stream),
            timecode=tags.get("timecode"),
        )
    except (subprocess.SubprocessError, ValueError, KeyError, OSError):
        return None


_COLOUR_NAMES = {
    ("bt709", "bt709"): "Rec.709",
    ("bt2020", "arib-std-b67"): "Rec.2100 HLG",
    ("bt2020", "smpte2084"): "Rec.2100 PQ",
}


def _colourspace(stream: dict[str, object]) -> str:
    primaries = str(stream.get("color_primaries") or "unknown")
    transfer = str(stream.get("color_transfer") or "unknown")
    if primaries == "unknown" and transfer == "unknown":
        return "Untagged"
    return _COLOUR_NAMES.get((primaries, transfer), f"{primaries} / {transfer}")


def _integer(value: object) -> int | None:
    return int(value) if str(value).isdigit() else None


def _depth_of(stream: dict[str, object]) -> int | None:
    """Bit depth from a pixel format name such as ``yuv422p10le``."""
    pixel_format = str(stream.get("pix_fmt") or "")
    if not pixel_format:
        return None
    for depth in (16, 12, 10):
        if f"p{depth}" in pixel_format:
            return depth
    return 8
