from uuid import UUID

from ams_core.enums import RightsStatus
from ams_core.rights_rules import unmet_requirements
from sqlalchemy.orm import Session

from app.core.security import AuthUser
from app.models import RightsEvent, RightsEvidence, Track, TrackRights
from app.schemas import EvidenceCreate, RightsUpdate, TrackCreate
from app.services import workspaces
from app.services.errors import Conflict, PermissionDenied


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


def _latest_submitter_id(track: Track) -> UUID | None:
    for event in reversed(track.events):
        if event.event == "SUBMITTED":
            return event.actor_id
    return None


def create_track(db: Session, workspace_id: UUID, data: TrackCreate, actor: AuthUser) -> Track:
    track = Track(
        workspace_id=workspace_id,
        title=data.title,
        source_type=data.source_type.value,
        artist_or_provider=data.artist_or_provider,
        source_url=str(data.source_url) if data.source_url else None,
        duration_seconds=data.duration_seconds,
        rights_status=RightsStatus.PENDING.value,
        rights=TrackRights(
            workspace_id=workspace_id,
            composition_basis="UNKNOWN",
            recording_basis="UNKNOWN",
            attribution_required=False,
        ),
    )
    _record(track, "CREATED", None, RightsStatus.PENDING.value, actor, None)
    db.add(track)
    db.commit()
    db.refresh(track)
    return track


def update_rights(db: Session, track: Track, data: RightsUpdate, actor: AuthUser) -> Track:
    r = track.rights
    values = data.model_dump()
    values["composition_basis"] = data.composition_basis.value
    values["recording_basis"] = data.recording_basis.value

    changed = [k for k, v in values.items() if getattr(r, k) != v]
    if not changed:
        return track  # an identical save must not invalidate an approval

    for key in changed:
        setattr(r, key, values[key])

    note = f"Changed: {', '.join(changed)}"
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
        RightsEvidence(
            workspace_id=track.workspace_id,
            kind=data.kind.value,
            description=data.description,
            reference=data.reference,
            added_by=actor.label,
            added_by_id=actor.id,
        )
    )
    _log(track, "EVIDENCE_ADDED", actor, f"{data.kind.value}: {data.description}")
    db.commit()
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
    else:
        _transition(track, RightsStatus.REJECTED, "REJECTED", actor, comments)

    db.commit()
    db.refresh(track)
    return track
