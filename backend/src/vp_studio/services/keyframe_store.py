"""Keeps the path-traced keyframes a user imports in the browser.

The app is not connected to Unreal, so it cannot path trace a frame itself. The user
gives one still per shot; the model then spreads its look over every frame.
"""

import re
import shutil
from collections.abc import AsyncIterator
from contextlib import suppress
from pathlib import Path

from vp_studio.adapters.package.probe import probe
from vp_studio.domain.errors import InvalidStateError
from vp_studio.domain.models import Clip
from vp_studio.domain.timecode import timecode_to_frames

ALLOWED_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp", ".exr", ".tif", ".tiff"})
WEB_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp"})
MAX_BYTES = 256 * 1024 * 1024
_ASPECT_TOLERANCE = 0.01
_TIMECODE = re.compile(r"(?<!\d)(\d{2})[-_.:](\d{2})[-_.:](\d{2})[-_.:](\d{2})(?!\d)")


def frame_from_name(filename: str, clip: Clip, fps: int) -> int | None:
    """The frame a file name points at, when it carries a timecode inside the shot.

    ``B_B001_0004_keyframe_09-21-12-15_pathtrace.png`` names 09:21:12:15. Such names carry
    the camera's timecode, so it is matched against the shot's own start timecode when it
    has one, and also against its place on the timeline.
    """
    starts = [clip.start_frame]
    if clip.source_timecode:
        with suppress(ValueError):  # an unreadable timecode leaves the timeline position
            starts.insert(0, timecode_to_frames(clip.source_timecode, fps))
    for hours, minutes, seconds, frames in _TIMECODE.findall(filename):
        absolute = (int(hours) * 3600 + int(minutes) * 60 + int(seconds)) * fps + int(frames)
        for start in starts:
            index = absolute - start
            if int(frames) < fps and 0 <= index < clip.frame_count:
                return index
    return None


class KeyframeStore:
    def __init__(self, root: Path) -> None:
        self._root = root / "keyframes"

    async def save(self, clip: Clip, filename: str, chunks: AsyncIterator[bytes]) -> Path:
        """Write the upload to disk and return where it is. Replaces an earlier one."""
        name = Path(filename).name  # never trust a path sent by a browser
        suffix = Path(name).suffix.lower()
        if suffix not in ALLOWED_SUFFIXES:
            allowed = ", ".join(sorted(s.lstrip(".").upper() for s in ALLOWED_SUFFIXES))
            raise InvalidStateError(f"A keyframe must be a still image ({allowed}).")

        folder = self._root / clip.id
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        target = folder / name
        written = 0
        try:
            with target.open("wb") as handle:
                async for chunk in chunks:
                    written += len(chunk)
                    if written > MAX_BYTES:
                        raise InvalidStateError(
                            f"The file is larger than {MAX_BYTES // (1024 * 1024)} MB."
                        )
                    handle.write(chunk)
            if written == 0:
                raise InvalidStateError("The file is empty.")
            self._check_shape(target, clip)
        except InvalidStateError:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return target

    def remove(self, clip_id: str) -> None:
        shutil.rmtree(self._root / clip_id, ignore_errors=True)

    def clear(self) -> None:
        shutil.rmtree(self._root, ignore_errors=True)

    def owns(self, path: str) -> bool:
        return Path(path).resolve().is_relative_to(self._root.resolve())

    @staticmethod
    def _check_shape(target: Path, clip: Clip) -> None:
        """A keyframe of another shape cannot be the same framing as the shot."""
        info = probe(target)  # None without ffprobe: then the shape is not checked
        shot = clip.resolution
        if info is None or not (shot.width and shot.height and info.width and info.height):
            return
        if abs(info.width / info.height - shot.width / shot.height) > _ASPECT_TOLERANCE:
            raise InvalidStateError(
                f"This picture is {info.width}x{info.height}. The shot is {shot}, "
                "so the keyframe must have the same shape."
            )
