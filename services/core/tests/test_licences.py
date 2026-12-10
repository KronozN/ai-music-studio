from datetime import date, timedelta
from types import SimpleNamespace as NS

import pytest
from ams_core.licences import earliest_expiry, unmet_licence_requirements

TODAY = date(2026, 12, 4)


def licence(scope, **overrides):
    values = {
        "scope": scope,
        "basis": "PROVIDER_TERMS",
        "commercial_use_allowed": True,
        "youtube_use_allowed": True,
        "attribution_required": False,
        "attribution_text": None,
        "terms_ref": "Provider terms v3",
        "valid_from": None,
        "valid_until": None,
    }
    values.update(overrides)
    return NS(**values)


def evidence(applies_to="BOTH"):
    return NS(applies_to=applies_to)


def track(source_type="AI_GENERATED", licences=None, evidence_items=None):
    if licences is None:
        licences = [licence("COMPOSITION"), licence("RECORDING")]
    if evidence_items is None:
        evidence_items = [evidence()]
    return NS(source_type=source_type, licences=licences, evidence=evidence_items)


def problems(t, today=TODAY):
    return unmet_licence_requirements(t, today=today)


def test_complete_track_has_no_unmet_requirements():
    assert problems(track()) == []


def test_missing_recording_licence_is_reported():
    t = track(licences=[licence("COMPOSITION")])
    assert problems(t) == ["Recording licence has not been recorded."]


def test_unknown_recording_basis_does_not_taint_composition():
    t = track(licences=[licence("COMPOSITION"), licence("RECORDING", basis="UNKNOWN")])
    found = problems(t)
    assert found and all(p.startswith("Recording") for p in found)


@pytest.mark.parametrize("field", ["commercial_use_allowed", "youtube_use_allowed"])
@pytest.mark.parametrize("value", [None, False])
def test_use_permissions_must_be_confirmed(field, value):
    t = track(licences=[licence("COMPOSITION", **{field: value}), licence("RECORDING")])
    found = problems(t)
    assert len(found) == 1 and found[0].startswith("Composition")


def test_evidence_for_one_scope_does_not_cover_the_other():
    t = track(evidence_items=[evidence("COMPOSITION")])
    assert problems(t) == ["Recording: no evidence has been attached."]


def test_evidence_applying_to_both_covers_both():
    assert problems(track(evidence_items=[evidence("BOTH")])) == []


def test_no_evidence_blocks_both_scopes():
    assert len(problems(track(evidence_items=[]))) == 2


def test_ai_track_needs_a_terms_reference_on_each_scope():
    t = track(licences=[licence("COMPOSITION"), licence("RECORDING", terms_ref="  ")])
    found = problems(t)
    assert len(found) == 1
    assert found[0].startswith("Recording") and "provider-terms" in found[0]


def test_public_domain_track_needs_no_terms_reference():
    t = track(
        source_type="PUBLIC_DOMAIN",
        licences=[
            licence("COMPOSITION", basis="PUBLIC_DOMAIN", terms_ref=None),
            licence("RECORDING", basis="PUBLIC_DOMAIN", terms_ref=None),
        ],
    )
    assert problems(t) == []


def test_attribution_required_needs_text():
    t = track(
        licences=[
            licence("COMPOSITION", attribution_required=True, attribution_text=" "),
            licence("RECORDING"),
        ]
    )
    found = problems(t)
    assert len(found) == 1 and "ttribution" in found[0]


def test_licence_expiry_boundary():
    last_day = track(
        licences=[
            licence("COMPOSITION", valid_until=TODAY),
            licence("RECORDING", valid_until=TODAY),
        ]
    )
    assert problems(last_day) == []
    day_after = TODAY + timedelta(days=1)
    assert any("expired" in p.lower() for p in problems(last_day, today=day_after))


def test_one_expired_scope_blocks_only_that_scope():
    t = track(
        licences=[
            licence("COMPOSITION"),
            licence("RECORDING", valid_until=TODAY - timedelta(days=1)),
        ]
    )
    found = problems(t)
    assert len(found) == 1 and found[0].startswith("Recording")


def test_licence_not_yet_valid_blocks():
    t = track(
        licences=[
            licence("COMPOSITION", valid_from=TODAY + timedelta(days=1)),
            licence("RECORDING"),
        ]
    )
    found = problems(t)
    assert len(found) == 1 and "not valid until" in found[0]


def test_valid_from_today_is_allowed():
    t = track(licences=[licence("COMPOSITION", valid_from=TODAY), licence("RECORDING")])
    assert problems(t) == []


def test_earliest_expiry_is_the_minimum_and_none_when_unset():
    soon, later = date(2027, 1, 1), date(2028, 1, 1)
    t = track(
        licences=[
            licence("COMPOSITION", valid_until=later),
            licence("RECORDING", valid_until=soon),
        ]
    )
    assert earliest_expiry(t) == soon
    assert earliest_expiry(track()) is None
