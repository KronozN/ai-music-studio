"""Deterministic rights checklist, shared by the API and (later) the worker.

Deliberately free of ORM and web imports: it only reads attributes, so it works on
database rows, plain objects or test doubles.
"""

from datetime import date
from typing import Any

from ams_core.enums import SourceType

TERMS_REQUIRED = {SourceType.AI_GENERATED.value, SourceType.LICENSED.value}


def unmet_requirements(track: Any, today: date | None = None) -> list[str]:
    """Everything still missing before this track may be approved. Empty list = complete.

    Expects `track.source_type`, `track.rights` and `track.evidence`.
    """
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
        unmet.append(
            "A licence or provider-terms reference is required for this source type."
        )
    if r.attribution_required and not (r.attribution_text or "").strip():
        unmet.append("Attribution is required but no attribution text is recorded.")
    if not track.evidence:
        unmet.append("No evidence has been attached.")
    if r.licence_expires_on is not None and r.licence_expires_on < today:
        unmet.append(f"Licence expired on {r.licence_expires_on.isoformat()}.")
    return unmet
