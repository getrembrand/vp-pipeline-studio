"""Delivery checks: a result may only replace a shot if it lines up with it exactly.

Pure functions, no I/O, so they are trivially testable.
"""

from vp_studio.domain.models import Clip, OutputSpec, QcCheck
from vp_studio.domain.timecode import frames_to_timecode


def run_delivery_checks(clip: Clip, output: OutputSpec, fps: int) -> list[QcCheck]:
    """Compare a delivered clip against the original it is meant to sit above."""
    return [
        _check("frame_count", "Frame count", clip.frame_count, output.frame_count),
        _check(
            "start_timecode",
            "Start timecode",
            frames_to_timecode(clip.start_frame, fps),
            frames_to_timecode(output.start_frame, output.fps),
        ),
        _check("frame_rate", "Frame rate", f"{fps} fps", f"{output.fps} fps"),
        _check("resolution", "Resolution", str(clip.resolution), str(output.resolution)),
        _check("colourspace", "Colourspace", clip.colourspace, output.colourspace),
        _check("codec", "Codec", clip.codec, output.codec),
        _check("bit_depth", "Bit depth", f"{clip.bit_depth}-bit", f"{output.bit_depth}-bit"),
    ]


def all_passed(checks: list[QcCheck]) -> bool:
    return all(check.passed for check in checks)


def describe_failures(checks: list[QcCheck]) -> str:
    failures = [
        f"{check.label}: expected {check.expected}, got {check.actual}"
        for check in checks
        if not check.passed
    ]
    return "; ".join(failures)


def _check(key: str, label: str, expected: object, actual: object) -> QcCheck:
    return QcCheck(
        key=key,
        label=label,
        expected=str(expected),
        actual=str(actual),
        passed=expected == actual,
    )
