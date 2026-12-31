"""Spending checks around a paid call.

The highest possible cost is saved before the call and replaced by the real cost after it. If the
worker dies in between, the job still counts the money, so a retry can never overspend the cap.
"""

import logging
from decimal import Decimal

from ams_core.jobs import JobStatus, StageStatus, within_budget
from ams_core.planning import clean_text
from ams_db.jobs import lock_job
from ams_db.models import AgentRun, JobStage, ProductionJob
from sqlalchemy import inspect
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ams_worker.context import StepContext
from ams_worker.errors import AgentReply, PermanentStepError

logger = logging.getLogger(__name__)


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
        if highest_cost and not inspect(db.connection()).has_table(AgentRun.__tablename__):
            raise PermanentStepError("The database is out of date. Run: pnpm db:migrate")
        job, stage = lock_owned(db, ctx)
        spent = sum((s.cost_aud for s in job.stages), Decimal(0))
        if not within_budget(spent, highest_cost, job.cost_cap_aud):
            raise PermanentStepError(
                f"This step could pass the job's spending cap of A${job.cost_cap_aud:.2f}."
            )
        stage.cost_aud += highest_cost


def settle(
    ctx: StepContext,
    highest_cost: Decimal,
    real_cost: Decimal | None,
    reply: AgentReply | None = None,
) -> None:
    """Runs even if the job was cancelled meanwhile, because the money was still spent.

    An unknown cost counts as the highest one.
    """
    cost = highest_cost if real_cost is None else real_cost
    with ctx.sessions.begin() as db:
        stage = db.get(JobStage, ctx.stage_id, with_for_update=True, populate_existing=True)
        if stage is None:
            return
        stage.cost_aud += cost - highest_cost
        name, attempt = stage.stage, stage.attempt
    if reply is None:
        return
    # Saved on its own: a problem with the record must not lose the cost or a plan already paid for.
    try:
        with ctx.sessions.begin() as db:
            db.add(
                AgentRun(
                    workspace_id=ctx.workspace_id,
                    job_id=ctx.job_id,
                    stage=name,
                    attempt=attempt,
                    model=reply.model,
                    messages=reply.messages,
                    answer=None if reply.answer is None else clean_text(reply.answer),
                    input_tokens=reply.input_tokens,
                    output_tokens=reply.output_tokens,
                    cost_aud=cost,
                )
            )
    except SQLAlchemyError as exc:  # only the type: the details would hold the whole request
        logger.error("Job %s: the AI reply was not recorded (%s)", ctx.job_id, type(exc).__name__)
