"""Runs a job one step at a time. Postgres holds all state, so any worker can continue any job,
and running the same job twice at once is harmless."""

import logging
import threading
from collections.abc import Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from ams_core.jobs import RUNNABLE, JobStatus, StageStatus, is_runnable_kind, next_step
from ams_db.jobs import completed_steps, lock_job, move
from ams_db.models import JobStage, ProductionJob
from sqlalchemy import exists, func, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from ams_worker.context import StepContext
from ams_worker.errors import PermanentStepError, StepError
from ams_worker.handlers import Handler

logger = logging.getLogger(__name__)

WORKER_LOST = "The worker stopped before this step finished."


@dataclass(frozen=True)
class Claim:
    stage_id: int
    kind: str
    step: str
    context: StepContext


class Runner:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        handlers: Mapping[tuple[str, str], Handler],
        *,
        lease_seconds: float,
        max_retries: int,
    ) -> None:
        self._sessions = sessions
        self._handlers = handlers
        self._lease = timedelta(seconds=lease_seconds)
        self._attempts_per_round = 1 + max_retries

    def run(self, job_id: UUID) -> None:
        """Run steps until the job finishes, pauses for a person, or a step fails."""
        while (claim := self._claim(job_id)) is not None:
            if not self._execute(claim):
                return  # the next sweep tries again

    def sweep(self) -> list[UUID]:
        """Release steps whose worker died, then list the jobs that need work."""
        with self._sessions.begin() as db:
            lost = db.scalars(
                update(JobStage)
                .where(
                    JobStage.status == StageStatus.PROCESSING.value,
                    JobStage.lease_expires_at < func.now(),
                )
                .values(status=StageStatus.FAILED.value, error=WORKER_LOST, finished_at=func.now())
                .returning(JobStage.job_id)
                .execution_options(synchronize_session=False)
            ).all()
            for job_id in lost:
                logger.warning("Job %s: a step was abandoned by its worker", job_id)
            running = exists().where(
                JobStage.job_id == ProductionJob.id,
                JobStage.status == StageStatus.PROCESSING.value,
            )
            return list(
                db.scalars(
                    select(ProductionJob.id)
                    .where(
                        ProductionJob.status.in_([s.value for s in RUNNABLE]),
                        or_(
                            ProductionJob.run_after.is_(None),
                            ProductionJob.run_after <= func.now(),
                        ),
                        ~running,
                    )
                    .order_by(ProductionJob.created_at)
                    .limit(100)
                )
            )

    def _claim(self, job_id: UUID) -> Claim | None:
        """Take the next step, or return None when there is nothing for a worker to do."""
        with self._sessions.begin() as db:
            job = lock_job(db, job_id)
            if job is None or job.status not in RUNNABLE:
                return None
            if any(s.status == StageStatus.PROCESSING.value for s in job.stages):
                return None  # another worker has it
            if job.run_after and job.run_after > db.scalar(select(func.now())):
                return None  # an older message; the sweep comes back when the wait is over
            if job.status != JobStatus.PROCESSING.value:
                move(job, JobStatus.PROCESSING, by_person=False)

            if not is_runnable_kind(job.kind):
                job.error = "This kind of job is not supported."
                move(job, JobStatus.FAILED, by_person=False)
                return None

            step = next_step(job.kind, completed_steps(job))
            if step is None:
                move(job, JobStatus.COMPLETED, by_person=False)
                return None
            if step.gate:
                move(job, JobStatus.PENDING_REVIEW, by_person=False)
                return None

            earlier = [s for s in job.stages if s.stage == step.name]
            if len(earlier) >= self._attempts_per_round * (job.retries + 1):
                job.error = earlier[-1].error
                move(job, JobStatus.FAILED, by_person=False)
                return None

            stage = JobStage(
                workspace_id=job.workspace_id,
                job_id=job.id,
                stage=step.name,
                attempt=len(earlier) + 1,
                lease_expires_at=func.now() + self._lease,
            )
            db.add(stage)
            db.flush()
            return Claim(
                stage_id=stage.id,
                kind=job.kind,
                step=step.name,
                context=StepContext(
                    sessions=self._sessions,
                    workspace_id=job.workspace_id,
                    job_id=job.id,
                    playlist_id=job.playlist_id,
                    stage_id=stage.id,
                    attempt=stage.attempt,
                ),
            )

    def _execute(self, claim: Claim) -> bool:
        logger.info(
            "Job %s: %s, attempt %s", claim.context.job_id, claim.step, claim.context.attempt
        )
        try:
            with self._keep_lease(claim.stage_id):
                output = self._handlers[claim.kind, claim.step](claim.context)
        except StepError as exc:  # written for the user, so it can be shown as it is
            logger.warning("Job %s: step %s: %s", claim.context.job_id, claim.step, exc)
            give_up = isinstance(exc, PermanentStepError)
            self._finish(
                claim,
                StageStatus.FAILED,
                error=str(exc),
                give_up=give_up,
                retry_after=exc.retry_after,
            )
            return False
        except Exception as exc:
            # The details stay in the log: they could contain a provider's private data.
            logger.exception("Job %s: step %s failed", claim.context.job_id, claim.step)
            error = f"The step failed ({type(exc).__name__})."
            self._finish(claim, StageStatus.FAILED, error=error)
            return False
        return self._finish(claim, StageStatus.COMPLETED, output=output)

    def _finish(
        self,
        claim: Claim,
        status: StageStatus,
        *,
        output: dict | None = None,
        error: str | None = None,
        give_up: bool = False,
        retry_after: float | None = None,
    ) -> bool:
        """Store the result. Returns False if this worker no longer owns the step."""
        with self._sessions.begin() as db:
            job = lock_job(db, claim.context.job_id)
            stage = db.get(JobStage, claim.stage_id, with_for_update=True, populate_existing=True)
            if job is None or stage is None or stage.status != StageStatus.PROCESSING.value:
                logger.warning("Job %s: discarded a late result", claim.context.job_id)
                return False
            cancelled = job.status == JobStatus.CANCELLED.value
            stage.status = (StageStatus.CANCELLED if cancelled else status).value
            stage.output = output
            stage.error = error
            stage.finished_at = func.now()
            if retry_after is not None:
                job.run_after = func.now() + timedelta(seconds=retry_after)
            if give_up and not cancelled:
                job.error = error
                move(job, JobStatus.FAILED, by_person=False)
            return not cancelled

    @contextmanager
    def _keep_lease(self, stage_id: int):
        """Renew the lease in the background for as long as the step runs."""
        stop = threading.Event()

        def renew() -> None:
            while not stop.wait(self._lease.total_seconds() / 3):
                try:
                    with self._sessions.begin() as db:
                        db.execute(
                            update(JobStage)
                            .where(
                                JobStage.id == stage_id,
                                JobStage.status == StageStatus.PROCESSING.value,
                            )
                            .values(lease_expires_at=func.now() + self._lease)
                            .execution_options(synchronize_session=False)
                        )
                except Exception:
                    logger.warning("Could not renew the lease on stage %s", stage_id, exc_info=True)

        thread = threading.Thread(target=renew, name=f"lease-{stage_id}", daemon=True)
        thread.start()
        try:
            yield
        finally:
            stop.set()
            thread.join(timeout=10)
