from uuid import UUID

from ams_core.enums import RemovalReason, RightsStatus, SourceType
from ams_db.models import MediaAsset, Track
from sqlalchemy import func, select
from sqlalchemy.orm import Session


def get(
    db: Session, workspace_id: UUID, track_id: UUID, *, include_removed: bool = False
) -> Track | None:
    stmt = select(Track).where(Track.id == track_id, Track.workspace_id == workspace_id)
    if not include_removed:
        stmt = stmt.where(Track.removed_at.is_(None))
    return db.scalar(stmt)


def list_all(
    db: Session,
    workspace_id: UUID,
    source_type: SourceType | None = None,
    rights_status: RightsStatus | None = None,
) -> list[Track]:
    stmt = (
        select(Track)
        .where(Track.workspace_id == workspace_id, Track.removed_at.is_(None))
        .order_by(Track.created_at.desc())
    )
    if source_type:
        stmt = stmt.where(Track.source_type == source_type.value)
    if rights_status:
        stmt = stmt.where(Track.rights_status == rights_status.value)
    return list(db.scalars(stmt))


def list_removed(db: Session, workspace_id: UUID) -> list[Track]:
    stmt = (
        select(Track)
        .where(Track.workspace_id == workspace_id, Track.removed_at.is_not(None))
        .order_by(Track.removed_at.desc())
    )
    return list(db.scalars(stmt))


def _with_recording(workspace_id: UUID, sha256: str):
    """Tracks whose current audio is this recording. A file that was replaced does not count."""
    current = (
        select(func.max(MediaAsset.id))
        .where(MediaAsset.track_id == Track.id, MediaAsset.workspace_id == workspace_id)
        .correlate(Track)
        .scalar_subquery()
    )
    return (
        select(Track)
        .join(MediaAsset, MediaAsset.id == current)
        .where(Track.workspace_id == workspace_id, MediaAsset.sha256 == sha256)
        .order_by(Track.created_at, Track.id)
    )


def others_with_recording(
    db: Session, workspace_id: UUID, sha256: str, track_id: UUID
) -> list[Track]:
    stmt = _with_recording(workspace_id, sha256)
    return list(db.scalars(stmt.where(Track.id != track_id, Track.removed_at.is_(None))))


def removed_over_copyright(db: Session, workspace_id: UUID, sha256: str) -> bool:
    stmt = _with_recording(workspace_id, sha256)
    stmt = stmt.where(Track.removal_reason == RemovalReason.COPYRIGHT.value)
    return db.scalar(stmt.limit(1)) is not None


def lock_recording(db: Session, workspace_id: UUID, sha256: str) -> None:
    """Until commit, nobody else can add this recording or remove it.

    Always taken before playlist and track locks, in that order, so that nothing can deadlock.
    """
    key = f"{workspace_id}:{sha256}"
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(key, 0))))
