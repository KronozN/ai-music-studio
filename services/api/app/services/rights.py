import logging
from uuid import UUID, uuid4

from ams_core.enums import EvidenceKind, RightsStatus
from ams_core.evidence_files import CheckedFile, storage_path
from ams_core.licences import EvidenceCoverage, LicenceScope
from ams_core.rights_rules import unmet_requirements
from ams_db.models import (
    Approval,
    LicenseEvidence,
    MediaAsset,
    MusicLicense,
    RightsEvent,
    Track,
)
from sqlalchemy.orm import Session

from app.core.security import AuthUser
from app.repositories import tracks as repo
from app.schemas import EvidenceCreate, LicenceUpdate, TrackCreate
from app.services import workspaces
from app.services.audio_files import EXTENSIONS, CheckedAudio
from app.services.audio_tags import read_tags
from app.services.errors import Conflict, PermissionDenied, Unavailable
from app.services.storage import EvidenceStorage, StorageError

logger = logging.getLogger(__name__)


def _record(
    track: Track,
    event: str,
    from_status: str | None,
    to_status: str,
    actor: AuthUser,
    comments: str | None,
    self_approved: bool = False,
) -> None:
    track.events.append(
        RightsEvent(
            workspace_id=track.workspace_id,
            event=event,
            from_status=from_status,
            to_status=to_status,
            actor=actor.label,
            actor_id=actor.id,
            comments=comments,
            self_approved=self_approved,
        )
    )


def transition(
    track: Track,
    to_status: RightsStatus,
    event: str,
    actor: AuthUser,
    comments: str | None,
    self_approved: bool = False,
) -> None:
    _record(track, event, track.rights_status, to_status.value, actor, comments, self_approved)
    track.rights_status = to_status.value


def _log(track: Track, event: str, actor: AuthUser, comments: str | None) -> None:
    """Audit entry that does not change the status."""
    _record(track, event, track.rights_status, track.rights_status, actor, comments)


def _record_edit(track: Track, event: str, actor: AuthUser, note: str) -> None:
    """A change to what was reviewed: an approval no longer holds, and a rejection reopens."""
    if track.rights_status == RightsStatus.APPROVED.value:
        transition(track, RightsStatus.PENDING_REVIEW, "INVALIDATED_BY_EDIT", actor, note)
    elif track.rights_status == RightsStatus.REJECTED.value:
        transition(track, RightsStatus.PENDING, "REOPENED_BY_EDIT", actor, note)
    else:
        _log(track, event, actor, note)


def _decision(
    track: Track,
    decision: str,
    actor: AuthUser,
    comments: str | None,
    self_approved: bool = False,
) -> None:
    track.approvals.append(
        Approval(
            workspace_id=track.workspace_id,
            decision=decision,
            decided_by=actor.label,
            decided_by_id=actor.id,
            comments=comments,
            self_approved=self_approved,
        )
    )


_CHANGES = {"RIGHTS_EDITED", "AUDIO_ADDED", "INVALIDATED_BY_EDIT"}


def _contributor_ids(track: Track) -> set[UUID | None]:
    """Who made what is now under review: the last submitter, and anyone who edited it since."""
    people: set[UUID | None] = set()
    for event in reversed(track.events):
        if event.event == "SUBMITTED":
            people.add(event.actor_id)
            break
        if event.event in _CHANGES:
            people.add(event.actor_id)
    return people


def _new_licence(workspace_id: UUID, scope: LicenceScope) -> MusicLicense:
    return MusicLicense(
        workspace_id=workspace_id,
        scope=scope.value,
        basis="UNKNOWN",
        attribution_required=False,
        territory="WORLDWIDE",
    )


def _licence(track: Track, scope: LicenceScope) -> MusicLicense:
    for item in track.licences:
        if item.scope == scope.value:
            return item
    item = _new_licence(track.workspace_id, scope)
    track.licences.append(item)
    return item


def create_track(db: Session, workspace_id: UUID, data: TrackCreate, actor: AuthUser) -> Track:
    track = Track(
        workspace_id=workspace_id,
        title=data.title,
        source_type=data.source_type.value,
        artist_or_provider=data.artist_or_provider,
        source_url=str(data.source_url) if data.source_url else None,
        duration_seconds=data.duration_seconds,
        rights_status=RightsStatus.PENDING.value,
        licences=[_new_licence(workspace_id, scope) for scope in LicenceScope],
    )
    _record(track, "CREATED", None, RightsStatus.PENDING.value, actor, None)
    db.add(track)
    db.commit()
    db.refresh(track)
    return track


def _lock(db: Session, track: Track) -> None:
    """Hold the track and read it again, so a change made meanwhile is never overwritten."""
    db.refresh(track, with_for_update=True)
    if track.removed_at is not None:
        raise Conflict("This track was removed.")


def refuse_removed_recording(db: Session, workspace_id: UUID, sha256: str) -> None:
    """A recording taken out over copyright must not come back under another title."""
    if repo.removed_over_copyright(db, workspace_id, sha256):
        raise Conflict(
            "This recording was removed from your library because of a copyright problem, "
            "so it cannot be added again."
        )


def unmet(db: Session, track: Track) -> list[str]:
    """Everything that stops this track from being submitted or approved."""
    problems = unmet_requirements(track)
    if track.audio and repo.removed_over_copyright(db, track.workspace_id, track.audio.sha256):
        removed = (
            "Audio: this recording was removed over a copyright problem. "
            "Replace the audio or remove this track."
        )
        problems = [removed, *problems]
    return problems


def set_length(db: Session, track: Track, seconds: int) -> Track:
    _lock(db, track)  # an upload may have just finished
    if track.has_audio:
        raise Conflict("This track's length comes from its audio file.")
    track.duration_seconds = seconds
    db.commit()
    db.refresh(track)
    return track


def update_licence(
    db: Session, track: Track, scope: LicenceScope, data: LicenceUpdate, actor: AuthUser
) -> Track:
    _lock(db, track)
    licence = _licence(track, scope)
    values = data.model_dump()
    values["basis"] = data.basis.value

    changed = [key for key, value in values.items() if getattr(licence, key) != value]
    if not changed:
        return track  # an identical save must not invalidate an approval

    for key in changed:
        setattr(licence, key, values[key])

    note = f"{scope.value.title()} licence changed: {', '.join(changed)}"
    _record_edit(track, "RIGHTS_EDITED", actor, note)

    db.commit()
    db.refresh(track)
    return track


def add_evidence(db: Session, track: Track, data: EvidenceCreate, actor: AuthUser) -> Track:
    _lock(db, track)
    track.evidence.append(
        LicenseEvidence(
            workspace_id=track.workspace_id,
            applies_to=data.applies_to.value,
            kind=data.kind.value,
            description=data.description,
            reference=data.reference,
            added_by=actor.label,
            added_by_id=actor.id,
        )
    )
    _log(
        track,
        "EVIDENCE_ADDED",
        actor,
        f"{data.applies_to.value} / {data.kind.value}: {data.description}",
    )
    db.commit()
    db.refresh(track)
    return track


def _discard(storage: EvidenceStorage, path: str) -> None:
    try:
        storage.delete(path)
    except Exception:
        logger.warning("Could not remove orphaned object %s", path, exc_info=True)


def _rollback_quietly(db: Session) -> None:
    """Roll back without letting a second failure hide the original error."""
    try:
        db.rollback()
    except Exception:
        logger.warning("Rollback failed while undoing an upload", exc_info=True)


def add_evidence_file(
    db: Session,
    track: Track,
    storage: EvidenceStorage,
    *,
    applies_to: EvidenceCoverage,
    kind: EvidenceKind,
    description: str,
    reference: str | None,
    checked: CheckedFile,
    content: bytes,
    actor: AuthUser,
) -> Track:
    path = storage_path(track.workspace_id, track.id, uuid4(), checked.content_type)
    try:
        storage.put(path, content, checked.content_type)
    except StorageError as exc:
        # The object may exist even though the call failed (for example a
        # timeout after the store wrote it). The path is a fresh UUID, so
        # removing it is safe.
        _discard(storage, path)
        raise Unavailable("The file could not be stored. Try again.") from exc

    try:
        _lock(db, track)  # it may have been removed during the transfer
        track.evidence.append(
            LicenseEvidence(
                workspace_id=track.workspace_id,
                applies_to=applies_to.value,
                kind=kind.value,
                description=description,
                reference=reference,
                storage_path=path,
                file_name=checked.file_name,
                content_type=checked.content_type,
                size_bytes=checked.size_bytes,
                sha256=checked.sha256,
                added_by=actor.label,
                added_by_id=actor.id,
            )
        )
        _log(
            track,
            "EVIDENCE_ADDED",
            actor,
            f"{applies_to.value} / {kind.value}: {description} (file: {checked.file_name})",
        )
        db.flush()  # surface rejected rows here, while nothing can have been committed
    except Exception:
        _rollback_quietly(db)
        _discard(storage, path)
        raise

    try:
        db.commit()
    except Exception:
        # The commit may have succeeded even though its reply was lost. Keep the file:
        # an unused object is recoverable, but a saved row without its file is not.
        _rollback_quietly(db)
        logger.exception("Evidence commit outcome unknown; keeping stored object %s", path)
        raise
    db.refresh(track)
    return track


def add_audio(
    db: Session,
    track: Track,
    storage: EvidenceStorage,
    *,
    checked: CheckedAudio,
    content: bytes,
    actor: AuthUser,
) -> Track:
    """Store a new current audio file. Rights are approved for a recording, so it needs a review."""
    if track.audio and track.audio.sha256 == checked.sha256:
        return track  # the same file must not invalidate an approval

    tags = read_tags(content)
    path = f"audio/{track.workspace_id}/{track.id}/{uuid4()}{EXTENSIONS[checked.content_type]}"
    db.commit()  # give the connection back: a slow transfer must not hold it
    try:
        storage.put(path, content, checked.content_type)
    except StorageError as exc:
        _discard(storage, path)
        raise Unavailable("The file could not be stored. Try again.") from exc

    try:
        # The upload can take minutes. Read the status again, so that an approval given
        # meanwhile does not cover a file its reviewer never heard.
        repo.lock_recording(db, track.workspace_id, checked.sha256)
        _lock(db, track)
        refuse_removed_recording(db, track.workspace_id, checked.sha256)
        if track.audio and track.audio.sha256 == checked.sha256:
            db.commit()  # the same file arrived twice at once; the other upload won
            _discard(storage, path)
            return track
        track.audio_files.append(
            MediaAsset(
                workspace_id=track.workspace_id,
                storage_path=path,
                file_name=checked.file_name,
                content_type=checked.content_type,
                size_bytes=checked.size_bytes,
                sha256=checked.sha256,
                duration_ms=checked.duration_ms,
                sample_rate=checked.sample_rate,
                channels=checked.channels,
                tags=tags,
                added_by=actor.label,
                added_by_id=actor.id,
            )
        )
        track.duration_seconds = max(1, round(checked.duration_ms / 1000))
        _record_edit(track, "AUDIO_ADDED", actor, f"Audio file: {checked.file_name}")
        db.flush()
    except Exception:
        _rollback_quietly(db)
        _discard(storage, path)
        raise

    try:
        db.commit()
    except Exception:
        # As for evidence: the row may have been saved, so keep the file.
        _rollback_quietly(db)
        logger.exception("Audio commit outcome unknown; keeping stored object %s", path)
        raise
    db.refresh(track)
    return track


def submit_for_review(db: Session, track: Track, actor: AuthUser) -> Track:
    _lock(db, track)
    if track.rights_status != RightsStatus.PENDING.value:
        raise Conflict(
            f"Only PENDING tracks can be submitted for review (current: {track.rights_status})."
        )
    if problems := unmet(db, track):
        raise Conflict("Rights details are incomplete.", problems)
    transition(track, RightsStatus.PENDING_REVIEW, "SUBMITTED", actor, None)
    db.commit()
    db.refresh(track)
    return track


def decide(
    db: Session,
    track: Track,
    decision: str,
    actor: AuthUser,
    comments: str | None,
    audio_id: int | None = None,
) -> Track:
    """audio_id names the recording the reviewer had in front of them."""
    _lock(db, track)
    if track.rights_status != RightsStatus.PENDING_REVIEW.value:
        raise Conflict(
            f"Only tracks in PENDING_REVIEW can be decided (current: {track.rights_status})."
        )

    if audio_id != (track.audio.id if track.audio else None):
        raise Conflict("The audio changed after you opened this track. Listen again, then decide.")

    self_review = actor.id in _contributor_ids(track)

    if decision == RightsStatus.APPROVED.value:
        # Four eyes: with other members present, nobody can approve their own work.
        # In a solo workspace it is allowed, but recorded as self-approved.
        if self_review and workspaces.member_count(db, track.workspace_id) > 1:
            raise PermissionDenied(
                "You submitted or changed this track, so a different reviewer must approve it."
            )
        if problems := unmet(db, track):
            raise Conflict("Cannot approve: requirements are unmet.", problems)
        transition(
            track, RightsStatus.APPROVED, "APPROVED", actor, comments, self_approved=self_review
        )
        _decision(track, "APPROVED", actor, comments, self_approved=self_review)
    else:
        transition(track, RightsStatus.REJECTED, "REJECTED", actor, comments)
        _decision(track, "REJECTED", actor, comments)

    db.commit()
    db.refresh(track)
    return track


def revoke(db: Session, track: Track, actor: AuthUser, reason: str) -> Track:
    """Withdraw an approval. Safe direction, so no four-eyes rule; the reason is mandatory."""
    _lock(db, track)
    if track.rights_status != RightsStatus.APPROVED.value:
        raise Conflict(f"Only APPROVED tracks can be revoked (current: {track.rights_status}).")
    transition(track, RightsStatus.REJECTED, "REVOKED", actor, reason)
    _decision(track, "REVOKED", actor, reason)
    db.commit()
    db.refresh(track)
    return track
