from uuid import UUID

from ams_core.enums import RightsStatus, SourceType
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Track


def get(db: Session, workspace_id: UUID, track_id: UUID) -> Track | None:
    stmt = select(Track).where(Track.id == track_id, Track.workspace_id == workspace_id)
    return db.scalar(stmt)


def list_all(
    db: Session,
    workspace_id: UUID,
    source_type: SourceType | None = None,
    rights_status: RightsStatus | None = None,
) -> list[Track]:
    stmt = (
        select(Track).where(Track.workspace_id == workspace_id).order_by(Track.created_at.desc())
    )
    if source_type:
        stmt = stmt.where(Track.source_type == source_type.value)
    if rights_status:
        stmt = stmt.where(Track.rights_status == rights_status.value)
    return list(db.scalars(stmt))