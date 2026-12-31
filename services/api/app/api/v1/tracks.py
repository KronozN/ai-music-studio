import logging
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from ams_core.enums import EvidenceKind, RightsStatus, SourceType
from ams_core.evidence_files import MAX_BYTES, EvidenceFileError, belongs_to, check_upload
from ams_core.licences import EvidenceCoverage, LicenceScope
from ams_db.models import Track
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import CanEdit, CanRead, CanReview, RequestContext, get_evidence_storage
from app.db import get_db
from app.repositories import tracks as repo
from app.schemas import (
    DecisionRequest,
    EvidenceCreate,
    LicenceUpdate,
    RevokeRequest,
    TrackCreate,
    TrackDetail,
    TrackRead,
    TrackUpdate,
)
from app.schemas.tracks import validate_reference
from app.services import rights as svc
from app.services.errors import Unavailable
from app.services.storage import EvidenceStorage, StorageError

router = APIRouter(prefix="/tracks", tags=["tracks & rights"])
DbSession = Annotated[Session, Depends(get_db)]


def _get_or_404(db: Session, ctx: RequestContext, track_id: UUID) -> Track:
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
def create_track(payload: TrackCreate, db: DbSession, ctx: CanEdit):
    return svc.create_track(db, ctx.workspace_id, payload, ctx.user)


@router.get("", response_model=list[TrackRead])
def list_tracks(
    db: DbSession,
    ctx: CanRead,
    source_type: SourceType | None = None,
    rights_status: RightsStatus | None = None,  # filters the stored status, not EXPIRED
):
    return repo.list_all(db, ctx.workspace_id, source_type, rights_status)


@router.get("/{track_id}", response_model=TrackDetail)
def get_track(track_id: UUID, db: DbSession, ctx: CanRead):
    return _detail(_get_or_404(db, ctx, track_id))


@router.patch("/{track_id}", response_model=TrackDetail)
def update_track(track_id: UUID, payload: TrackUpdate, db: DbSession, ctx: CanEdit):
    track = _get_or_404(db, ctx, track_id)
    return _detail(svc.set_length(db, track, payload.duration_seconds))


@router.put("/{track_id}/licences/{scope}", response_model=TrackDetail)
def update_licence(
    track_id: UUID, scope: LicenceScope, payload: LicenceUpdate, db: DbSession, ctx: CanEdit
):
    track = _get_or_404(db, ctx, track_id)
    return _detail(svc.update_licence(db, track, scope, payload, ctx.user))


@router.post(
    "/{track_id}/evidence", response_model=TrackDetail, status_code=status.HTTP_201_CREATED
)
def add_evidence(track_id: UUID, payload: EvidenceCreate, db: DbSession, ctx: CanEdit):
    track = _get_or_404(db, ctx, track_id)
    return _detail(svc.add_evidence(db, track, payload, ctx.user))


logger = logging.getLogger(__name__)
Storage = Annotated[EvidenceStorage, Depends(get_evidence_storage)]


@router.post(
    "/{track_id}/evidence/files",
    response_model=TrackDetail,
    status_code=status.HTTP_201_CREATED,
)
def add_evidence_file(
    track_id: UUID,
    db: DbSession,
    ctx: CanEdit,
    storage: Storage,
    applies_to: Annotated[EvidenceCoverage, Form()],
    kind: Annotated[EvidenceKind, Form()],
    description: Annotated[str, Form(min_length=1, max_length=500)],
    file: Annotated[UploadFile, File()],
    reference: Annotated[str | None, Form(max_length=2000)] = None,
):
    track = _get_or_404(db, ctx, track_id)
    link = None
    if reference and reference.strip():
        try:
            link = validate_reference(reference)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    content = file.file.read(MAX_BYTES + 1)  # never read more than the limit allows
    try:
        checked = check_upload(file.filename or "", content)
    except EvidenceFileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _detail(
        svc.add_evidence_file(
            db,
            track,
            storage,
            applies_to=applies_to,
            kind=kind,
            description=description,
            reference=link,
            checked=checked,
            content=content,
            actor=ctx.user,
        )
    )


def _attachment(file_name: str) -> str:
    return f"attachment; filename*=UTF-8''{quote(file_name, safe='')}"


@router.get(
    "/{track_id}/evidence/{evidence_id}/file",
    response_class=Response,
    responses={
        200: {
            "description": "The stored evidence file.",
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
            },
        }
    },
)
def download_evidence_file(
    track_id: UUID, evidence_id: int, db: DbSession, ctx: CanRead, storage: Storage
):
    track = _get_or_404(db, ctx, track_id)
    item = next((e for e in track.evidence if e.id == evidence_id and e.storage_path), None)
    # Defence in depth: only ever serve a file stored under this workspace and track.
    if item is None or not belongs_to(item.storage_path, track.workspace_id, track.id):
        raise HTTPException(status_code=404, detail="File not found")
    try:
        content = storage.get(item.storage_path)
    except StorageError as exc:
        logger.error("Evidence download failed for track %s: %s", track.id, exc)
        raise Unavailable("The file could not be retrieved. Try again.") from exc
    return Response(
        content=content,
        media_type=item.content_type,
        headers={
            "Content-Disposition": _attachment(item.file_name or "evidence"),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/{track_id}/rights/submit", response_model=TrackDetail)
def submit_for_review(track_id: UUID, db: DbSession, ctx: CanEdit):
    track = _get_or_404(db, ctx, track_id)
    return _detail(svc.submit_for_review(db, track, ctx.user))


@router.post("/{track_id}/rights/decision", response_model=TrackDetail)
def decide(track_id: UUID, payload: DecisionRequest, db: DbSession, ctx: CanReview):
    track = _get_or_404(db, ctx, track_id)
    return _detail(svc.decide(db, track, payload.decision, ctx.user, payload.comments))


@router.post("/{track_id}/rights/revoke", response_model=TrackDetail)
def revoke(track_id: UUID, payload: RevokeRequest, db: DbSession, ctx: CanReview):
    track = _get_or_404(db, ctx, track_id)
    return _detail(svc.revoke(db, track, ctx.user, payload.reason))
