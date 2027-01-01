import logging
from typing import Annotated, Literal
from uuid import UUID

from ams_core.enums import RightsBasis
from ams_core.evidence_files import MAX_BYTES
from ams_db.models import Playlist, PlaylistBackground
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import (
    CanEdit,
    CanRead,
    CanRemove,
    CanReview,
    RequestContext,
    get_media_storage,
    get_media_storage_if_configured,
)
from app.db import get_db
from app.repositories import playlists as playlists_repo
from app.schemas import BackgroundDecision, PlaylistBackgroundsRead
from app.schemas.tracks import validate_reference
from app.services import backgrounds as svc
from app.services.errors import Unavailable
from app.services.images import ImageFileError, check_image
from app.services.storage import EvidenceStorage, StorageError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/playlists/{playlist_id}/backgrounds", tags=["playlist background"])
DbSession = Annotated[Session, Depends(get_db)]
MediaStorage = Annotated[EvidenceStorage, Depends(get_media_storage)]


def _playlist_or_404(db: Session, ctx: RequestContext, playlist_id: UUID) -> Playlist:
    playlist = playlists_repo.get(db, ctx.workspace_id, playlist_id)
    if playlist is None:
        raise HTTPException(status_code=404, detail="Playlist not found")
    return playlist


def _background_or_404(
    db: Session, ctx: RequestContext, playlist_id: UUID, background_id: int
) -> PlaylistBackground:
    row = svc.get(db, ctx.workspace_id, playlist_id, background_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Picture not found")
    return row


def _overview(db: Session, ctx: RequestContext, playlist_id: UUID) -> dict:
    current, earlier = svc.overview(db, ctx.workspace_id, playlist_id)
    return {"current": current, "earlier": earlier}


@router.get("", response_model=PlaylistBackgroundsRead)
def list_backgrounds(playlist_id: UUID, db: DbSession, ctx: CanRead):
    _playlist_or_404(db, ctx, playlist_id)
    return _overview(db, ctx, playlist_id)


@router.post("", response_model=PlaylistBackgroundsRead, status_code=status.HTTP_201_CREATED)
def add_background(
    playlist_id: UUID,
    db: DbSession,
    ctx: CanEdit,
    storage: MediaStorage,
    file: Annotated[UploadFile, File()],
    basis: Annotated[Literal["PUBLIC_DOMAIN", "LICENSED", "OWNED", "PROVIDER_TERMS"], Form()],
    source_ref: Annotated[str, Form(min_length=1, max_length=2000)],
    use_confirmed: Annotated[bool, Form()],
    attribution_text: Annotated[str | None, Form(max_length=1000)] = None,
):
    playlist = _playlist_or_404(db, ctx, playlist_id)
    if not use_confirmed:
        raise HTTPException(
            status_code=422, detail="Confirm that commercial use and use on YouTube are allowed."
        )
    content = file.file.read(MAX_BYTES + 1)  # never read more than the limit allows
    try:
        source = validate_reference(source_ref)
        checked = check_image(file.filename or "", content)
    except (ImageFileError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    svc.add(
        db,
        playlist,
        storage,
        checked=checked,
        content=content,
        basis=RightsBasis(basis),
        source_ref=source,
        attribution_text=(attribution_text or "").strip() or None,
        actor=ctx.user,
    )
    return _overview(db, ctx, playlist_id)


@router.post("/{background_id}/decision", response_model=PlaylistBackgroundsRead)
def decide_background(
    playlist_id: UUID,
    background_id: int,
    payload: BackgroundDecision,
    db: DbSession,
    ctx: CanReview,
):
    playlist = _playlist_or_404(db, ctx, playlist_id)
    row = _background_or_404(db, ctx, playlist_id, background_id)
    svc.decide(db, playlist, row, payload.decision, payload.comments, ctx.user)
    return _overview(db, ctx, playlist_id)


@router.post("/{background_id}/remove", response_model=PlaylistBackgroundsRead)
def remove_background(
    playlist_id: UUID,
    background_id: int,
    db: DbSession,
    ctx: CanRemove,
    storage: Annotated[EvidenceStorage | None, Depends(get_media_storage_if_configured)],
):
    """Remove the picture for good. Call it again if erased_at comes back empty."""
    playlist = _playlist_or_404(db, ctx, playlist_id)
    row = _background_or_404(db, ctx, playlist_id, background_id)
    svc.remove(db, playlist, row, storage, ctx.user)
    return _overview(db, ctx, playlist_id)


@router.get(
    "/{background_id}/file",
    response_class=Response,
    responses={
        200: {
            "description": "The picture.",
            "content": {"image/*": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
def get_background_file(
    playlist_id: UUID, background_id: int, db: DbSession, ctx: CanRead, storage: MediaStorage
):
    row = _background_or_404(db, ctx, playlist_id, background_id)
    prefix = f"backgrounds/{ctx.workspace_id}/{playlist_id}/"
    # Defence in depth: only ever serve a file stored under this playlist.
    if row.removed_at is not None or not row.storage_path.startswith(prefix):
        raise HTTPException(status_code=404, detail="Picture not found")
    path, content_type = row.storage_path, row.content_type
    db.commit()  # give the connection back: a slow transfer must not hold it
    try:
        content = storage.get(path)
    except StorageError as exc:
        logger.error("Background download failed for %s: %s", background_id, exc)
        raise Unavailable("The picture could not be retrieved. Try again.") from exc
    return Response(
        content=content,
        media_type=content_type,
        headers={
            "Content-Disposition": "attachment",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
