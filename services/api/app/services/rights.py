from datetime import date

from sqlalchemy.orm import Session

from app.enums import RightsStatus, SourceType
from app.models import RightsEvent, RightsEvidence, Track, TrackRights
from app.schemas import EvidenceCreate, RightsUpdate, TrackCreate
from app.services.errors import Conflict

TERMS_REQUIRED = {SourceType.AI_GENERATED.value, SourceType.LICENSED.value}


def unmet_requirements(track: Track, today: date | None = None) -> list[str]:
    """Everything still missing before this track may be approved. Empty list = complete."""
    today = today or date.today()
    r = track.rights
    if r is None:
        return ["Rights details have not been recorded."]

    unmet: list[str] = []
    if r.composition_basis == "UNKNOWN":
        unmet.append("Composition rights basis is unknown.")
    if r.recording_basis == "UNKNOWN":
        unmet.append("Recording rights basis is unknown.")
    if r.commercial_use_allowed is not True:
        unmet.append("Commercial use is not confirmed.")
    if r.youtube_use_allowed is not True:
        unmet.append("YouTube use is not confirmed.")
    if track.source_type in TERMS_REQUIRED and not (r.licence_terms_ref or "").strip():
        unmet.append("A licence or provider-terms reference is required for this source type.")
    if r.attribution_required and not (r.attribution_text or "").strip():
        unmet.append("Attribution is required but no attribution text is recorded.")
    if not track.evidence:
        unmet.append("No evidence has been attached.")
    if r.licence_expires_on is not None and r.licence_expires_on < today:
        unmet.append(f"Licence expired on {r.licence_expires_on.isoformat()}.")
    return unmet


def _transition(
    track: Track, to_status: RightsStatus, event: str, actor: str, comments: str | None
) -> None:
    track.events.append(
        RightsEvent(
            event=event,
            from_status=track.rights_status,
            to_status=to_status.value,
            actor=actor,
            comments=comments,
        )
    )
    track.rights_status = to_status.value


def _log(track: Track, event: str, actor: str, comments: str | None) -> None:
    """Audit entry that does not change the status."""
    track.events.append(
        RightsEvent(
            event=event,
            from_status=track.rights_status,
            to_status=track.rights_status,
            actor=actor,
            comments=comments,
        )
    )


def create_track(db: Session, data: TrackCreate, actor: str) -> Track:
    track = Track(
        title=data.title,
        source_type=data.source_type.value,
        artist_or_provider=data.artist_or_provider,
        source_url=str(data.source_url) if data.source_url else None,
        duration_seconds=data.duration_seconds,
        rights_status=RightsStatus.PENDING.value,
        rights=TrackRights(
            composition_basis="UNKNOWN",
            recording_basis="UNKNOWN",
            attribution_required=False,
        ),
    )
    track.events.append(
        RightsEvent(
            event="CREATED",
            from_status=None,
            to_status=RightsStatus.PENDING.value,
            actor=actor,
        )
    )
    db.add(track)
    db.commit()
    db.refresh(track)
    return track


def update_rights(db: Session, track: Track, data: RightsUpdate, actor: str) -> Track:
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
        _transition(track, RightsStatus.NEEDS_REVIEW, "INVALIDATED_BY_EDIT", actor, note)
    elif track.rights_status == RightsStatus.REJECTED.value:
        _transition(track, RightsStatus.PENDING, "REOPENED_BY_EDIT", actor, note)
    else:
        _log(track, "RIGHTS_EDITED", actor, note)

    db.commit()
    db.refresh(track)
    return track


def add_evidence(db: Session, track: Track, data: EvidenceCreate, actor: str) -> Track:
    track.evidence.append(
        RightsEvidence(
            kind=data.kind.value,
            description=data.description,
            reference=data.reference,
            added_by=actor,
        )
    )
    _log(track, "EVIDENCE_ADDED", actor, f"{data.kind.value}: {data.description}")
    db.commit()
    db.refresh(track)
    return track


def submit_for_review(db: Session, track: Track, actor: str) -> Track:
    if track.rights_status != RightsStatus.PENDING.value:
        raise Conflict(
            f"Only PENDING tracks can be submitted for review (current: {track.rights_status})."
        )
    unmet = unmet_requirements(track)
    if unmet:
        raise Conflict("Rights details are incomplete.", unmet)
    _transition(track, RightsStatus.NEEDS_REVIEW, "SUBMITTED", actor, None)
    db.commit()
    db.refresh(track)
    return track


def decide(
    db: Session, track: Track, decision: str, actor: str, comments: str | None
) -> Track:
    if track.rights_status != RightsStatus.NEEDS_REVIEW.value:
        raise Conflict(
            f"Only tracks in NEEDS_REVIEW can be decided (current: {track.rights_status})."
        )
    if decision == RightsStatus.APPROVED.value:
        unmet = unmet_requirements(track)
        if unmet:
            raise Conflict("Cannot approve: requirements are unmet.", unmet)
        _transition(track, RightsStatus.APPROVED, "APPROVED", actor, comments)
    else:
        _transition(track, RightsStatus.REJECTED, "REJECTED", actor, comments)
    db.commit()
    db.refresh(track)
    return track