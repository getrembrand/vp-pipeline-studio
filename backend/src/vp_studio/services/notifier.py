"""Publishes state changes so every connected browser stays in sync."""

from collections.abc import Callable

from vp_studio.domain.models import Job, Timeline, Worker
from vp_studio.ports.event_bus import Event, EventBus, EventType


class Notifier:
    def __init__(self, events: EventBus, annotate: Callable[[Job], object] | None = None) -> None:
        """``annotate`` is applied to a job just before it is published."""
        self._events = events
        self._annotate = annotate

    def job_updated(self, job: Job) -> None:
        if self._annotate is not None:
            self._annotate(job)
        self._publish(EventType.JOB_UPDATED, job.model_dump(mode="json"))

    def timeline_updated(self, timeline: Timeline) -> None:
        self._publish(EventType.TIMELINE_UPDATED, timeline.model_dump(mode="json"))

    def workers_updated(self, workers: list[Worker]) -> None:
        payload = {"workers": [worker.model_dump(mode="json") for worker in workers]}
        self._publish(EventType.WORKERS_UPDATED, payload)

    def reset(self) -> None:
        self._publish(EventType.RESET, {})

    def _publish(self, event_type: EventType, payload: dict) -> None:
        self._events.publish(Event(type=event_type, payload=payload))
