"""A planning rule that the API checks before it saves a job and the worker checks again."""

from uuid import UUID

from ams_core.enums import RightsStatus
from sqlalchemy import select
from sqlalchemy.orm import Session

from ams_db.models import PlaylistTrack, Track

NEEDS_LENGTHS = "Add a length to every track in this playlist, then plan it."


def titles_without_length(db: Session, workspace_id: UUID, playlist_id: UUID) -> list[str]:
    """Tracks in the playlist that a plan could not measure. Rejected ones cannot be planned."""
    return list(
        db.scalars(
            select(Track.title)
            .join(PlaylistTrack, PlaylistTrack.track_id == Track.id)
            .where(
                Track.workspace_id == workspace_id,
                PlaylistTrack.workspace_id == workspace_id,
                PlaylistTrack.playlist_id == playlist_id,
                Track.duration_seconds.is_(None),
                Track.rights_status != RightsStatus.REJECTED.value,
            )
            .order_by(PlaylistTrack.position)
        )
    )
