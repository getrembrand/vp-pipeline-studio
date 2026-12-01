"""Rough GPU time for one shot in the real pipeline.

The figures are the ones Rembrand reported (Nov 2026) and are not verified by Whisper.
The foreground relight and the recomposite are left out because no figure exists for them.
"""

from vp_studio.domain.enums import KeyframeSource

LUMEN_SECONDS_PER_FRAME = 0.1  # 1080p on one L4
PATH_TRACED_KEYFRAME_SECONDS = 6.0  # 200 samples + denoiser, one frame
PROPAGATION_SECONDS_PER_FOOTAGE_SECOND = 72.0  # about 6 min per 5 s shot, 720p, one H100


def estimate_gpu_seconds(frame_count: int, fps: int, keyframe_source: KeyframeSource) -> float:
    footage_seconds = frame_count / fps
    keyframe = PATH_TRACED_KEYFRAME_SECONDS if keyframe_source is KeyframeSource.PATH_TRACED else 0
    return (
        frame_count * LUMEN_SECONDS_PER_FRAME
        + keyframe
        + footage_seconds * PROPAGATION_SECONDS_PER_FOOTAGE_SECOND
    )
