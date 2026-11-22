from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.repositories import playlists as repo
from app.schemas import PlaylistCreate, PlaylistRead

router = APIRouter(prefix="/playlists", tags=["playlists"])
DbSession = Annotated[Session, Depends(get_db)]


@router.post("", response_model=PlaylistRead, status_code=status.HTTP_201_CREATED)
def create_playlist(payload: PlaylistCreate, db: DbSession):
    return repo.create(db, payload)


@router.get("", response_model=list[PlaylistRead])
def list_playlists(db: DbSession):
    return repo.list_all(db)


@router.get("/{playlist_id}", response_model=PlaylistRead)
def get_playlist(playlist_id: UUID, db: DbSession):
    row = repo.get(db, playlist_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Playlist not found")
    return row