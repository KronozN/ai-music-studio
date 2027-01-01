"""Requesting, reading and erasing videos. The worker makes them (ADR-0028)."""

import logging
from collections.abc import Sequence
from uuid import UUID, uuid4

from ams_core.audio_quality import level_gain_db
from ams_core.enums import RemovalReason, RenderType, RightsStatus
from ams_core.jobs import JobKind, JobStatus, StageStatus
from ams_db.jobs import completed_steps
from ams_db.models import (
    Approval,
    JobStage,
    MediaAsset,
    Playlist,
    PlaylistBackground,
    ProductionJob,
    RenderRequest,
    Track,
)
from ams_db.models.common import utc_now
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.security import AuthUser
from app.services import audio_checks
from app.services.errors import Conflict, Unavailable
from app.services.rendering import list_items, newest_background, render_blockers
from app.services.storage import EvidenceStorage, StorageError

logger = logging.getLogger(__name__)

LINK_SECONDS = 2 * 3600  # as long as storage allows for the upload link
MAX_TRACKS = 50
MAX_MINUTES = 120
_UNFINISHED = (JobStatus.PENDING.value, JobStatus.PROCESSING.value)
_MAY_REPEAT = (JobStatus.FAILED.value, JobStatus.CANCELLED.value, JobStatus.REJECTED.value)


def _manifest(db: Session, playlist: Playlist) -> list[dict]:
    """Exactly what the video will contain, or a Conflict that lists what is in the way."""
    blockers = render_blockers(db, playlist.workspace_id, playlist.id)
    if blockers:
        raise Conflict("Playlist is not cleared for rendering.", [b.reason for b in blockers])

    manifest = []
    for link, track in list_items(db, playlist.workspace_id, playlist.id):
        approvals = [a for a in track.approvals if a.decision == "APPROVED"]
        last = approvals[-1] if approvals else None
        report = audio_checks.report(db, track, track.audio.id)
        manifest.append(
            {
                "track_id": str(track.id),
                "title": track.title,
                "position": link.position,
                "approval_id": last.id if last else None,
                "self_approved": bool(last.self_approved) if last else False,
                "audio_id": track.audio.id,
                "duration_ms": report.decoded_ms,
                "gain_db": level_gain_db(report.loudness_lufs, report.true_peak_dbtp),
            }
        )
    minutes = sum(item["duration_ms"] for item in manifest) / 60_000
    if len(manifest) > MAX_TRACKS or minutes > MAX_MINUTES:
        raise Conflict(f"A video can hold up to {MAX_TRACKS} tracks and {MAX_MINUTES} minutes.")
    return manifest


def _picture(db: Session, playlist: Playlist) -> PlaylistBackground | None:
    newest = newest_background(db, playlist.workspace_id, playlist.id)
    return None if newest is None or newest.removed_at is not None else newest


def _same_video(
    db: Session, playlist: Playlist, manifest: list[dict], picture: PlaylistBackground | None
) -> str | None:
    """The playlist that already has a video of the same recordings in the same order.

    Only the playlist itself may show them again, with another picture.

    A preview that failed, was cancelled or was rejected may be made again, and so may one that
    can no longer be watched.
    """
    earlier = db.execute(
        select(RenderRequest, Playlist.name)
        .join(ProductionJob, ProductionJob.id == RenderRequest.job_id)
        .join(Playlist, Playlist.id == RenderRequest.playlist_id)
        .where(
            RenderRequest.workspace_id == playlist.workspace_id,
            RenderRequest.withdrawn_at.is_(None),
            ProductionJob.status.not_in(_MAY_REPEAT),
            func.jsonb_array_length(RenderRequest.manifest) == len(manifest),
        )
        .order_by(RenderRequest.created_at.desc())
    ).all()
    lists = [manifest, *(request.manifest for request, _ in earlier)]
    files = {item["audio_id"] for items in lists for item in items}
    found = db.execute(
        select(MediaAsset.id, MediaAsset.sha256).where(
            MediaAsset.workspace_id == playlist.workspace_id, MediaAsset.id.in_(files)
        )
    )
    recording = {audio_id: sha256 for audio_id, sha256 in found}

    def recordings(items: list[dict]) -> list[str]:
        return [recording[item["audio_id"]] for item in items]

    wanted = recordings(manifest)
    for request, name in earlier:
        if recordings(request.manifest) != wanted or _approval_withdrawn(db, request):
            continue
        shown = _background(db, request)
        same_picture = (shown and shown.sha256) == (picture and picture.sha256)
        if same_picture or request.playlist_id != playlist.id:
            return name
    return None


def _background(db: Session, request: RenderRequest) -> PlaylistBackground | None:
    return db.scalar(
        select(PlaylistBackground).where(
            PlaylistBackground.workspace_id == request.workspace_id,
            PlaylistBackground.id == request.background_id,
        )
    )


def create(
    db: Session,
    playlist: Playlist,
    render_type: RenderType,
    storage: EvidenceStorage,
    actor: AuthUser,
) -> RenderRequest:
    manifest = _manifest(db, playlist)
    if render_type is not RenderType.PREVIEW:
        raise Conflict("Final videos cannot be made yet. Make a preview instead.")

    tracks = [track for _, track in list_items(db, playlist.workspace_id, playlist.id)]
    files = {str(track.audio.id): track.audio.storage_path for track in tracks}
    picture = _picture(db, playlist)
    picture_id, picture_path = (picture.id, picture.storage_path) if picture else (None, None)
    path = f"renders/{playlist.workspace_id}/{playlist.id}/{uuid4()}.mp4"
    db.commit()  # give the connection back while storage answers
    try:
        links = {
            "audio": {key: storage.signed_url(file, LINK_SECONDS) for key, file in files.items()},
            "video": storage.signed_upload_url(path),
        }
        if picture_path:
            links["background"] = storage.signed_url(picture_path, LINK_SECONDS)
    except StorageError as exc:
        raise Unavailable("The preview could not be started. Try again.") from exc

    # The same order as removal: the playlist first, then the tracks by id.
    db.refresh(playlist, with_for_update=True)
    for track in sorted(tracks, key=lambda t: t.id):
        db.refresh(track, with_for_update=True)
    picture = _picture(db, playlist)
    if _manifest(db, playlist) != manifest or (picture and picture.id) != picture_id:
        raise Conflict("The playlist was changed a moment ago. Try again.")
    running = select(ProductionJob.id).where(
        ProductionJob.workspace_id == playlist.workspace_id,
        ProductionJob.playlist_id == playlist.id,
        ProductionJob.kind == JobKind.RENDER_PREVIEW.value,
        ProductionJob.status.in_(_UNFINISHED),
    )
    if db.scalar(running.limit(1)) is not None:
        raise Conflict("A preview of this playlist is already being made.")

    if (name := _same_video(db, playlist, manifest, picture)) is not None:
        raise Conflict(
            f"A preview with exactly these recordings already exists in \u201c{name}\u201d. "
            "Add, remove or replace a track to make a different one, or change the picture there."
        )

    job = ProductionJob(
        workspace_id=playlist.workspace_id,
        playlist_id=playlist.id,
        kind=JobKind.RENDER_PREVIEW.value,
        idempotency_key=f"render:{uuid4()}",
        cost_cap_aud=0,
        requested_by=actor.label,
        requested_by_id=actor.id,
    )
    db.add(job)
    db.flush()
    request = RenderRequest(
        workspace_id=playlist.workspace_id,
        playlist_id=playlist.id,
        render_type=render_type.value,
        status="QUEUED",
        manifest=manifest,
        requested_by=actor.label,
        requested_by_id=actor.id,
        job_id=job.id,
        storage_path=path,
        links=links,
        background_id=picture_id,
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return request


def _approval_withdrawn(db: Session, request: RenderRequest) -> bool:
    """Whether a track or the picture was removed or refused after the approval relied on here.

    The track's status alone is not enough: editing a rejected track opens it for review again.
    """
    picture = _background(db, request)
    if picture is not None and (
        picture.removed_at is not None or picture.status == RightsStatus.REJECTED.value
    ):
        return True
    relied_on = {UUID(i["track_id"]): i["approval_id"] or 0 for i in request.manifest}
    gone = select(Track.id).where(
        Track.workspace_id == request.workspace_id,
        Track.id.in_(relied_on),
        or_(Track.removed_at.is_not(None), Track.rights_status == RightsStatus.REJECTED.value),
    )
    if db.scalar(gone.limit(1)) is not None:
        return True
    refusals = db.execute(
        select(Approval.track_id, Approval.id).where(
            Approval.workspace_id == request.workspace_id,
            Approval.track_id.in_(relied_on),
            Approval.decision != "APPROVED",
        )
    )
    return any(refusal > relied_on[track_id] for track_id, refusal in refusals)


def video(db: Session, request: RenderRequest, storage: EvidenceStorage) -> bytes | None:
    """The finished video, or None if there is none."""
    if request.job is None or "render" not in completed_steps(request.job):
        return None
    if not request.storage_path.startswith(
        f"renders/{request.workspace_id}/{request.playlist_id}/"
    ):
        return None  # defence in depth: only ever serve a file of this playlist
    if request.withdrawn_at is not None or _approval_withdrawn(db, request):
        raise Conflict("A track or the picture in this video was rejected or removed.")
    path = request.storage_path
    db.commit()  # give the connection back: a slow transfer must not hold it
    try:
        return storage.get(path)
    except StorageError as exc:
        logger.error("Video download failed for render %s: %s", request.id, exc)
        raise Unavailable("The video could not be retrieved. Try again.") from exc


def erase_with(db: Session, track: Track, storage: EvidenceStorage | None) -> bool:
    """Withdraw and erase every video that contains this removed track.

    False if one could not be erased. It cannot be watched any more, even so.
    """
    audio_ids = [a.id for a in track.audio_files]
    if track.removal_reason == RemovalReason.COPYRIGHT.value:
        # The claim is about the recording, whichever track it was used from.
        same = select(MediaAsset.id).where(
            MediaAsset.workspace_id == track.workspace_id,
            MediaAsset.sha256.in_([a.sha256 for a in track.audio_files]),
        )
        audio_ids = list(db.scalars(same))
    if not audio_ids:
        return True
    contains = or_(*[RenderRequest.manifest.contains([{"audio_id": i}]) for i in audio_ids])
    found = db.scalars(
        select(RenderRequest).where(
            RenderRequest.workspace_id == track.workspace_id,
            RenderRequest.storage_path.is_not(None),
            contains,
        )
    ).all()
    return _erase(db, found, storage)


def erase_with_background(
    db: Session, picture: PlaylistBackground, storage: EvidenceStorage | None
) -> bool:
    """The same for every video that shows this removed picture."""
    found = db.scalars(
        select(RenderRequest).where(
            RenderRequest.workspace_id == picture.workspace_id,
            RenderRequest.storage_path.is_not(None),
            RenderRequest.background_id == picture.id,
        )
    ).all()
    return _erase(db, found, storage)


def _erase(db: Session, found: Sequence[RenderRequest], storage: EvidenceStorage | None) -> bool:
    for request in found:
        request.withdrawn_at = request.withdrawn_at or utc_now()
    db.commit()
    if storage is None:
        return not found

    done = True
    for request in found:
        # The worker may be saving this video right now, so erase it when that has ended.
        busy = select(JobStage.id).where(
            JobStage.workspace_id == request.workspace_id,
            JobStage.job_id == request.job_id,
            JobStage.status == StageStatus.PROCESSING.value,
        )
        in_use = db.scalar(busy.limit(1)) is not None
        try:
            storage.delete(request.storage_path)
        except StorageError:
            done = False
            logger.exception("Could not erase the video of render %s", request.id)
        done = done and not in_use
    return done
