from uuid import UUID

from ams_db.models import RenderRequest
from sqlalchemy import select
from sqlalchemy.orm import Session


def list_for_playlist(db: Session, workspace_id: UUID, playlist_id: UUID) -> list[RenderRequest]:
    stmt = (
        select(RenderRequest)
        .where(
            RenderRequest.workspace_id == workspace_id,
            RenderRequest.playlist_id == playlist_id,
        )
        .order_by(RenderRequest.created_at.desc())
    )
    return list(db.scalars(stmt))


def get(
    db: Session, workspace_id: UUID, playlist_id: UUID, request_id: UUID
) -> RenderRequest | None:
    return db.scalar(
        select(RenderRequest).where(
            RenderRequest.workspace_id == workspace_id,
            RenderRequest.playlist_id == playlist_id,
            RenderRequest.id == request_id,
        )
    )
