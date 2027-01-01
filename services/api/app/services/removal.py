"""Taking a track out of the library for good (ADR-0026)."""

import logging

from ams_core.enums import RemovalReason, RightsStatus
from ams_db.models import Playlist, PlaylistTrack, Track
from ams_db.models.common import utc_now
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthUser
from app.repositories import tracks as repo
from app.services import rendering, renders, rights
from app.services.errors import Conflict
from app.services.storage import EvidenceStorage, StorageError

logger = logging.getLogger(__name__)


def also_used_by(db: Session, track: Track) -> list[str]:
    """Titles of other tracks in the library that hold the same recording."""
    if track.audio is None:
        return []
    others = repo.others_with_recording(db, track.workspace_id, track.audio.sha256, track.id)
    return [other.title for other in others]


def _playlists_of(db: Session, track: Track):
    return select(PlaylistTrack.playlist_id).where(
        PlaylistTrack.workspace_id == track.workspace_id, PlaylistTrack.track_id == track.id
    )


def _lock_all(db: Session, track: Track) -> list[Track] | None:
    """Lock the recording, the track's playlists, then every track with that recording.

    Returns the other tracks, or None if something changed while waiting for the locks.
    """
    sha256 = track.audio.sha256 if track.audio else None
    if sha256:
        repo.lock_recording(db, track.workspace_id, sha256)
    locked = db.scalars(
        select(Playlist.id)
        .where(
            Playlist.workspace_id == track.workspace_id, Playlist.id.in_(_playlists_of(db, track))
        )
        .order_by(Playlist.id)
        .with_for_update()
    ).all()
    others = repo.others_with_recording(db, track.workspace_id, sha256, track.id) if sha256 else []
    for each in sorted([track, *others], key=lambda t: t.id):
        db.refresh(each, with_for_update=True)
    if (track.audio.sha256 if track.audio else None) != sha256:
        return None
    if set(db.scalars(_playlists_of(db, track))) - set(locked):
        return None
    return [o for o in others if o.removed_at is None and o.audio and o.audio.sha256 == sha256]


def _take_out_of_library(
    db: Session, track: Track, reason: RemovalReason, note: str | None, actor: AuthUser
) -> None:
    for _ in range(3):
        others = _lock_all(db, track)
        if others is not None:
            break
        db.rollback()
    else:
        raise Conflict("This track is being changed right now. Try again.")
    if track.removed_at is not None:
        db.commit()  # someone else removed it first, and their record stands
        return

    for playlist_id in db.scalars(_playlists_of(db, track)).all():
        rendering.take_out(db, track.workspace_id, playlist_id, track.id)
    track.removed_at = utc_now()
    track.removed_by = actor.label
    track.removed_by_id = actor.id
    track.removal_reason = reason.value
    track.removal_note = note
    # REJECTED as well, so that everything that refuses rejected tracks refuses this one.
    text = f"{reason.value}: {note}" if note else reason.value
    rights.transition(track, RightsStatus.REJECTED, "REMOVED", actor, text)

    if reason is RemovalReason.COPYRIGHT:
        # The claim is about the recording, so no other track may go on using it.
        for other in others:
            if other.rights_status != RightsStatus.REJECTED.value:
                why = (
                    f"The same recording was removed over copyright with \u201c{track.title}\u201d."
                )
                rights.transition(other, RightsStatus.REJECTED, "RECORDING_REMOVED", actor, why)
    # From here nobody can reach the track, even if erasing its files fails.
    db.commit()


def _erase(db: Session, track: Track, storage: EvidenceStorage | None) -> bool:
    """Try every file, so that one that cannot be erased does not protect the others."""
    done = True
    for asset in track.audio_files:
        try:
            if storage is None:
                raise StorageError("File storage is not configured")
            storage.delete(asset.storage_path)
        except StorageError:
            done = False
            logger.exception("Could not erase %s of removed track %s", asset.id, track.id)
    # Videos made with the track contain its music too.
    return renders.erase_with(db, track, storage) and done


def remove(
    db: Session,
    track: Track,
    storage: EvidenceStorage | None,
    reason: RemovalReason,
    note: str | None,
    actor: AuthUser,
) -> Track:
    """Remove the track, then erase its files. Safe to repeat if erasing failed."""
    if track.removed_at is None:
        _take_out_of_library(db, track, reason, note, actor)
    if track.audio_erased_at is None and _erase(db, track, storage):
        track.audio_erased_at = utc_now()
        db.commit()
    return track
