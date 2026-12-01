"""In-memory job store. State is lost on restart, which is fine for a simulator."""

from vp_studio.domain.errors import NotFoundError
from vp_studio.domain.models import Job


class InMemoryJobRepository:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}

    def add(self, job: Job) -> None:
        self._jobs[job.id] = job

    def get(self, job_id: str) -> Job:
        try:
            return self._jobs[job_id]
        except KeyError:
            raise NotFoundError(f"Job '{job_id}' does not exist.") from None

    def list_all(self) -> list[Job]:
        return sorted(self._jobs.values(), key=lambda job: job.created_at, reverse=True)

    def list_for_clip(self, clip_id: str) -> list[Job]:
        return [job for job in self.list_all() if job.clip_id == clip_id]

    def clear(self) -> None:
        self._jobs.clear()
