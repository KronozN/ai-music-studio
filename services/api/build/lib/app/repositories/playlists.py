from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Playlist
from app.schemas import PlaylistCreate


def create(db: Session, workspace_id: UUID, data: PlaylistCreate) -> Playlist:
    row = Playlist(workspace_id=workspace_id, **data.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_all(db: Session, workspace_id: UUID) -> list[Playlist]:
    stmt = (
        select(Playlist)
        .where(Playlist.workspace_id == workspace_id)
        .order_by(Playlist.created_at.desc())
    )
    return list(db.scalars(stmt))


def get(db: Session, workspace_id: UUID, playlist_id: UUID) -> Playlist | None:
    stmt = select(Playlist).where(
        Playlist.id == playlist_id, Playlist.workspace_id == workspace_id
    )
    return db.scalar(stmt)