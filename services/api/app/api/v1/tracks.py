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

from app.api.deps import (
    CanEdit,
    CanRead,
    CanRemove,
    CanReview,
    RequestContext,
    get_evidence_storage,
    get_media_storage,
    get_media_storage_if_configured,
)
from app.db import get_db
from app.repositories import tracks as repo
from app.schemas import (
    AudioCheckRead,
    AudioInspection,
    AudioTags,
    DecisionRequest,
    EvidenceCreate,
    LicenceUpdate,
    RemovedTrackRead,
    RevokeRequest,
    TrackCreate,
    TrackDetail,
    TrackRead,
    TrackRemoval,
    TrackUpdate,
)
from app.schemas.tracks import validate_reference
from app.services import audio_checks, audio_files, removal
from app.services import rights as svc
from app.services.audio_tags import read_tags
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


def _detail(db: Session, track: Track) -> TrackDetail:
    result = TrackDetail.model_validate(track)
    result.unmet_requirements = svc.unmet(db, track)
    result.also_used_by = removal.also_used_by(db, track)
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


@router.get("/removed", response_model=list[RemovedTrackRead])
def list_removed_tracks(db: DbSession, ctx: CanRead):
    return repo.list_removed(db, ctx.workspace_id)


@router.get("/{track_id}", response_model=TrackDetail)
def get_track(track_id: UUID, db: DbSession, ctx: CanRead):
    return _detail(db, _get_or_404(db, ctx, track_id))


@router.patch("/{track_id}", response_model=TrackDetail)
def update_track(track_id: UUID, payload: TrackUpdate, db: DbSession, ctx: CanEdit):
    track = _get_or_404(db, ctx, track_id)
    return _detail(db, svc.set_length(db, track, payload.duration_seconds))


@router.put("/{track_id}/licences/{scope}", response_model=TrackDetail)
def update_licence(
    track_id: UUID, scope: LicenceScope, payload: LicenceUpdate, db: DbSession, ctx: CanEdit
):
    track = _get_or_404(db, ctx, track_id)
    return _detail(db, svc.update_licence(db, track, scope, payload, ctx.user))


@router.post(
    "/{track_id}/evidence", response_model=TrackDetail, status_code=status.HTTP_201_CREATED
)
def add_evidence(track_id: UUID, payload: EvidenceCreate, db: DbSession, ctx: CanEdit):
    track = _get_or_404(db, ctx, track_id)
    return _detail(db, svc.add_evidence(db, track, payload, ctx.user))


logger = logging.getLogger(__name__)
Storage = Annotated[EvidenceStorage, Depends(get_evidence_storage)]
MediaStorage = Annotated[EvidenceStorage, Depends(get_media_storage)]


def _checked_audio(
    db: Session, ctx: RequestContext, file: UploadFile
) -> tuple[audio_files.CheckedAudio, bytes]:
    content = file.file.read(audio_files.MAX_BYTES + 1)
    try:
        checked = audio_files.check_audio(file.filename or "", content)
    except audio_files.AudioFileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    svc.refuse_removed_recording(db, ctx.workspace_id, checked.sha256)
    return checked, content


@router.post("/inspect-audio", response_model=AudioInspection)
def inspect_audio(db: DbSession, ctx: CanEdit, file: Annotated[UploadFile, File()]):
    """Read a file's length and tags to fill in a form. Nothing is stored."""
    checked, content = _checked_audio(db, ctx, file)
    return AudioInspection(
        duration_seconds=max(1, round(checked.duration_ms / 1000)),
        tags=AudioTags(**read_tags(content)),
    )


@router.post("/{track_id}/remove", response_model=RemovedTrackRead)
def remove_track(
    track_id: UUID,
    payload: TrackRemoval,
    db: DbSession,
    ctx: CanRemove,
    storage: Annotated[EvidenceStorage | None, Depends(get_media_storage_if_configured)],
):
    """Remove the track for good. Call it again if audio_erased_at comes back empty."""
    track = repo.get(db, ctx.workspace_id, track_id, include_removed=True)
    if track is None:
        raise HTTPException(status_code=404, detail="Track not found")
    return removal.remove(db, track, storage, payload.reason, payload.note, ctx.user)


@router.post("/{track_id}/audio", response_model=TrackDetail, status_code=status.HTTP_201_CREATED)
def add_audio(
    track_id: UUID,
    db: DbSession,
    ctx: CanEdit,
    storage: MediaStorage,
    file: Annotated[UploadFile, File()],
):
    track = _get_or_404(db, ctx, track_id)
    checked, content = _checked_audio(db, ctx, file)
    track = svc.add_audio(db, track, storage, checked=checked, content=content, actor=ctx.user)
    audio_checks.start_after_upload(db, track, storage, ctx.user)
    return _detail(db, track)


@router.get("/{track_id}/audio/{audio_id}/check", response_model=AudioCheckRead | None)
def get_audio_check(track_id: UUID, audio_id: int, db: DbSession, ctx: CanRead):
    """The newest check of this file, or null if it was never checked."""
    track = _get_or_404(db, ctx, track_id)
    if all(a.id != audio_id for a in track.audio_files):
        raise HTTPException(status_code=404, detail="Audio file not found")
    return audio_checks.read(audio_checks.latest(db, track, audio_id))


@router.post(
    "/{track_id}/audio/{audio_id}/check",
    response_model=AudioCheckRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_audio_check(
    track_id: UUID, audio_id: int, db: DbSession, ctx: CanEdit, storage: MediaStorage
):
    """Check the track's current file. 409 if it has been replaced by another one."""
    track = _get_or_404(db, ctx, track_id)
    return audio_checks.read(audio_checks.start(db, track, audio_id, storage, ctx.user))


@router.get(
    "/{track_id}/audio/{audio_id}",
    response_class=Response,
    responses={
        200: {
            "description": "One of the track's audio files, current or replaced.",
            "content": {"audio/*": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
def get_audio(track_id: UUID, audio_id: int, db: DbSession, ctx: CanRead, storage: MediaStorage):
    track = _get_or_404(db, ctx, track_id)
    audio = next((a for a in track.audio_files if a.id == audio_id), None)
    # Defence in depth: only ever serve a file stored under this workspace and track.
    if audio is None or not audio.storage_path.startswith(f"audio/{ctx.workspace_id}/{track_id}/"):
        raise HTTPException(status_code=404, detail="Audio file not found")
    db.commit()  # give the connection back: a slow transfer must not hold it
    try:
        content = storage.get(audio.storage_path)
    except StorageError as exc:
        logger.error("Audio download failed for track %s: %s", track_id, exc)
        raise Unavailable("The file could not be retrieved. Try again.") from exc
    return Response(
        content=content,
        media_type=audio.content_type,
        headers={
            "Content-Disposition": _attachment(audio.file_name),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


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
        db,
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
        ),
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
    return _detail(db, svc.submit_for_review(db, track, ctx.user))


@router.post("/{track_id}/rights/decision", response_model=TrackDetail)
def decide(track_id: UUID, payload: DecisionRequest, db: DbSession, ctx: CanReview):
    track = _get_or_404(db, ctx, track_id)
    return _detail(
        db, svc.decide(db, track, payload.decision, ctx.user, payload.comments, payload.audio_id)
    )


@router.post("/{track_id}/rights/revoke", response_model=TrackDetail)
def revoke(track_id: UUID, payload: RevokeRequest, db: DbSession, ctx: CanReview):
    track = _get_or_404(db, ctx, track_id)
    return _detail(db, svc.revoke(db, track, ctx.user, payload.reason))
