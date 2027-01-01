"""Rules for production jobs. Pure logic shared by the API and the worker (ADR-0020)."""

from collections.abc import Collection
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from ams_core.permissions import Permission


class JobKind(StrEnum):
    PLAYLIST_PLAN = "PLAYLIST_PLAN"  # proposes tracks; a person approves before they apply
    AUDIO_CHECK = "AUDIO_CHECK"  # measures one audio file; about a track, not a playlist
    RENDER_PREVIEW = "RENDER_PREVIEW"  # makes a small video; a person watches it and decides
    PIPELINE_CHECK = "PIPELINE_CHECK"  # no AI and no cost; proves the pipeline works


class JobStatus(StrEnum):
    """The lifecycle of a job. Separate from a track's rights status (ADR-0002)."""

    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    PENDING_REVIEW = "PENDING_REVIEW"  # paused until a person decides
    APPROVED = "APPROVED"  # decided, waiting for the worker to resume
    REJECTED = "REJECTED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class StageStatus(StrEnum):
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


_NEXT: dict[JobStatus, frozenset[JobStatus]] = {
    JobStatus.PENDING: frozenset({JobStatus.PROCESSING, JobStatus.CANCELLED}),
    JobStatus.PROCESSING: frozenset(
        {JobStatus.PENDING_REVIEW, JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED}
    ),
    JobStatus.PENDING_REVIEW: frozenset(
        {JobStatus.APPROVED, JobStatus.REJECTED, JobStatus.CANCELLED}
    ),
    JobStatus.APPROVED: frozenset({JobStatus.PROCESSING, JobStatus.CANCELLED}),
    JobStatus.FAILED: frozenset({JobStatus.PENDING}),  # a person asked for a retry
    JobStatus.REJECTED: frozenset(),
    JobStatus.COMPLETED: frozenset(),
    JobStatus.CANCELLED: frozenset(),
}

# Statuses where nothing is running and nobody is being waited for. FAILED can be retried.
FINISHED = frozenset(
    {JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.REJECTED, JobStatus.CANCELLED}
)

# Moves only a person may make. The worker must never decide its own review gate.
_PEOPLE_ONLY = frozenset(
    {
        (JobStatus.PENDING_REVIEW, JobStatus.APPROVED),
        (JobStatus.PENDING_REVIEW, JobStatus.REJECTED),
        (JobStatus.FAILED, JobStatus.PENDING),
    }
)

# Statuses the worker acts on. Anything else is finished or waiting for a person.
RUNNABLE = frozenset({JobStatus.PENDING, JobStatus.APPROVED, JobStatus.PROCESSING})


@dataclass(frozen=True)
class Step:
    name: str
    gate: bool = False  # a pause where a person approves or rejects


PIPELINES: dict[JobKind, tuple[Step, ...]] = {
    JobKind.PLAYLIST_PLAN: (Step("plan"), Step("review", gate=True), Step("apply")),
    JobKind.AUDIO_CHECK: (Step("check"),),
    JobKind.RENDER_PREVIEW: (Step("render"), Step("review", gate=True)),
    JobKind.PIPELINE_CHECK: (Step("prepare"), Step("review", gate=True), Step("finish")),
}


def is_runnable_kind(kind: str) -> bool:
    return kind in PIPELINES


def next_step(kind: str, completed: Collection[str]) -> Step | None:
    """The first step that has not completed, or None when the job is done."""
    return next((s for s in PIPELINES[JobKind(kind)] if s.name not in completed), None)


# What an agent may do inside the job's workspace, whatever role the requester holds.
# It never includes REVIEW_RIGHTS or PUBLISH: those decisions belong to people.
AGENT_PERMISSIONS: frozenset[Permission] = frozenset({Permission.READ, Permission.EDIT_CONTENT})


class InvalidTransition(ValueError):
    """The job cannot move between these statuses. The message is safe to show to the user."""


def check_transition(current: str, new: str, *, by_person: bool) -> JobStatus:
    """Return the new status, or raise. Unknown statuses are refused (fail closed)."""
    try:
        source, target = JobStatus(current), JobStatus(new)
    except ValueError as exc:
        raise InvalidTransition(f"Unknown job status: {current} to {new}.") from exc
    if target not in _NEXT[source]:
        raise InvalidTransition(f"A job cannot go from {source} to {target}.")
    if not by_person and (source, target) in _PEOPLE_ONLY:
        raise InvalidTransition(f"Only a person can move a job from {source} to {target}.")
    return target


def within_budget(spent: Decimal, next_cost: Decimal, cap: Decimal) -> bool:
    """Check before each paid call, using the highest amount that call could cost."""
    if spent < 0 or next_cost < 0:
        raise ValueError("costs cannot be negative")
    return spent + next_cost <= cap
