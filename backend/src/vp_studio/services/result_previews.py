"""Shows a job's own result in the viewer.

When the propagation model hands back a real file, web copies of it are made (the new
background, and the plate over it) and the shot is pointed at them, so "AI background"
and the viewer's result show what this job made.
"""

import asyncio
from pathlib import Path

from vp_studio.adapters.package.proxies import ProxyBuilder
from vp_studio.domain.models import Clip, OutputSpec
from vp_studio.ports.resolve_gateway import ResolveGateway
from vp_studio.services.notifier import Notifier


class ResultPreviews:
    def __init__(self, resolve: ResolveGateway, proxies: ProxyBuilder, notifier: Notifier) -> None:
        self._resolve = resolve
        self._proxies = proxies
        self._notifier = notifier

    async def show(self, clip: Clip, job_id: str, background: OutputSpec, fps: int) -> bool:
        """Point the shot's result views at this job's output. False when it is no real file."""
        path = Path(background.path)
        if not path.is_file():
            return False
        timeline = await self._resolve.get_timeline()
        made = await asyncio.to_thread(
            self._proxies.build_result, timeline.id, clip, job_id, path, fps
        )
        if made is None:
            return False
        videos, stills = made
        await self._resolve.set_clip_inputs(
            clip.id, {"videos": {**clip.videos, **videos}, "stills": {**clip.stills, **stills}}
        )
        self._notifier.timeline_updated(await self._resolve.get_timeline())
        return True
