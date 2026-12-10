"""Describes the background video a model (or its placeholder) handed back."""

from pathlib import Path

from vp_studio.adapters.package.probe import probe
from vp_studio.domain.models import OutputSpec, Resolution
from vp_studio.domain.timecode import timecode_to_frames
from vp_studio.ports.model_client import PropagationRequest


def measured_output(path: str | None, request: PropagationRequest) -> OutputSpec | None:
    """Describe the file at ``path`` from what is measured on disk.

    Measured: frame count, resolution, codec, bit depth, colour tags and start timecode,
    so the delivery checks judge the real file. None when there is no file or it cannot
    be read from this machine.
    """
    if not path:
        return None
    info = probe(Path(path))
    if info is None:
        return None
    offset = 0
    if info.timecode and request.source_timecode:
        offset = timecode_to_frames(info.timecode, request.fps) - timecode_to_frames(
            request.source_timecode, request.fps
        )
    return OutputSpec(
        path=path,
        start_frame=request.start_frame + offset,
        frame_count=info.frame_count or request.frame_count,
        fps=request.fps,
        resolution=Resolution(width=info.width, height=info.height),
        colourspace=info.colourspace,
        codec=info.codec,
        bit_depth=info.bit_depth or request.bit_depth,
    )


def output_as_asked(path: str, request: PropagationRequest) -> OutputSpec:
    """Describe a file that cannot be measured as having the format that was asked for."""
    return OutputSpec(
        path=path,
        start_frame=request.start_frame,
        frame_count=request.frame_count,
        fps=request.fps,
        resolution=request.resolution,
        colourspace=request.colourspace,
        codec=request.codec,
        bit_depth=request.bit_depth,
    )
