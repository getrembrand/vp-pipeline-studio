"""Small copies of pictures, for the browser.

A keyframe is a PNG of two to three megabytes at full size. On screen it is never shown
that large, so the browser is given a JPEG about a tenth of the weight. The model and the
pipeline keep using the file itself.
"""

import hashlib
import shutil
import subprocess
from pathlib import Path

from vp_studio.config import get_settings

WIDTH = 1280
_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}


def web_picture(source: Path, root: Path | None = None) -> Path:
    """A JPEG of ``source`` no wider than 1280 pixels, made once and kept.

    Returns ``source`` itself when no smaller copy can be made, so a picture is always shown.
    """
    if source.suffix.lower() not in _SUFFIXES or shutil.which("ffmpeg") is None:
        return source
    root = root or get_settings().proxy_dir / "pictures"
    # A changed file gets a new copy: its time of change is part of the name.
    stamp = f"{source.resolve()}:{source.stat().st_mtime_ns}"
    target = root / f"{hashlib.sha1(stamp.encode()).hexdigest()[:20]}.jpg"
    if target.is_file() and target.stat().st_size > 0:
        return target
    root.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part.jpg")
    command = [
        "ffmpeg", "-loglevel", "error", "-y", "-i", str(source),
        "-vf", f"scale='min({WIDTH},iw)':-2", "-frames:v", "1", "-q:v", "3", str(partial),
    ]  # fmt: skip
    try:
        subprocess.run(command, capture_output=True, timeout=60, check=True)
    except (subprocess.SubprocessError, OSError):
        partial.unlink(missing_ok=True)
        return source
    partial.replace(target)
    return target
