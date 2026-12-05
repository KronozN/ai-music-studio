"""Per-scope licence rules for the rights register.

A track has two independent scopes: the musical work (COMPOSITION) and the sound recording
(RECORDING). Both must be cleared before a track can be approved; clearing one never clears
the other. Like rights_rules, this module reads attributes only: no ORM, no web imports.
"""

from datetime import date
from enum import StrEnum
from typing import Any

from ams_core.enums import SourceType


class LicenceScope(StrEnum):
    COMPOSITION = "COMPOSITION"
    RECORDING = "RECORDING"


class EvidenceCoverage(StrEnum):
    COMPOSITION = "COMPOSITION"
    RECORDING = "RECORDING"
    BOTH = "BOTH"


TERMS_REQUIRED = {SourceType.AI_GENERATED.value, SourceType.LICENSED.value}
_LABEL = {LicenceScope.COMPOSITION: "Composition", LicenceScope.RECORDING: "Recording"}


def _covers(applies_to: str, scope: LicenceScope) -> bool:
    return applies_to in (scope.value, EvidenceCoverage.BOTH.value)


def _scope_problems(
    licence: Any,
    scope: LicenceScope,
    source_type: str,
    evidence: list[Any],
    today: date,
) -> list[str]:
    label = _LABEL[scope]
    if licence is None:
        return [f"{label} licence has not been recorded."]

    problems: list[str] = []
    if licence.basis == "UNKNOWN":
        problems.append(f"{label} rights basis is unknown.")
    if licence.commercial_use_allowed is not True:
        problems.append(f"{label}: commercial use is not confirmed.")
    if licence.youtube_use_allowed is not True:
        problems.append(f"{label}: YouTube use is not confirmed.")
    if source_type in TERMS_REQUIRED and not (licence.terms_ref or "").strip():
        problems.append(
            f"{label}: a licence or provider-terms reference is required for this source type."
        )
    if licence.attribution_required and not (licence.attribution_text or "").strip():
        problems.append(
            f"{label}: attribution is required but no attribution text is recorded."
        )
    if not any(_covers(item.applies_to, scope) for item in evidence):
        problems.append(f"{label}: no evidence has been attached.")
    if licence.valid_from is not None and licence.valid_from > today:
        problems.append(
            f"{label}: licence is not valid until {licence.valid_from.isoformat()}."
        )
    if licence.valid_until is not None and licence.valid_until < today:
        problems.append(
            f"{label}: licence expired on {licence.valid_until.isoformat()}."
        )
    return problems


def unmet_licence_requirements(track: Any, today: date | None = None) -> list[str]:
    """Everything still missing before this track may be approved. Empty list = complete.

    Expects `track.source_type`, `track.licences` and `track.evidence`.
    """
    today = today or date.today()
    by_scope = {licence.scope: licence for licence in track.licences}
    evidence = list(track.evidence)
    problems: list[str] = []
    for scope in LicenceScope:
        problems.extend(
            _scope_problems(
                by_scope.get(scope.value), scope, track.source_type, evidence, today
            )
        )
    return problems


def earliest_expiry(track: Any) -> date | None:
    """The first date on which any of the track's licences lapses, or None if none do."""
    dates = [
        item.valid_until for item in track.licences if item.valid_until is not None
    ]
    return min(dates, default=None)
