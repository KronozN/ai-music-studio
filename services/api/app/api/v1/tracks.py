from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_actor
from app.db import get_db
from ams_core.enums import RightsStatus, SourceType
from app.models import Track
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


def _get_or_404(db: Session, track_id: UUID) -> Track:
    track = db.get(Track, track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="Track not found")
    return track


def _detail(track: Track) -> TrackDetail:
    result = TrackDetail.model_validate(track)
    result.unmet_requirements = svc.unmet_requirements(track)
    return result


@router.post("", response_model=TrackRead, status_code=status.HTTP_201_CREATED)
def create_track(payload: TrackCreate, db: DbSession, actor: Actor):
    return svc.create_track(db, payload, actor)


@router.get("", response_model=list[TrackRead])
def list_tracks(
    db: DbSession,
    source_type: SourceType | None = None,
    rights_status: RightsStatus | None = None,  # filters the stored status, not EXPIRED
):
    stmt = select(Track).order_by(Track.created_at.desc())
    if source_type:
        stmt = stmt.where(Track.source_type == source_type.value)
    if rights_status:
        stmt = stmt.where(Track.rights_status == rights_status.value)
    return list(db.scalars(stmt))


@router.get("/{track_id}", response_model=TrackDetail)
def get_track(track_id: UUID, db: DbSession):
    return _detail(_get_or_404(db, track_id))


@router.put("/{track_id}/rights", response_model=TrackDetail)
def update_rights(track_id: UUID, payload: RightsUpdate, db: DbSession, actor: Actor):
    track = _get_or_404(db, track_id)
    return _detail(svc.update_rights(db, track, payload, actor))


@router.post(
    "/{track_id}/evidence", response_model=TrackDetail, status_code=status.HTTP_201_CREATED
)
def add_evidence(track_id: UUID, payload: EvidenceCreate, db: DbSession, actor: Actor):
    track = _get_or_404(db, track_id)
    return _detail(svc.add_evidence(db, track, payload, actor))


@router.post("/{track_id}/rights/submit", response_model=TrackDetail)
def submit_for_review(track_id: UUID, db: DbSession, actor: Actor):
    track = _get_or_404(db, track_id)
    return _detail(svc.submit_for_review(db, track, actor))


@router.post("/{track_id}/rights/decision", response_model=TrackDetail)
def decide(track_id: UUID, payload: DecisionRequest, db: DbSession, actor: Actor):
    track = _get_or_404(db, track_id)
    return _detail(svc.decide(db, track, payload.decision, actor, payload.comments))