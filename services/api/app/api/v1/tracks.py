from typing import Annotated
from uuid import UUID

from ams_core.enums import RightsStatus, SourceType
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import Context, get_actor
from app.db import get_db
from app.models import Track
from app.repositories import tracks as repo
from app.schemas import (
    DecisionRequest,
    EvidenceCreate,
    RightsUpdate,
    TrackCreate,
    TrackDetail,
    TrackRead,
)
from app.services import rights as svc

router = APIRouter(prefix="/tracks", tags=["tracks & rights"])
DbSession = Annotated[Session, Depends(get_db)]
Actor = Annotated[str, Depends(get_actor)]


def _get_or_404(db: Session, ctx, track_id: UUID) -> Track:
    # A track in another workspace is reported exactly like one that does not exist.
    track = repo.get(db, ctx.workspace_id, track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="Track not found")
    return track


def _detail(track: Track) -> TrackDetail:
    result = TrackDetail.model_validate(track)
    result.unmet_requirements = svc.unmet_requirements(track)
    return result


@router.post("", response_model=TrackRead, status_code=status.HTTP_201_CREATED)
def create_track(payload: TrackCreate, db: DbSession, ctx: Context, actor: Actor):
    return svc.create_track(db, ctx.workspace_id, payload, actor)


@router.get("", response_model=list[TrackRead])
def list_tracks(
    db: DbSession,
    ctx: Context,
    source_type: SourceType | None = None,
    rights_status: RightsStatus | None = None,  # filters the stored status, not EXPIRED
):
    return repo.list_all(db, ctx.workspace_id, source_type, rights_status)


@router.get("/{track_id}", response_model=TrackDetail)
def get_track(track_id: UUID, db: DbSession, ctx: Context):
    return _detail(_get_or_404(db, ctx, track_id))


@router.put("/{track_id}/rights", response_model=TrackDetail)
def update_rights(
    track_id: UUID, payload: RightsUpdate, db: DbSession, ctx: Context, actor: Actor
):
    track = _get_or_404(db, ctx, track_id)
    return _detail(svc.update_rights(db, track, payload, actor))


@router.post(
    "/{track_id}/evidence", response_model=TrackDetail, status_code=status.HTTP_201_CREATED
)
def add_evidence(
    track_id: UUID, payload: EvidenceCreate, db: DbSession, ctx: Context, actor: Actor
):
    track = _get_or_404(db, ctx, track_id)
    return _detail(svc.add_evidence(db, track, payload, actor))


@router.post("/{track_id}/rights/submit", response_model=TrackDetail)
def submit_for_review(track_id: UUID, db: DbSession, ctx: Context, actor: Actor):
    track = _get_or_404(db, ctx, track_id)
    return _detail(svc.submit_for_review(db, track, actor))


@router.post("/{track_id}/rights/decision", response_model=TrackDetail)
def decide(
    track_id: UUID, payload: DecisionRequest, db: DbSession, ctx: Context, actor: Actor
):
    track = _get_or_404(db, ctx, track_id)
    return _detail(svc.decide(db, track, payload.decision, actor, payload.comments))