"""Starting and reading audio checks. The worker measures the file (ADR-0027)."""

import logging
from uuid import uuid4

from ams_core.jobs import JobKind, JobStatus, StageStatus
from ams_db.models import ProductionJob, Track
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import AuthUser
from app.schemas import AudioCheckRead, AudioReport
from app.services.errors import Conflict, Unavailable
from app.services.storage import EvidenceStorage, StorageError

logger = logging.getLogger(__name__)

# Long enough for a busy or stopped worker to get to it, short enough that a leak soon expires.
LINK_SECONDS = 6 * 3600
_REPLACED = "This track's audio was replaced. Check the new file instead."
_UNFINISHED = (JobStatus.PENDING.value, JobStatus.PROCESSING.value)


def _jobs(track: Track, audio_id: int):
    return select(ProductionJob).where(
        ProductionJob.workspace_id == track.workspace_id,
        ProductionJob.media_asset_id == audio_id,
    )


def latest(db: Session, track: Track, audio_id: int) -> ProductionJob | None:
    """The newest check of one of the track's audio files."""
    return db.scalar(_jobs(track, audio_id).order_by(ProductionJob.created_at.desc()).limit(1))


def report(db: Session, track: Track, audio_id: int) -> AudioReport | None:
    """The newest result for this file, even while it is being checked again."""
    done = _jobs(track, audio_id).where(ProductionJob.status == JobStatus.COMPLETED.value)
    found = read(db.scalar(done.order_by(ProductionJob.created_at.desc()).limit(1)))
    return found.report if found else None


def read(job: ProductionJob | None) -> AudioCheckRead | None:
    if job is None:
        return None
    done = next((s for s in job.stages if s.status == StageStatus.COMPLETED.value), None)
    return AudioCheckRead(
        status=job.status,
        error=job.error,
        finished_at=job.finished_at,
        report=AudioReport.model_validate(done.output) if done else None,
    )


def start(
    db: Session, track: Track, audio_id: int, storage: EvidenceStorage, actor: AuthUser
) -> ProductionJob:
    """Save a check for the worker to find, or refresh the one that is still waiting."""
    audio = track.audio
    if audio is None or audio.id != audio_id:
        raise Conflict(_REPLACED)
    db.commit()  # give the connection back while storage answers
    try:
        url = storage.signed_url(audio.storage_path, LINK_SECONDS)
    except StorageError as exc:
        raise Unavailable("The audio check could not be started. Try again.") from exc

    db.refresh(track, with_for_update=True)  # one at a time, so there is never a second check
    if track.removed_at is not None:
        raise Conflict("This track was removed.")
    if track.audio is None or track.audio.id != audio_id:
        raise Conflict(_REPLACED)

    job = latest(db, track, audio_id)
    if job is not None and job.status in _UNFINISHED:
        job.source_url = url  # the old link may be about to expire
    else:
        job = ProductionJob(
            workspace_id=track.workspace_id,
            media_asset_id=audio_id,
            source_url=url,
            kind=JobKind.AUDIO_CHECK.value,
            idempotency_key=f"audio-check:{uuid4()}",
            cost_cap_aud=0,
            requested_by=actor.label,
            requested_by_id=actor.id,
        )
        db.add(job)
    db.commit()
    db.refresh(job)
    return job


def start_after_upload(
    db: Session, track: Track, storage: EvidenceStorage, actor: AuthUser
) -> None:
    """The upload has succeeded, so a check that cannot start is only logged."""
    try:
        if track.audio and latest(db, track, track.audio.id) is None:
            start(db, track, track.audio.id, storage, actor)
    except (Conflict, Unavailable, SQLAlchemyError):
        db.rollback()
        logger.warning("No audio check was started for track %s", track.id, exc_info=True)
