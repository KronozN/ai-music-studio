"""Rules for production jobs. Pure logic shared by the API and the worker (ADR-0020)."""

from decimal import Decimal
from enum import StrEnum

from ams_core.permissions import Permission


class JobKind(StrEnum):
    PLAYLIST_PLAN = "PLAYLIST_PLAN"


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
