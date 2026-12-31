from typing import Annotated
from uuid import UUID

from ams_db.models import ProductionJob
from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import CanEdit, CanRead
from app.db import get_db
from app.repositories import jobs as repo
from app.repositories import playlists as playlists_repo
from app.schemas import JobCreate, JobDecision, JobDetail
from app.services import jobs as svc

router = APIRouter(tags=["jobs"])
DbSession = Annotated[Session, Depends(get_db)]
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=80)]


def _playlist_or_404(db: Session, workspace_id: UUID, playlist_id: UUID):
    playlist = playlists_repo.get(db, workspace_id, playlist_id)
    if playlist is None:
        raise HTTPException(status_code=404, detail="Playlist not found")
    return playlist


def _found(job: ProductionJob | None) -> JobDetail:
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return svc.detail(job)


@router.post(
    "/playlists/{playlist_id}/jobs",
    response_model=JobDetail,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_job(
    playlist_id: UUID, payload: JobCreate, key: IdempotencyKey, db: DbSession, ctx: CanEdit
):
    playlist = _playlist_or_404(db, ctx.workspace_id, playlist_id)
    return svc.detail(svc.create(db, playlist, payload, key, ctx.user))


@router.get("/playlists/{playlist_id}/jobs", response_model=list[JobDetail])
def list_jobs(playlist_id: UUID, db: DbSession, ctx: CanRead):
    _playlist_or_404(db, ctx.workspace_id, playlist_id)
    jobs = repo.list_for_playlist(db, ctx.workspace_id, playlist_id)
    return [svc.detail(job) for job in jobs]


@router.get("/jobs/{job_id}", response_model=JobDetail)
def get_job(job_id: UUID, db: DbSession, ctx: CanRead):
    return _found(repo.get(db, ctx.workspace_id, job_id))


@router.post("/jobs/{job_id}/decision", response_model=JobDetail)
def decide_job(job_id: UUID, payload: JobDecision, db: DbSession, ctx: CanEdit):
    return _found(svc.decide(db, ctx.workspace_id, job_id, payload.decision, ctx.user))


@router.post("/jobs/{job_id}/cancel", response_model=JobDetail)
def cancel_job(job_id: UUID, db: DbSession, ctx: CanEdit):
    return _found(svc.cancel(db, ctx.workspace_id, job_id))


@router.post("/jobs/{job_id}/retry", response_model=JobDetail)
def retry_job(job_id: UUID, db: DbSession, ctx: CanEdit):
    return _found(svc.retry(db, ctx.workspace_id, job_id))
