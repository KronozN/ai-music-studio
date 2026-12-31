from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from ams_core.jobs import JobKind, JobStatus, StageStatus
from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import UtcDatetime


class JobCreate(BaseModel):
    kind: JobKind
    # The most this job may spend. There is no default, so it is always a deliberate choice.
    cost_cap_aud: Annotated[Decimal, Field(ge=0, le=1000, decimal_places=2)]


class JobDecision(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]


class JobStageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    stage: str
    attempt: int
    status: StageStatus
    error: str | None
    started_at: UtcDatetime
    finished_at: UtcDatetime | None


class JobStepRead(BaseModel):
    """One step of the job's pipeline, including steps that have not started."""

    name: str
    gate: bool  # a pause where a person decides
    status: Literal[
        "NOT_STARTED",
        "WAITING",
        "PROCESSING",
        "COMPLETED",
        "APPROVED",
        "REJECTED",
        "FAILED",
        "CANCELLED",
    ]
    attempts: int


class PlanTrackRead(BaseModel):
    id: UUID
    title: str
    artist: str | None
    duration_seconds: int | None
    rights_status: str  # when the plan was made
    is_new: bool


class PlanRemovedRead(BaseModel):
    id: UUID
    title: str


class PlaylistPlanRead(BaseModel):
    """A proposed track list. Approving the job replaces the playlist's tracks with it."""

    provider: str
    summary: str
    target_seconds: int
    known_seconds: int  # tracks without a recorded length count as zero
    tracks: list[PlanTrackRead]
    removed: list[PlanRemovedRead]


class JobDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    playlist_id: UUID
    kind: JobKind
    status: JobStatus
    cost_cap_aud: Decimal
    # Includes the highest possible cost of a paid call that is still running.
    cost_aud: Decimal
    error: str | None
    requested_by: str
    created_at: UtcDatetime
    updated_at: UtcDatetime
    finished_at: UtcDatetime | None
    steps: list[JobStepRead]
    stages: list[JobStageRead]
    plan: PlaylistPlanRead | None
