"""Port for DaVinci Resolve. A real adapter would wrap Resolve's scripting API."""

from collections.abc import Mapping
from typing import Protocol

from vp_studio.domain.enums import ClipStatus
from vp_studio.domain.models import Clip, LayerSet, OutputSpec, ResultClip, Timeline


class ResolveGateway(Protocol):
    description: str  # shown on the Pipeline screen
    simulated: bool

    async def get_timeline(self) -> Timeline: ...

    async def get_clip(self, clip_id: str) -> Clip:
        """Raises ``NotFoundError`` if the clip is not on the timeline."""
        ...

    async def set_clip_status(
        self, clip_id: str, status: ClipStatus, note: str | None = None
    ) -> Clip:
        """Update the clip's state (shown in Resolve as its clip colour)."""
        ...

    async def locate_layers(self, clip: Clip) -> LayerSet:
        """Resolve the clip to its raw plate, matte, Unreal take and camera track."""
        ...

    async def place_result(
        self, clip: Clip, output: OutputSpec, job_id: str, version: int
    ) -> ResultClip:
        """Import the delivered file and put it on V2 at the original's timecode."""
        ...

    async def set_clip_inputs(self, clip_id: str, changes: Mapping[str, object]) -> Clip:
        """Record what the user corrected or added for a shot, by ``Clip`` field name."""
        ...

    async def load_timeline(self, timeline: Timeline) -> Timeline:
        """Replace the timeline with one read from a shot folder.

        Raises ``InvalidStateError`` when the timeline belongs to a real Resolve.
        """
        ...

    async def remove_result(self, clip_id: str) -> None: ...

    async def reset(self) -> Timeline:
        """Restore the demo timeline to its initial state."""
        ...
