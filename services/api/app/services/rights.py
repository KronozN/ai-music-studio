import logging
from uuid import UUID, uuid4

from ams_core.enums import EvidenceKind, RightsStatus
from ams_core.evidence_files import CheckedFile, storage_path
from ams_core.licences import EvidenceCoverage, LicenceScope
from ams_core.rights_rules import unmet_requirements
from ams_db.models import Approval, LicenseEvidence, MusicLicense, RightsEvent, Track
from sqlalchemy.orm import Session

from app.core.security import AuthUser
from app.schemas import EvidenceCreate, LicenceUpdate, TrackCreate
from app.services import workspaces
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


def _transition(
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


def _latest_submitter_id(track: Track) -> UUID | None:
    for event in reversed(track.events):
        if event.event == "SUBMITTED":
            return event.actor_id
    return None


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


def set_length(db: Session, track: Track, seconds: int) -> Track:
    track.duration_seconds = seconds
    db.commit()
    db.refresh(track)
    return track


def update_licence(
    db: Session, track: Track, scope: LicenceScope, data: LicenceUpdate, actor: AuthUser
) -> Track:
    licence = _licence(track, scope)
    values = data.model_dump()
    values["basis"] = data.basis.value

    changed = [key for key, value in values.items() if getattr(licence, key) != value]
    if not changed:
        return track  # an identical save must not invalidate an approval

    for key in changed:
        setattr(licence, key, values[key])

    note = f"{scope.value.title()} licence changed: {', '.join(changed)}"
    if track.rights_status == RightsStatus.APPROVED.value:
        _transition(track, RightsStatus.PENDING_REVIEW, "INVALIDATED_BY_EDIT", actor, note)
    elif track.rights_status == RightsStatus.REJECTED.value:
        _transition(track, RightsStatus.PENDING, "REOPENED_BY_EDIT", actor, note)
    else:
        _log(track, "RIGHTS_EDITED", actor, note)

    db.commit()
    db.refresh(track)
    return track


def add_evidence(db: Session, track: Track, data: EvidenceCreate, actor: AuthUser) -> Track:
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
        logger.warning("Could not remove orphaned evidence object %s", path, exc_info=True)


def _rollback_quietly(db: Session) -> None:
    """Roll back without letting a second failure hide the original error."""
    try:
        db.rollback()
    except Exception:
        logger.warning("Rollback failed while undoing an evidence upload", exc_info=True)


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


def submit_for_review(db: Session, track: Track, actor: AuthUser) -> Track:
    if track.rights_status != RightsStatus.PENDING.value:
        raise Conflict(
            f"Only PENDING tracks can be submitted for review (current: {track.rights_status})."
        )
    unmet = unmet_requirements(track)
    if unmet:
        raise Conflict("Rights details are incomplete.", unmet)
    _transition(track, RightsStatus.PENDING_REVIEW, "SUBMITTED", actor, None)
    db.commit()
    db.refresh(track)
    return track


def decide(
    db: Session, track: Track, decision: str, actor: AuthUser, comments: str | None
) -> Track:
    if track.rights_status != RightsStatus.PENDING_REVIEW.value:
        raise Conflict(
            f"Only tracks in PENDING_REVIEW can be decided (current: {track.rights_status})."
        )

    submitter_id = _latest_submitter_id(track)
    self_review = submitter_id is not None and submitter_id == actor.id

    if decision == RightsStatus.APPROVED.value:
        # Four eyes: with other members present, the submitter cannot approve their own work.
        # In a solo workspace it is allowed, but recorded as self-approved.
        if self_review and workspaces.member_count(db, track.workspace_id) > 1:
            raise PermissionDenied(
                "You submitted this track for review, so a different reviewer must approve it."
            )
        unmet = unmet_requirements(track)
        if unmet:
            raise Conflict("Cannot approve: requirements are unmet.", unmet)
        _transition(
            track, RightsStatus.APPROVED, "APPROVED", actor, comments, self_approved=self_review
        )
        _decision(track, "APPROVED", actor, comments, self_approved=self_review)
    else:
        _transition(track, RightsStatus.REJECTED, "REJECTED", actor, comments)
        _decision(track, "REJECTED", actor, comments)

    db.commit()
    db.refresh(track)
    return track


def revoke(db: Session, track: Track, actor: AuthUser, reason: str) -> Track:
    """Withdraw an approval. Safe direction, so no four-eyes rule; the reason is mandatory."""
    if track.rights_status != RightsStatus.APPROVED.value:
        raise Conflict(f"Only APPROVED tracks can be revoked (current: {track.rights_status}).")
    _transition(track, RightsStatus.REJECTED, "REVOKED", actor, reason)
    _decision(track, "REVOKED", actor, reason)
    db.commit()
    db.refresh(track)
    return track
