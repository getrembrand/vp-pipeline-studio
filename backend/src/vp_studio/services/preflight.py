"""Pre-flight: does a shot have everything the pipeline needs before it is sent?

Pure functions. ``exists`` says whether a path is a file, so tests need no disk.
"""

from collections.abc import Callable
from pathlib import Path

from vp_studio.domain.enums import InputStatus, TimelineSource
from vp_studio.domain.models import KEYFRAME_CHECK, Clip, ClipPreflight, InputCheck, Timeline
from vp_studio.domain.timecode import frames_to_timecode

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
        _named("unreal_take", "Unreal take", clip.unreal_take, on_disk),
        file_check("camera_track", "Camera track", clip.camera_track),
        _keyframe(clip, on_disk, exists),
        _frame_range(clip, timeline.fps),
        _format(clip),
    ]
    return ClipPreflight(clip_id=clip.id, clip_name=clip.name, checks=checks)


def _named(key: str, label: str, value: str, on_disk: bool) -> InputCheck:
    if not value:
        return InputCheck(
            key=key,
            label=label,
            status=InputStatus.MISSING,
            detail="No take is named for this shot",
        )
    # A name can be given, but nothing here can look inside the Unreal project.
    status = InputStatus.OK if on_disk else InputStatus.ASSUMED
    return InputCheck(key=key, label=label, status=status, detail=value)


def _keyframe(clip: Clip, on_disk: bool, exists: FileCheck) -> InputCheck:
    """The path-traced still the model spreads over the shot. It comes from the user:
    this app is not connected to Unreal, so it cannot render one itself."""
    label = "PT keyframe"

    def result(status: InputStatus, detail: str) -> InputCheck:
        return InputCheck(key=KEYFRAME_CHECK, label=label, status=status, detail=detail)

    path = clip.keyframe_path
    if not path:
        if on_disk:
            return result(InputStatus.MISSING, "No path-traced keyframe. Import one.")
        return result(InputStatus.ASSUMED, "None imported. The demo simulates the Unreal render.")
    if not exists(path):
        return result(InputStatus.MISSING, f"No file at {path}")
    if not 0 <= clip.keyframe_frame < max(clip.frame_count, 1):
        return result(
            InputStatus.MISSING,
            f"Frame {clip.keyframe_frame + 1} is outside the shot ({clip.frame_count} frames)",
        )
    name = Path(path).name
    return result(InputStatus.OK, f"{name}, frame {clip.keyframe_frame + 1} of {clip.frame_count}")


def _frame_range(clip: Clip, fps: int) -> InputCheck:
    if clip.frame_count <= 0:
        return InputCheck(
            key="frame_range",
            label="Frame range",
            status=InputStatus.MISSING,
            detail="The shot's length is not known",
        )
    start = frames_to_timecode(clip.start_frame, fps)
    end = frames_to_timecode(clip.end_frame, fps)
    return InputCheck(
        key="frame_range",
        label="Frame range",
        status=InputStatus.OK,
        detail=f"{start} to {end}, {clip.frame_count} frames",
    )


def _format(clip: Clip) -> InputCheck:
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
            label="Format",
            status=InputStatus.MISSING,
            detail=f"Not known: {', '.join(unknown)}",
        )
    return InputCheck(
        key="format",
        label="Format",
        status=InputStatus.OK,
        detail=f"{clip.resolution}, {clip.codec}, {clip.bit_depth}-bit, {clip.colourspace}",
    )
