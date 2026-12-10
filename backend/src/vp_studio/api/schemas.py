"""Request and response bodies that are not plain domain models."""

from pydantic import BaseModel, Field

from vp_studio.domain.enums import ReviewDecision
from vp_studio.domain.models import JobOptions


class MarkClipRequest(BaseModel):
    marked: bool


class KeyframeFrameRequest(BaseModel):
    """The frame of the shot to make the keyframe from, counted from 0."""

    frame_index: int = Field(ge=0)


class SubmitJobsRequest(JobOptions):
    """The panel's choices plus the shots they apply to."""

    clip_ids: list[str] = Field(min_length=1)


class TunePairRequest(BaseModel):
    ratio_stops: float | None = None
    materials_checked: bool | None = None


class ReviewRequest(BaseModel):
    decision: ReviewDecision
    reviewer: str = Field(default="Producer", min_length=1, max_length=80)
    note: str | None = Field(default=None, max_length=1000)


class RestoreRequest(BaseModel):
    restorer: str = Field(default="Producer", min_length=1, max_length=80)


class Integration(BaseModel):
    """One external system and whether it is real or simulated in this build."""

    name: str
    role: str
    adapter: str
    simulated: bool


class SystemInfo(BaseModel):
    app_name: str
    version: str
    simulation_speed: float
    step_by_step: bool  # a job waits for a person once its keyframe is made
    integrations: list[Integration]


class ErrorResponse(BaseModel):
    detail: str
