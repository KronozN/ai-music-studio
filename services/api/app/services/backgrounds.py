"""The picture behind a playlist's videos: adding, reviewing and removing it (ADR-0029)."""

import logging
from uuid import UUID, uuid4

from ams_core.enums import RightsBasis, RightsStatus
from ams_db.models import Playlist, PlaylistBackground, PlaylistBackgroundEvent
from ams_db.models.common import utc_now
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthUser
from app.services import renders, workspaces
from app.services.errors import Conflict, PermissionDenied, Unavailable
from app.services.images import CheckedImage
from app.services.rendering import newest_background
from app.services.storage import EvidenceStorage, StorageError

logger = logging.getLogger(__name__)
_EXTENSIONS = {"image/png": "png", "image/jpeg": "jpg"}


def get(
    db: Session, workspace_id: UUID, playlist_id: UUID, background_id: int
) -> PlaylistBackground | None:
    return db.scalar(
        select(PlaylistBackground).where(
            PlaylistBackground.workspace_id == workspace_id,
            PlaylistBackground.playlist_id == playlist_id,
            PlaylistBackground.id == background_id,
        )
    )


def overview(
    db: Session, workspace_id: UUID, playlist_id: UUID
) -> tuple[PlaylistBackground | None, list[PlaylistBackground]]:
    """The current picture, and the others that are still stored, newest first."""
    newest = newest_background(db, workspace_id, playlist_id)
    current = newest if newest is not None and newest.removed_at is None else None
    stored = db.scalars(
        select(PlaylistBackground)
        .where(
            PlaylistBackground.workspace_id == workspace_id,
            PlaylistBackground.playlist_id == playlist_id,
            PlaylistBackground.erased_at.is_(None),
        )
        .order_by(PlaylistBackground.id.desc())
    )
    return current, [row for row in stored if row is not current]


def _log(
    row: PlaylistBackground, event: str, actor: AuthUser, comments: str | None, own: bool = False
) -> None:
    row.events.append(
        PlaylistBackgroundEvent(
            workspace_id=row.workspace_id,
            event=event,
            actor=actor.label,
            actor_id=actor.id,
            comments=comments,
            self_approved=own,
        )
    )


def _discard(storage: EvidenceStorage, path: str) -> None:
    try:
        storage.delete(path)
    except StorageError:
        logger.exception("Could not remove the unused picture %s", path)


def add(
    db: Session,
    playlist: Playlist,
    storage: EvidenceStorage,
    *,
    checked: CheckedImage,
    content: bytes,
    basis: RightsBasis,
    source_ref: str,
    attribution_text: str | None,
    actor: AuthUser,
) -> PlaylistBackground:
    """Store a new current picture. It waits for a review before it can be used."""
    workspace_id, playlist_id = playlist.workspace_id, playlist.id
    name = f"{uuid4()}.{_EXTENSIONS[checked.content_type]}"
    path = f"backgrounds/{workspace_id}/{playlist_id}/{name}"
    db.commit()  # give the connection back while storage answers
    try:
        storage.put(path, content, checked.content_type)
    except StorageError as exc:
        _discard(storage, path)  # it may have been written although the call failed
        raise Unavailable("The picture could not be stored. Try again.") from exc

    try:
        db.refresh(playlist, with_for_update=True)
        row = PlaylistBackground(
            workspace_id=workspace_id,
            playlist_id=playlist_id,
            storage_path=path,
            file_name=checked.file_name,
            content_type=checked.content_type,
            size_bytes=checked.size_bytes,
            sha256=checked.sha256,
            width=checked.width,
            height=checked.height,
            basis=basis.value,
            source_ref=source_ref,
            attribution_text=attribution_text,
            use_confirmed=True,
            status=RightsStatus.PENDING_REVIEW.value,
            added_by=actor.label,
            added_by_id=actor.id,
        )
        _log(row, "ADDED", actor, None)
        db.add(row)
        db.flush()
    except Exception:
        db.rollback()
        _discard(storage, path)
        raise
    db.commit()  # if its reply is lost the row may exist, so the file is kept
    db.refresh(row)
    return row


def _lock(db: Session, playlist: Playlist, row: PlaylistBackground) -> None:
    """The playlist first, as everywhere, so a render cannot start from a stale picture."""
    db.refresh(playlist, with_for_update=True)
    db.refresh(row, with_for_update=True)


def decide(
    db: Session,
    playlist: Playlist,
    row: PlaylistBackground,
    decision: str,
    comments: str | None,
    actor: AuthUser,
) -> PlaylistBackground:
    """Approve or refuse it. An approval can be withdrawn later by refusing it."""
    _lock(db, playlist, row)
    newest = newest_background(db, row.workspace_id, row.playlist_id)
    if row.removed_at is not None:
        raise Conflict("This picture was removed.")
    if decision == RightsStatus.APPROVED.value:
        if newest is None or newest.id != row.id:
            raise Conflict("This picture was replaced. Review the new one instead.")
        if row.status != RightsStatus.PENDING_REVIEW.value:
            raise Conflict(f"Only a picture that waits for review can be approved ({row.status}).")
        own = actor.id == row.added_by_id
        # Four eyes, as for tracks (ADR-0016).
        if own and workspaces.member_count(db, row.workspace_id) > 1:
            raise PermissionDenied(
                "You added this picture, so a different reviewer must approve it."
            )
        row.status = RightsStatus.APPROVED.value
        _log(row, "APPROVED", actor, comments, own)
    else:
        if row.status == RightsStatus.REJECTED.value:
            raise Conflict("This picture was already rejected.")
        withdrawn = row.status == RightsStatus.APPROVED.value
        row.status = RightsStatus.REJECTED.value
        _log(row, "REVOKED" if withdrawn else "REJECTED", actor, comments)
    db.commit()
    db.refresh(row)
    return row


def remove(
    db: Session,
    playlist: Playlist,
    row: PlaylistBackground,
    storage: EvidenceStorage | None,
    actor: AuthUser,
) -> PlaylistBackground:
    """Take the picture away, then erase it and every video that shows it. Safe to repeat."""
    _lock(db, playlist, row)
    if row.removed_at is None:
        row.removed_at = utc_now()
        _log(row, "REMOVED", actor, None)
    db.commit()  # from here it cannot be used, even if erasing fails
    if row.erased_at is None:
        done = renders.erase_with_background(db, row, storage)
        try:
            if storage is None:
                raise StorageError("File storage is not configured")
            storage.delete(row.storage_path)
        except StorageError:
            done = False
            logger.exception("Could not erase background %s", row.id)
        if done:
            row.erased_at = utc_now()
            db.commit()
    db.refresh(row)
    return row
