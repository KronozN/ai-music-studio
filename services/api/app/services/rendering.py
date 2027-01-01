from uuid import UUID

from ams_core.audio_quality import AudioVerdict
from ams_core.enums import RightsStatus
from ams_core.rights_rules import unmet_requirements
from ams_db.models import Playlist, PlaylistBackground, PlaylistTrack, Track
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.schemas import Blocker
from app.services import audio_checks
from app.services.errors import Conflict


def list_items(
    db: Session, workspace_id: UUID, playlist_id: UUID
) -> list[tuple[PlaylistTrack, Track]]:
    rows = db.execute(
        select(PlaylistTrack, Track)
        .join(Track, Track.id == PlaylistTrack.track_id)
        .where(
            PlaylistTrack.workspace_id == workspace_id,
            PlaylistTrack.playlist_id == playlist_id,
        )
        .order_by(PlaylistTrack.position, PlaylistTrack.track_id)
    ).all()
    return [(link, track) for link, track in rows]


def add_track(db: Session, playlist: Playlist, track: Track) -> None:
    if track.workspace_id != playlist.workspace_id:
        # Callers load both through scoped lookups, so this is a programming error.
        raise ValueError("track and playlist belong to different workspaces")
    # The same order as the planner and removal: the playlist first, then the track.
    db.refresh(playlist, with_for_update=True)
    db.refresh(track, with_for_update=True)  # it may have been removed a moment ago
    if track.rights_status == RightsStatus.REJECTED.value:
        raise Conflict("Rejected tracks cannot be added to a playlist.")

    already = db.scalar(
        select(PlaylistTrack).where(
            PlaylistTrack.workspace_id == playlist.workspace_id,
            PlaylistTrack.playlist_id == playlist.id,
            PlaylistTrack.track_id == track.id,
        )
    )
    if already is not None:
        raise Conflict("Track is already in this playlist.")

    last = db.scalar(
        select(func.max(PlaylistTrack.position)).where(
            PlaylistTrack.workspace_id == playlist.workspace_id,
            PlaylistTrack.playlist_id == playlist.id,
        )
    )
    db.add(
        PlaylistTrack(
            workspace_id=playlist.workspace_id,
            playlist_id=playlist.id,
            track_id=track.id,
            position=(last or 0) + 1,
        )
    )
    db.commit()


def take_out(db: Session, workspace_id: UUID, playlist_id: UUID, track_id: UUID) -> bool:
    """Remove the link and close the gap. The caller holds the playlist's lock and commits."""
    link = db.scalar(
        select(PlaylistTrack).where(
            PlaylistTrack.workspace_id == workspace_id,
            PlaylistTrack.playlist_id == playlist_id,
            PlaylistTrack.track_id == track_id,
        )
    )
    if link is None:
        return False
    db.delete(link)
    db.flush()  # autoflush is off, so flush before re-reading
    for index, (item, _track) in enumerate(list_items(db, workspace_id, playlist_id), start=1):
        item.position = index
    return True


def remove_track(db: Session, workspace_id: UUID, playlist_id: UUID, track_id: UUID) -> bool:
    db.execute(
        select(Playlist.id)
        .where(Playlist.workspace_id == workspace_id, Playlist.id == playlist_id)
        .with_for_update()
    )
    if not take_out(db, workspace_id, playlist_id, track_id):
        return False
    db.commit()
    return True


def newest_background(
    db: Session, workspace_id: UUID, playlist_id: UUID
) -> PlaylistBackground | None:
    """The newest picture, even if it was removed: an older one never comes back by itself."""
    return db.scalar(
        select(PlaylistBackground)
        .where(
            PlaylistBackground.workspace_id == workspace_id,
            PlaylistBackground.playlist_id == playlist_id,
        )
        .order_by(PlaylistBackground.id.desc())
        .limit(1)
        # Never an older copy from this session: it may have been refused a moment ago.
        .execution_options(populate_existing=True)
    )


def _background_problem(db: Session, workspace_id: UUID, playlist_id: UUID) -> str | None:
    picture = newest_background(db, workspace_id, playlist_id)
    if picture is None or picture.removed_at is not None:
        return None  # the plain background
    if picture.status == RightsStatus.REJECTED.value:
        return "The background picture was rejected. Add another one or remove it."
    if picture.status != RightsStatus.APPROVED.value:
        return "The background picture has not been approved yet."
    return None


def _audio_problem(db: Session, track: Track) -> str | None:
    if track.audio is None:
        return "has no audio file."
    report = audio_checks.report(db, track, track.audio.id)
    if report is None:
        return "the audio has not been checked yet. Open the track to check it."
    if report.verdict is AudioVerdict.FAILED:
        return "the audio check failed. Replace the audio file."
    return None


def render_blockers(db: Session, workspace_id: UUID, playlist_id: UUID) -> list[Blocker]:
    """The gate for rights and sound audio. An empty list means the playlist may be rendered."""
    items = list_items(db, workspace_id, playlist_id)
    if not items:
        return [Blocker(reason="Playlist has no tracks.")]

    blockers: list[Blocker] = []
    recordings: dict[str, str] = {}  # each recording and the first track that has it
    for link, track in items:
        label = f"'{track.title}' (position {link.position})"
        status = track.effective_rights_status
        if status != RightsStatus.APPROVED.value:
            blockers.append(
                Blocker(
                    track_id=track.id,
                    title=track.title,
                    position=link.position,
                    reason=f"{label}: rights status is {status}.",
                )
            )
            continue
        # Defence in depth: an APPROVED status must still satisfy the checklist today.
        problems = list(unmet_requirements(track))
        if audio_problem := _audio_problem(db, track):
            problems.append(audio_problem)
        elif (first := recordings.setdefault(track.audio.sha256, label)) != label:
            problems.append(f"has the same recording as {first}. Remove one of them.")
        for problem in problems:
            blockers.append(
                Blocker(
                    track_id=track.id,
                    title=track.title,
                    position=link.position,
                    reason=f"{label}: {problem}",
                )
            )
    if picture_problem := _background_problem(db, workspace_id, playlist_id):
        blockers.append(Blocker(reason=picture_problem))
    return blockers
