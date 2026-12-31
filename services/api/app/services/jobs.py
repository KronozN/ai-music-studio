"""Creating and steering jobs. The worker finds saved jobs by itself (ADR-0022), so nothing
here talks to the queue."""

from decimal import Decimal
from uuid import UUID

from ams_core.jobs import (
    PIPELINES,
    InvalidTransition,
    JobKind,
    JobStatus,
    StageStatus,
    is_runnable_kind,
    next_step,
)
from ams_db.jobs import completed_steps, lock_job, move
from ams_db.models import JobStage, Playlist, ProductionJob
from ams_db.models.common import utc_now
from ams_db.planning import NEEDS_LENGTHS, titles_without_length
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import AuthUser
from app.repositories import jobs as repo
from app.schemas import (
    JobCreate,
    JobDetail,
    JobStageRead,
    JobStepRead,
    PlaylistPlanRead,
    RenderedVideoRead,
)
from app.services.errors import Conflict


def _step_status(job: ProductionJob, gate: bool, last: JobStage | None) -> str:
    if last is None:
        waiting = gate and job.status == JobStatus.PENDING_REVIEW.value
        return "WAITING" if waiting else "NOT_STARTED"
    if gate:
        return (last.output or {}).get("decision", last.status)
    return last.status


def _plan(job: ProductionJob) -> PlaylistPlanRead | None:
    for stage in job.stages:
        if stage.stage == "plan" and stage.status == StageStatus.COMPLETED.value:
            return PlaylistPlanRead.model_validate(stage.output)
    return None


def _render(job: ProductionJob) -> RenderedVideoRead | None:
    for stage in job.stages:
        if stage.stage == "render" and stage.status == StageStatus.COMPLETED.value:
            return RenderedVideoRead.model_validate(stage.output)
    return None


def detail(job: ProductionJob) -> JobDetail:
    """The job as the web app shows it. The pipeline comes from ams_core, never from the client."""
    steps = []
    for step in PIPELINES.get(job.kind, ()):
        rows = [s for s in job.stages if s.stage == step.name]
        steps.append(
            JobStepRead(
                name=step.name,
                gate=step.gate,
                status=_step_status(job, step.gate, rows[-1] if rows else None),
                attempts=len(rows),
            )
        )
    return JobDetail(
        id=job.id,
        playlist_id=job.playlist_id,
        kind=job.kind,
        status=job.status,
        cost_cap_aud=job.cost_cap_aud,
        cost_aud=sum((s.cost_aud for s in job.stages), Decimal(0)),
        error=job.error,
        requested_by=job.requested_by,
        created_at=job.created_at,
        updated_at=job.updated_at,
        finished_at=job.finished_at,
        steps=steps,
        stages=[JobStageRead.model_validate(s) for s in job.stages],
        plan=_plan(job),
        render=_render(job),
    )


def _same_request(job: ProductionJob, playlist_id: UUID, data: JobCreate) -> ProductionJob:
    if (job.playlist_id, job.kind, job.cost_cap_aud) != (
        playlist_id,
        data.kind.value,
        data.cost_cap_aud,
    ):
        raise Conflict("This Idempotency-Key was already used for a different job.")
    return job


def create(
    db: Session, playlist: Playlist, data: JobCreate, idempotency_key: str, actor: AuthUser
) -> ProductionJob:
    """Save a job, or return the one this key already created."""
    if data.kind == JobKind.AUDIO_CHECK:
        raise Conflict("An audio check starts from a track, not from a playlist.")
    if data.kind == JobKind.RENDER_PREVIEW:
        raise Conflict("Ask for a preview video instead of starting this job directly.")
    if not is_runnable_kind(data.kind):
        raise Conflict(f"{data.kind.value} jobs are not available yet.")

    workspace_id, playlist_id = playlist.workspace_id, playlist.id
    existing = repo.get_by_key(db, workspace_id, idempotency_key)
    if existing is not None:
        return _same_request(existing, playlist_id, data)

    if data.kind == JobKind.PLAYLIST_PLAN and (
        missing := titles_without_length(db, workspace_id, playlist_id)
    ):
        raise Conflict(NEEDS_LENGTHS, blockers=[f"'{t}' has no length." for t in missing])

    job = ProductionJob(
        workspace_id=workspace_id,
        playlist_id=playlist_id,
        kind=data.kind.value,
        idempotency_key=idempotency_key,
        cost_cap_aud=data.cost_cap_aud,
        requested_by=actor.label,
        requested_by_id=actor.id,
    )
    db.add(job)
    try:
        db.commit()
    except IntegrityError:
        # The same request may have been saved a moment ago by a parallel call.
        db.rollback()
        existing = repo.get_by_key(db, workspace_id, idempotency_key)
        if existing is None:
            raise
        return _same_request(existing, playlist_id, data)
    db.refresh(job)
    return job


def _move(job: ProductionJob, new: JobStatus) -> None:
    try:
        move(job, new, by_person=True)
    except InvalidTransition as exc:
        raise Conflict(str(exc)) from exc


def _save(db: Session, job: ProductionJob) -> ProductionJob:
    db.commit()
    db.refresh(job)
    return job


def cancel(db: Session, workspace_id: UUID, job_id: UUID) -> ProductionJob | None:
    job = lock_job(db, job_id, workspace_id)
    if job is None:
        return None
    _move(job, JobStatus.CANCELLED)
    return _save(db, job)


def retry(db: Session, workspace_id: UUID, job_id: UUID) -> ProductionJob | None:
    job = lock_job(db, job_id, workspace_id)
    if job is None:
        return None
    if job.kind == JobKind.AUDIO_CHECK.value:
        # Its link to the file may have expired; a new check gets a new one.
        raise Conflict("Start the audio check again from the track's page.")
    if job.kind == JobKind.RENDER_PREVIEW.value:
        raise Conflict("Make a new preview instead. This one's links have a time limit.")
    _move(job, JobStatus.PENDING)
    job.retries += 1
    job.error = None
    return _save(db, job)


def decide(
    db: Session, workspace_id: UUID, job_id: UUID, decision: str, actor: AuthUser
) -> ProductionJob | None:
    """Record a person's decision at the job's review step, then let the worker carry on."""
    job = lock_job(db, job_id, workspace_id)
    if job is None:
        return None
    _move(job, JobStatus(decision))
    gate = next_step(job.kind, completed_steps(job))
    if gate is None or not gate.gate:
        raise RuntimeError(f"job {job.id} waits for a review it does not have")
    db.add(
        JobStage(
            workspace_id=job.workspace_id,
            job_id=job.id,
            stage=gate.name,
            attempt=1,
            status=StageStatus.COMPLETED.value,
            finished_at=utc_now(),
            output={
                "decision": decision,
                "decided_by": actor.label,
                "decided_by_id": str(actor.id),
            },
        )
    )
    return _save(db, job)
