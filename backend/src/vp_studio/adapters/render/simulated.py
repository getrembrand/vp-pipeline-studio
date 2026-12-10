"""Stand-in for Unreal Engine rendering and the compositor."""

from vp_studio.adapters.simulation import SimulationClock
from vp_studio.domain.enums import KeyframeSource, StageKey
from vp_studio.domain.models import Clip, Keyframe, LayerSet, OutputSpec, RenderSet
from vp_studio.ports.progress import ProgressCallback

_RENDER_ROOT = "/mnt/nas/pipeline/renders"


class SimulatedRenderGateway:
    def __init__(self, clock: SimulationClock) -> None:
        self._clock = clock

    async def render_realtime(
        self, clip: Clip, layers: LayerSet, on_progress: ProgressCallback
    ) -> RenderSet:
        await self._clock.work(
            StageKey.RENDER_LUMEN, on_progress, f"Rendering take {layers.unreal_take}"
        )
        base = f"{_RENDER_ROOT}/{clip.name}"
        # A shot folder that already holds the renders hands those files on.
        # A real shot without depth or normals says so, instead of naming files that
        # do not exist.
        absent = "not in the shot folder" if clip.real_footage else None
        return RenderSet(
            lumen=clip.lumen_path or f"{base}/lumen.mov",
            depth=clip.depth_path or absent or f"{base}/depth.exr",
            normals=clip.normals_path or absent or f"{base}/normals.exr",
            frame_count=clip.frame_count,
        )

    async def path_trace_keyframe(
        self, clip: Clip, layers: LayerSet, on_progress: ProgressCallback
    ) -> Keyframe:
        await self._clock.work(
            StageKey.KEYFRAME, on_progress, "Path tracing frame 0 at 200 samples, then denoising"
        )
        return Keyframe(
            path=f"{_RENDER_ROOT}/{clip.name}/keyframe_pt.exr",
            frame_index=0,
            source=KeyframeSource.PATH_TRACED,
        )

    async def recomposite(
        self, clip: Clip, layers: LayerSet, background: OutputSpec, on_progress: ProgressCallback
    ) -> OutputSpec:
        await self._clock.work(
            StageKey.RECOMPOSITE, on_progress, "Compositing foreground over the new background"
        )
        return background.model_copy(
            update={"path": background.path.replace("_bg.mov", "_comp.mov")}
        )
