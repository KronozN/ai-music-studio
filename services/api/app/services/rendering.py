from uuid import UUID

from ams_core.enums import RenderType, RightsStatus
from ams_core.rights_rules import unmet_requirements
from ams_db.models import Playlist, PlaylistTrack, RenderRequest, Track
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import AuthUser
from app.schemas import Blocker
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


def render_blockers(db: Session, workspace_id: UUID, playlist_id: UUID) -> list[Blocker]:
    """The rights gate. An empty list means the playlist may be rendered."""
    items = list_items(db, workspace_id, playlist_id)
    if not items:
        return [Blocker(reason="Playlist has no tracks.")]

    blockers: list[Blocker] = []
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
        for problem in unmet_requirements(track):
            blockers.append(
                Blocker(
                    track_id=track.id,
                    title=track.title,
                    position=link.position,
                    reason=f"{label}: {problem}",
                )
            )
    return blockers


def create_render_request(
    db: Session, playlist: Playlist, render_type: RenderType, actor: AuthUser
) -> RenderRequest:
    blockers = render_blockers(db, playlist.workspace_id, playlist.id)
    if blockers:
        raise Conflict("Playlist is not cleared for rendering.", [b.reason for b in blockers])

    manifest = []
    for link, track in list_items(db, playlist.workspace_id, playlist.id):
        approvals = [a for a in track.approvals if a.decision == "APPROVED"]
        last = approvals[-1] if approvals else None
        manifest.append(
            {
                "track_id": str(track.id),
                "title": track.title,
                "position": link.position,
                "approval_id": last.id if last else None,
                "self_approved": bool(last.self_approved) if last else False,
            }
        )

    request = RenderRequest(
        workspace_id=playlist.workspace_id,
        playlist_id=playlist.id,
        render_type=render_type.value,
        status="QUEUED",
        manifest=manifest,
        requested_by=actor.label,
        requested_by_id=actor.id,
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return request
