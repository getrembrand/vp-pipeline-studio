"""Pre-flight: does a shot have everything the pipeline needs before it is sent?

Needed: what the two models and the compositing use. That is the plate and the matte (the
composite), the original background video (both models), and the plate's length and format.
Those two are not files to give: they are read from the plate file itself.
Optional: the Unreal take and the camera track, which neither model nor the composite
reads, and the user's own path-traced still.

Pure functions. ``exists`` says whether a path is a file, so tests need no disk.
"""

from collections.abc import Callable
from pathlib import Path

from vp_studio.domain.enums import InputStatus, TimelineSource
from vp_studio.domain.models import KEYFRAME_CHECK, Clip, ClipPreflight, InputCheck, Timeline
from vp_studio.domain.timecode import frames_to_timecode
from vp_studio.ports.model_client import KEYFRAME_MODEL_NAME

FileCheck = Callable[[str], bool]
_UNKNOWN = "Unknown"


def is_file(path: str) -> bool:
    return bool(path) and Path(path).is_file()


def check_timeline(timeline: Timeline, exists: FileCheck = is_file) -> list[ClipPreflight]:
    return [check_clip(timeline, clip, exists) for clip in timeline.clips]


def check_clip(timeline: Timeline, clip: Clip, exists: FileCheck = is_file) -> ClipPreflight:
    # The demo timeline names files that were never on this machine, so nothing is checked.
    on_disk = timeline.source is not TimelineSource.SEED

    def file_check(key: str, label: str, path: str) -> InputCheck:
        if not on_disk:
            return InputCheck(key=key, label=label, status=InputStatus.ASSUMED, detail=path)
        found = exists(path)
        return InputCheck(
            key=key,
            label=label,
            status=InputStatus.OK if found else InputStatus.MISSING,
            detail=path if found else f"No file at {path}",
        )

    checks = [
        file_check("plate", "Plate", clip.source_path),
        file_check("matte", "Matte", clip.matte),
        _background(clip, on_disk, exists),
        _keyframe(clip, on_disk, exists),
        _named("unreal_take", "Unreal take", clip.unreal_take, on_disk),
        _camera(clip, on_disk, exists),
        _frame_range(clip, timeline.fps),
        _format(clip),
    ]
    return ClipPreflight(clip_id=clip.id, clip_name=clip.name, checks=checks)


_NOT_USED = "Not used by the models or the composite."


def _background(clip: Clip, on_disk: bool, exists: FileCheck) -> InputCheck:
    """The original background video: what both models are given."""

    def result(status: InputStatus, detail: str) -> InputCheck:
        return InputCheck(key="background", label="Background video", status=status, detail=detail)

    if not on_disk:
        return result(InputStatus.ASSUMED, clip.lumen_path or "The shot's background render")
    if not clip.lumen_path:
        return result(InputStatus.MISSING, "No background video is given for this shot")
    if not exists(clip.lumen_path):
        return result(InputStatus.MISSING, f"No file at {clip.lumen_path}")
    return result(InputStatus.OK, clip.lumen_path)


def _camera(clip: Clip, on_disk: bool, exists: FileCheck) -> InputCheck:
    """Optional: neither model nor the composite reads the camera track."""

    def result(status: InputStatus, detail: str) -> InputCheck:
        return InputCheck(key="camera_track", label="Camera track", status=status, detail=detail)

    if clip.camera_in_take and clip.unreal_take:
        return result(InputStatus.OK, f"Recorded inside the Unreal take {clip.unreal_take}")
    path = clip.camera_track
    if not on_disk:
        return result(InputStatus.ASSUMED, path)
    if exists(path):
        return result(InputStatus.OK, path)
    return result(InputStatus.OPTIONAL, f"None given. {_NOT_USED}")


def _named(key: str, label: str, value: str, on_disk: bool) -> InputCheck:
    """Optional: neither model nor the composite reads the Unreal take."""
    if not value:
        return InputCheck(
            key=key,
            label=label,
            status=InputStatus.OPTIONAL if on_disk else InputStatus.ASSUMED,
            detail=f"None named. {_NOT_USED}",
        )
    # A name can be given, but nothing here can look inside the Unreal project.
    status = InputStatus.OK if on_disk else InputStatus.ASSUMED
    return InputCheck(key=key, label=label, status=status, detail=value)


def _keyframe(clip: Clip, on_disk: bool, exists: FileCheck) -> InputCheck:
    """The user's own path-traced still. It is optional: without one, TraceLift makes the
    keyframe from the Lumen render when the shot is sent."""
    label = "PT keyframe"

    def result(status: InputStatus, detail: str) -> InputCheck:
        return InputCheck(key=KEYFRAME_CHECK, label=label, status=status, detail=detail)

    path = clip.keyframe_path
    if not path:
        if on_disk:
            return result(InputStatus.OPTIONAL, f"None given. {KEYFRAME_MODEL_NAME} makes it.")
        return result(InputStatus.ASSUMED, f"None given. {KEYFRAME_MODEL_NAME} makes it.")
    if not exists(path):
        return result(InputStatus.OPTIONAL, f"No file at {path}")
    if not 0 <= clip.keyframe_frame < max(clip.frame_count, 1):
        return result(
            InputStatus.OPTIONAL,
            f"Frame {clip.keyframe_frame} is outside the shot (frames 0 to {clip.frame_count - 1})",
        )
    name = Path(path).name
    return result(
        InputStatus.OK, f"{name}, frame {clip.keyframe_frame} (0 to {clip.frame_count - 1})"
    )


def _frame_range(clip: Clip, fps: int) -> InputCheck:
    """How long the plate is. Read from the plate file; the user gives nothing for it."""
    if clip.frame_count <= 0:
        return InputCheck(
            key="frame_range",
            label="Length (from plate)",
            status=InputStatus.MISSING,
            detail="Could not be read from the plate file",
        )
    start = frames_to_timecode(clip.start_frame, fps)
    end = frames_to_timecode(clip.end_frame, fps)
    return InputCheck(
        key="frame_range",
        label="Length (from plate)",
        status=InputStatus.OK,
        detail=f"{clip.frame_count} frames, {start} to {end}",
    )


def _format(clip: Clip) -> InputCheck:
    """The plate's resolution, codec, bit depth and colourspace, read from the plate file."""
    unknown = [
        name
        for name, known in (
            ("resolution", clip.resolution.width > 0 and clip.resolution.height > 0),
            ("colourspace", clip.colourspace not in ("", _UNKNOWN)),
            ("codec", clip.codec not in ("", _UNKNOWN)),
            ("bit depth", clip.bit_depth > 0),
        )
        if not known
    ]
    if unknown:
        return InputCheck(
            key="format",
            label="Format (from plate)",
            status=InputStatus.MISSING,
            detail=f"Could not be read from the plate file: {', '.join(unknown)}",
        )
    return InputCheck(
        key="format",
        label="Format (from plate)",
        status=InputStatus.OK,
        detail=(f"{clip.resolution}, {clip.codec}, {clip.bit_depth}-bit, {clip.colourspace}"),
    )
