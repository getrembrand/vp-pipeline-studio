"""Port for everything rendered or composited outside the model (Unreal, compositor)."""

from typing import Protocol

from vp_studio.domain.models import Clip, Keyframe, LayerSet, OutputSpec, RenderSet
from vp_studio.ports.progress import ProgressCallback


class RenderGateway(Protocol):
    async def render_realtime(
        self, clip: Clip, layers: LayerSet, on_progress: ProgressCallback
    ) -> RenderSet:
        """Render the Lumen background plus depth and normals for every frame."""
        ...

    async def path_trace_keyframe(
        self, clip: Clip, layers: LayerSet, on_progress: ProgressCallback
    ) -> Keyframe:
        """Path trace one frame of the shot (low sample count + denoiser)."""
        ...

    async def recomposite(
        self, clip: Clip, layers: LayerSet, background: OutputSpec, on_progress: ProgressCallback
    ) -> OutputSpec:
        """Put the filmed foreground over the new background using the matte."""
        ...
