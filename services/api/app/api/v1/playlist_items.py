from typing import Annotated
from uuid import UUID

from ams_db.models import Playlist
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import CanEdit, CanRead, CanRequestRender, RequestContext, get_media_storage
from app.db import get_db
from app.repositories import playlists as playlists_repo
from app.repositories import render_requests as renders_repo
from app.repositories import tracks as tracks_repo
from app.schemas import (
    PlaylistTrackAdd,
    PlaylistTrackRead,
    RenderReadiness,
    RenderRequestCreate,
    RenderRequestRead,
    TrackRead,
)
from app.services import rendering as svc
from app.services import renders
from app.services.storage import EvidenceStorage

router = APIRouter(prefix="/playlists", tags=["playlist tracks & rendering"])
DbSession = Annotated[Session, Depends(get_db)]
MediaStorage = Annotated[EvidenceStorage, Depends(get_media_storage)]


def _playlist_or_404(db: Session, ctx: RequestContext, playlist_id: UUID) -> Playlist:
    # A playlist in another workspace is reported exactly like one that does not exist.
    playlist = playlists_repo.get(db, ctx.workspace_id, playlist_id)
    if playlist is None:
        raise HTTPException(status_code=404, detail="Playlist not found")
    return playlist


def _items(db: Session, ctx: RequestContext, playlist_id: UUID) -> list[PlaylistTrackRead]:
    return [
        PlaylistTrackRead(position=link.position, track=TrackRead.model_validate(track))
        for link, track in svc.list_items(db, ctx.workspace_id, playlist_id)
    ]


@router.get("/{playlist_id}/tracks", response_model=list[PlaylistTrackRead])
def list_playlist_tracks(playlist_id: UUID, db: DbSession, ctx: CanRead):
    _playlist_or_404(db, ctx, playlist_id)
    return _items(db, ctx, playlist_id)


@router.post(
    "/{playlist_id}/tracks",
    response_model=list[PlaylistTrackRead],
    status_code=status.HTTP_201_CREATED,
)
def add_playlist_track(playlist_id: UUID, payload: PlaylistTrackAdd, db: DbSession, ctx: CanEdit):
    playlist = _playlist_or_404(db, ctx, playlist_id)
    track = tracks_repo.get(db, ctx.workspace_id, payload.track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="Track not found")
    svc.add_track(db, playlist, track)
    return _items(db, ctx, playlist_id)


@router.delete("/{playlist_id}/tracks/{track_id}", response_model=list[PlaylistTrackRead])
def remove_playlist_track(playlist_id: UUID, track_id: UUID, db: DbSession, ctx: CanEdit):
    _playlist_or_404(db, ctx, playlist_id)
    if not svc.remove_track(db, ctx.workspace_id, playlist_id, track_id):
        raise HTTPException(status_code=404, detail="Track is not in this playlist")
    return _items(db, ctx, playlist_id)


@router.get("/{playlist_id}/render-readiness", response_model=RenderReadiness)
def render_readiness(playlist_id: UUID, db: DbSession, ctx: CanRead):
    _playlist_or_404(db, ctx, playlist_id)
    blockers = svc.render_blockers(db, ctx.workspace_id, playlist_id)
    return RenderReadiness(playlist_id=playlist_id, ready=not blockers, blockers=blockers)


@router.post(
    "/{playlist_id}/render-requests",
    response_model=RenderRequestRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_render_request(
    playlist_id: UUID,
    payload: RenderRequestCreate,
    db: DbSession,
    ctx: CanRequestRender,
    storage: MediaStorage,
):
    playlist = _playlist_or_404(db, ctx, playlist_id)
    return renders.create(db, playlist, payload.render_type, storage, ctx.user)


@router.get("/{playlist_id}/render-requests", response_model=list[RenderRequestRead])
def list_render_requests(playlist_id: UUID, db: DbSession, ctx: CanRead):
    _playlist_or_404(db, ctx, playlist_id)
    return renders_repo.list_for_playlist(db, ctx.workspace_id, playlist_id)


@router.get(
    "/{playlist_id}/render-requests/{request_id}/video",
    response_class=Response,
    responses={
        200: {
            "description": "The finished video.",
            "content": {"video/mp4": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
def get_render_video(
    playlist_id: UUID, request_id: UUID, db: DbSession, ctx: CanRead, storage: MediaStorage
):
    request = renders_repo.get(db, ctx.workspace_id, playlist_id, request_id)
    content = renders.video(db, request, storage) if request else None
    if content is None:
        raise HTTPException(status_code=404, detail="Video not found")
    return Response(
        content=content,
        media_type="video/mp4",
        headers={
            "Content-Disposition": 'attachment; filename="preview.mp4"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
