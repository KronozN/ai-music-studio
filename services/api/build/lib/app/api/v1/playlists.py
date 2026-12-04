from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import CanEdit, CanRead
from app.db import get_db
from app.repositories import playlists as repo
from app.schemas import PlaylistCreate, PlaylistRead

router = APIRouter(prefix="/playlists", tags=["playlists"])
DbSession = Annotated[Session, Depends(get_db)]


@router.post("", response_model=PlaylistRead, status_code=status.HTTP_201_CREATED)
def create_playlist(payload: PlaylistCreate, db: DbSession, ctx: CanEdit):
    return repo.create(db, ctx.workspace_id, payload)


@router.get("", response_model=list[PlaylistRead])
def list_playlists(db: DbSession, ctx: CanRead):
    return repo.list_all(db, ctx.workspace_id)


@router.get("/{playlist_id}", response_model=PlaylistRead)
def get_playlist(playlist_id: UUID, db: DbSession, ctx: CanRead):
    row = repo.get(db, ctx.workspace_id, playlist_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Playlist not found")
    return row
