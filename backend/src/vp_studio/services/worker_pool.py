"""A fixed pool of (simulated) GPU workers. Jobs wait here until one is free."""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from vp_studio.domain.enums import WorkerStatus
from vp_studio.domain.models import Worker


class WorkerPool:
    def __init__(self, count: int, on_change: Callable[[], None] = lambda: None) -> None:
        self._workers = [
            Worker(id=f"worker_{index:02d}", name=f"gpu-node-{index:02d}", gpu="NVIDIA H100")
            for index in range(1, count + 1)
        ]
        self._idle: asyncio.Queue[Worker] = asyncio.Queue()
        for worker in self._workers:
            self._idle.put_nowait(worker)
        self._on_change = on_change

    def all(self) -> list[Worker]:
        return list(self._workers)

    @asynccontextmanager
    async def claim(self, job_id: str) -> AsyncIterator[Worker]:
        """Wait for a free worker, hold it for the duration of the block, then release it."""
        worker = await self._idle.get()
        worker.status, worker.job_id = WorkerStatus.BUSY, job_id
        self._on_change()
        try:
            yield worker
        finally:
            worker.status, worker.job_id = WorkerStatus.IDLE, None
            self._idle.put_nowait(worker)
            self._on_change()
