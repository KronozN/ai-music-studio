from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Playlist
from app.schemas import PlaylistCreate


def create(db: Session, data: PlaylistCreate) -> Playlist:
    row = Playlist(**data.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_all(db: Session) -> list[Playlist]:
    return list(db.scalars(select(Playlist).order_by(Playlist.created_at.desc())))


def get(db: Session, playlist_id: UUID) -> Playlist | None:
    return db.get(Playlist, playlist_id)