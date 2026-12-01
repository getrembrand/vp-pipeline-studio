"""Persistence ports."""

from typing import Protocol

from vp_studio.domain.dataset import TrainingPair
from vp_studio.domain.models import Job


class JobRepository(Protocol):
    def add(self, job: Job) -> None: ...

    def get(self, job_id: str) -> Job:
        """Raises ``NotFoundError`` if no such job exists."""
        ...

    def list_all(self) -> list[Job]:
        """All jobs, newest first."""
        ...

    def list_for_clip(self, clip_id: str) -> list[Job]: ...

    def clear(self) -> None: ...


class TrainingPairRepository(Protocol):
    def get(self, pair_id: str) -> TrainingPair:
        """Raises ``NotFoundError`` if no such pair exists."""
        ...

    def list_all(self) -> list[TrainingPair]: ...

    def reset(self) -> None:
        """Restore the pairs the application started with."""
        ...
