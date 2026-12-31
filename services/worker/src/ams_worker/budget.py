"""Spending checks around a paid call.

The highest possible cost is saved before the call and replaced by the real cost after it. If the
worker dies in between, the job still counts the money, so a retry can never overspend the cap.
"""

from decimal import Decimal

from ams_core.jobs import JobStatus, StageStatus, within_budget
from ams_db.jobs import lock_job
from ams_db.models import JobStage, ProductionJob
from sqlalchemy.orm import Session

from ams_worker.context import StepContext
from ams_worker.errors import PermanentStepError


def lock_owned(db: Session, ctx: StepContext) -> tuple[ProductionJob, JobStage]:
    """Lock the job and this step, or stop if the job was cancelled or the step was taken over."""
    job = lock_job(db, ctx.job_id)
    stage = db.get(JobStage, ctx.stage_id, with_for_update=True, populate_existing=True)
    if (
        job is None
        or stage is None
        or job.status != JobStatus.PROCESSING.value
        or stage.status != StageStatus.PROCESSING.value
    ):
        raise PermanentStepError("The job was stopped before this step finished.")
    return job, stage


def reserve(ctx: StepContext, highest_cost: Decimal) -> None:
    with ctx.sessions.begin() as db:
        job, stage = lock_owned(db, ctx)
        spent = sum((s.cost_aud for s in job.stages), Decimal(0))
        if not within_budget(spent, highest_cost, job.cost_cap_aud):
            raise PermanentStepError(
                f"This step could pass the job's spending cap of A${job.cost_cap_aud:.2f}."
            )
        stage.cost_aud += highest_cost


def settle(ctx: StepContext, highest_cost: Decimal, real_cost: Decimal) -> None:
    """Runs even if the job was cancelled meanwhile, because the money was still spent."""
    with ctx.sessions.begin() as db:
        stage = db.get(JobStage, ctx.stage_id, with_for_update=True, populate_existing=True)
        if stage is not None:
            stage.cost_aud += real_cost - highest_cost
