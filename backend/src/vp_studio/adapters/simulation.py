"""Shared helper for simulated adapters: pretend to work for a while, reporting progress."""

import asyncio

from vp_studio.domain.enums import StageKey
from vp_studio.domain.pipeline import STAGE_BY_KEY
from vp_studio.ports.progress import ProgressCallback

_TICK_SECONDS = 0.4


class SimulationClock:
    """Turns nominal stage durations into real waits, scaled by ``speed``.

    ``speed`` 1.0 is the default demo pace, 2.0 is twice as fast, and 0 completes
    instantly (used by the tests).
    """

    def __init__(self, speed: float = 1.0) -> None:
        self._speed = speed

    async def work(self, stage: StageKey, on_progress: ProgressCallback, message: str) -> None:
        """Simulate the whole nominal duration of ``stage``."""
        await self.work_for(STAGE_BY_KEY[stage].simulated_seconds, on_progress, message)

    async def pause(self, stage: StageKey) -> None:
        """Wait for the nominal duration of ``stage`` without reporting progress."""
        if self._speed > 0:
            await asyncio.sleep(STAGE_BY_KEY[stage].simulated_seconds / self._speed)

    async def work_in_steps(
        self, seconds: float, steps: int, on_progress: ProgressCallback, message: str
    ) -> None:
        """Like ``work_for``, but with one report per step (at most ten a second)."""
        if self._speed <= 0:
            await on_progress(1.0, message)
            return
        duration = seconds / self._speed
        ticks = max(1, min(steps, round(duration * 10)))
        for tick in range(1, ticks + 1):
            await asyncio.sleep(duration / ticks)
            await on_progress(tick / ticks, message)

    async def work_for(self, seconds: float, on_progress: ProgressCallback, message: str) -> None:
        if self._speed <= 0:
            await on_progress(1.0, message)
            return
        ticks = max(1, round(seconds / _TICK_SECONDS))
        pause = seconds / ticks / self._speed
        for tick in range(1, ticks + 1):
            await asyncio.sleep(pause)
            await on_progress(tick / ticks, message)
