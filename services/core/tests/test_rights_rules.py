from datetime import date
from types import SimpleNamespace as NS

from ams_core.rights_rules import unmet_requirements


def make_track(source_type="LICENSED", evidence=True, **rights):
    base = {
        "composition_basis": "LICENSED",
        "recording_basis": "LICENSED",
        "commercial_use_allowed": True,
        "youtube_use_allowed": True,
        "attribution_required": False,
        "attribution_text": None,
        "licence_terms_ref": "Licence #1",
        "licence_expires_on": None,
    }
    base.update(rights)
    return NS(
        source_type=source_type,
        rights=NS(**base),
        evidence=[object()] if evidence else [],
    )


def test_complete_track_has_no_unmet_requirements():
    assert unmet_requirements(make_track()) == []


def test_unknown_recording_basis_is_reported():
    unmet = unmet_requirements(make_track(recording_basis="UNKNOWN"))
    assert any("Recording" in m for m in unmet)


def test_ai_track_needs_terms_reference():
    unmet = unmet_requirements(make_track("AI_GENERATED", licence_terms_ref=None))
    assert any("provider-terms" in m for m in unmet)


def test_missing_evidence_is_reported():
    assert any("evidence" in m for m in unmet_requirements(make_track(evidence=False)))


def test_licence_expiry_boundary():
    track = make_track(licence_expires_on=date(2029, 12, 31))
    assert unmet_requirements(track, today=date(2029, 12, 31)) == []
    assert any(
        "expired" in m for m in unmet_requirements(track, today=date(2030, 1, 1))
    )
