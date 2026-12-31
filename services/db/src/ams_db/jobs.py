"""Job changes that the API and the worker must make in exactly the same way."""

from uuid import UUID

from ams_core.jobs import FINISHED, JobStatus, StageStatus, check_transition
from sqlalchemy import select
from sqlalchemy.orm import Session

from ams_db.models.common import utc_now
from ams_db.models.job import ProductionJob


def lock_job(db: Session, job_id: UUID, workspace_id: UUID | None = None) -> ProductionJob | None:
    """Load the job and hold its row until the transaction ends. Always lock before changing it.

    The API must pass the caller's workspace_id. Only the worker, which serves every
    workspace, may leave it out.
    """
    stmt = select(ProductionJob).where(ProductionJob.id == job_id)
    if workspace_id is not None:
        stmt = stmt.where(ProductionJob.workspace_id == workspace_id)
    return db.scalar(stmt.with_for_update().execution_options(populate_existing=True))


def move(job: ProductionJob, new: JobStatus, *, by_person: bool) -> None:
    """Change the status, or raise InvalidTransition. Keeps finished_at in step with it."""
    target = check_transition(job.status, new, by_person=by_person)
    job.status = target.value
    job.finished_at = utc_now() if target in FINISHED else None


def completed_steps(job: ProductionJob) -> set[str]:
    return {s.stage for s in job.stages if s.status == StageStatus.COMPLETED.value}
