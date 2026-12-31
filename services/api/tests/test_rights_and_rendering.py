from datetime import date, timedelta
from uuid import uuid4

from ams_db.models import LicenseEvidence, MusicLicense, Track
from test_audio_checks import checked_audio

from app.services.rights import unmet_requirements

P = "/api/v1"
ACTOR = "user@example.com"  # the verified test user's email claim


def make_playlist(client) -> str:
    r = client.post(
        f"{P}/playlists",
        json={"name": "Autumn focus", "genres": ["Lo-fi"], "target_duration_minutes": 45},
    )
    return r.json()["id"]


def make_track(client, source_type="AI_GENERATED", title="Quiet morning") -> str:
    r = client.post(f"{P}/tracks", json={"title": title, "source_type": source_type})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def complete_rights(client, track_id, composition=None, recording=None, **both):
    """Fill in both scopes. `both` applies to each; `composition`/`recording` override one."""
    result = None
    for scope, specific in (("COMPOSITION", composition), ("RECORDING", recording)):
        body = {
            "basis": "PROVIDER_TERMS",
            "commercial_use_allowed": True,
            "youtube_use_allowed": True,
            "attribution_required": False,
            "terms_ref": "Provider terms v3, paid plan",
            **both,
            **(specific or {}),
        }
        r = client.put(f"{P}/tracks/{track_id}/licences/{scope}", json=body)
        assert r.status_code == 200, r.text
        result = r.json()
    return result


def add_evidence(client, track_id, applies_to="BOTH"):
    r = client.post(
        f"{P}/tracks/{track_id}/evidence",
        json={
            "kind": "PROVIDER_TERMS_SNAPSHOT",
            "description": "Terms page capture",
            "reference": "https://example.com/terms",
            "applies_to": applies_to,
        },
    )
    assert r.status_code == 201, r.text


def revoke(client, track_id, reason):
    return client.post(f"{P}/tracks/{track_id}/rights/revoke", json={"reason": reason})


def detail(client, track_id):
    return client.get(f"{P}/tracks/{track_id}").json()


def submit(client, track_id):
    return client.post(f"{P}/tracks/{track_id}/rights/submit")


def decide(client, track_id, decision="APPROVED", comments=None):
    audio = client.get(f"{P}/tracks/{track_id}").json()["audio"]
    return client.post(
        f"{P}/tracks/{track_id}/rights/decision",
        json={"decision": decision, "comments": comments, "audio_id": audio and audio["id"]},
    )


def approve_rights(client, track_id):
    complete_rights(client, track_id)
    add_evidence(client, track_id)
    assert submit(client, track_id).status_code == 200
    assert decide(client, track_id).status_code == 200


def approved_track(client, engine=None, audio=None, **kwargs) -> str:
    """With an engine, the track also gets an audio file that passed its check."""
    track_id = make_track(client, **kwargs)
    if engine is not None:
        checked_audio(client, engine, track_id, audio)
    approve_rights(client, track_id)
    return track_id


def add_to_playlist(client, playlist_id, track_id):
    return client.post(f"{P}/playlists/{playlist_id}/tracks", json={"track_id": track_id})


def status_of(client, track_id) -> str:
    return client.get(f"{P}/tracks/{track_id}").json()["effective_rights_status"]


# ---------- rights workflow ----------
def test_new_track_is_pending_and_cannot_be_submitted(client):
    track_id = make_track(client)
    assert status_of(client, track_id) == "PENDING"
    r = submit(client, track_id)
    assert r.status_code == 409
    assert r.json()["blockers"]


def test_public_domain_composition_does_not_cover_the_recording(client):
    track_id = make_track(client, "PUBLIC_DOMAIN", "Nocturne")
    complete_rights(
        client,
        track_id,
        composition={"basis": "PUBLIC_DOMAIN"},
        recording={"basis": "UNKNOWN"},
        terms_ref=None,
    )
    add_evidence(client, track_id)
    r = submit(client, track_id)
    assert r.status_code == 409
    assert any("Recording" in b for b in r.json()["blockers"])


def test_ai_track_requires_terms_reference(client):
    track_id = make_track(client)
    complete_rights(client, track_id, terms_ref=None)
    add_evidence(client, track_id)
    r = submit(client, track_id)
    assert r.status_code == 409
    assert any("provider-terms" in b for b in r.json()["blockers"])


def test_cannot_decide_a_pending_track(client):
    track_id = make_track(client)
    assert decide(client, track_id).status_code == 409


def test_rejection_requires_comments(client):
    track_id = make_track(client)
    assert decide(client, track_id, "REJECTED").status_code == 422


def test_audit_trail_records_each_step(client):
    track_id = approved_track(client)
    events = client.get(f"{P}/tracks/{track_id}").json()["events"]
    names = [e["event"] for e in events]
    assert names[0] == "CREATED"
    assert "SUBMITTED" in names and names[-1] == "APPROVED"
    assert all(e["actor"] == ACTOR for e in events)


def test_editing_approved_rights_invalidates_approval(client):
    track_id = approved_track(client)
    complete_rights(client, track_id, terms_ref="Provider terms v4")
    assert status_of(client, track_id) == "PENDING_REVIEW"


def test_identical_save_keeps_approval(client):
    track_id = approved_track(client)
    complete_rights(client, track_id)  # same values as approved_track used
    assert status_of(client, track_id) == "APPROVED"


def test_expired_licence_is_detected():
    track = Track(title="x", source_type="LICENSED", rights_status="APPROVED")
    track.licences = [
        MusicLicense(
            scope=scope,
            basis="LICENSED",
            commercial_use_allowed=True,
            youtube_use_allowed=True,
            attribution_required=False,
            terms_ref="Licence #1",
            valid_until=date(2029, 12, 31),
        )
        for scope in ("COMPOSITION", "RECORDING")
    ]
    track.evidence.append(
        LicenseEvidence(
            applies_to="BOTH",
            kind="LICENCE_DOCUMENT",
            description="d",
            reference="r",
            added_by="t",
            added_by_id=uuid4(),
        )
    )
    assert unmet_requirements(track, today=date(2029, 12, 31)) == []
    assert any("expired" in m.lower() for m in unmet_requirements(track, today=date(2030, 1, 1)))

    track.licences[1].valid_until = date.today() - timedelta(days=1)
    assert track.effective_rights_status == "EXPIRED"


# ---------- playlist membership ----------
def test_rejected_track_cannot_join_playlist(client):
    playlist_id = make_playlist(client)
    track_id = make_track(client)
    complete_rights(client, track_id)
    add_evidence(client, track_id)
    submit(client, track_id)
    assert decide(client, track_id, "REJECTED", "Terms forbid YouTube").status_code == 200
    assert add_to_playlist(client, playlist_id, track_id).status_code == 409


def test_duplicate_track_rejected_and_positions_renumbered(client):
    playlist_id = make_playlist(client)
    ids = [make_track(client, title=f"Track {i}") for i in range(3)]
    for tid in ids:
        assert add_to_playlist(client, playlist_id, tid).status_code == 201
    assert add_to_playlist(client, playlist_id, ids[0]).status_code == 409

    r = client.delete(f"{P}/playlists/{playlist_id}/tracks/{ids[0]}")
    assert [i["position"] for i in r.json()] == [1, 2]


# ---------- the render gate ----------
def test_empty_playlist_cannot_render(client):
    playlist_id = make_playlist(client)
    r = client.post(f"{P}/playlists/{playlist_id}/render-requests", json={"render_type": "PREVIEW"})
    assert r.status_code == 409


def test_unapproved_track_blocks_render(client):
    playlist_id = make_playlist(client)
    add_to_playlist(client, playlist_id, make_track(client))
    r = client.post(f"{P}/playlists/{playlist_id}/render-requests", json={"render_type": "FINAL"})
    assert r.status_code == 409
    assert any("Quiet morning" in b for b in r.json()["blockers"])
    readiness = client.get(f"{P}/playlists/{playlist_id}/render-readiness").json()
    assert readiness["ready"] is False


def test_approved_playlist_renders_and_records_manifest(client, engine):
    playlist_id = make_playlist(client)
    track_id = approved_track(client, engine)
    add_to_playlist(client, playlist_id, track_id)

    r = client.post(
        f"{P}/playlists/{playlist_id}/render-requests",
        json={"render_type": "PREVIEW"},
    )
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["status"] == "QUEUED" and body["requested_by"] == ACTOR
    assert body["manifest"][0]["track_id"] == track_id
    assert body["manifest"][0]["approval_id"] is not None


def test_one_unapproved_track_blocks_an_otherwise_approved_playlist(client, engine):
    playlist_id = make_playlist(client)
    add_to_playlist(client, playlist_id, approved_track(client, engine))
    add_to_playlist(client, playlist_id, make_track(client, title="Unreviewed"))
    r = client.post(f"{P}/playlists/{playlist_id}/render-requests", json={"render_type": "FINAL"})
    assert r.status_code == 409
    assert len(r.json()["blockers"]) == 1


def test_edit_after_approval_blocks_render_again(client):
    playlist_id = make_playlist(client)
    track_id = approved_track(client)
    add_to_playlist(client, playlist_id, track_id)
    complete_rights(client, track_id, terms_ref="Provider terms v4")
    r = client.post(f"{P}/playlists/{playlist_id}/render-requests", json={"render_type": "FINAL"})
    assert r.status_code == 409


# ---------- scoped licences, evidence and approvals ----------
def test_new_track_has_a_blank_licence_for_each_scope(client):
    track_id = make_track(client)
    licences = detail(client, track_id)["licences"]
    assert [(item["scope"], item["basis"]) for item in licences] == [
        ("COMPOSITION", "UNKNOWN"),
        ("RECORDING", "UNKNOWN"),
    ]


def test_unknown_scope_is_rejected(client):
    track_id = make_track(client)
    r = client.put(f"{P}/tracks/{track_id}/licences/MASTER", json={"basis": "OWNED"})
    assert r.status_code == 422


def test_licence_validity_range_must_be_ordered(client):
    track_id = make_track(client)
    body = {"basis": "OWNED", "valid_from": "2027-01-01", "valid_until": "2026-01-01"}
    assert client.put(f"{P}/tracks/{track_id}/licences/RECORDING", json=body).status_code == 422


def test_evidence_must_name_what_it_covers(client):
    track_id = make_track(client)
    r = client.post(
        f"{P}/tracks/{track_id}/evidence",
        json={"kind": "OTHER", "description": "d", "reference": "r"},
    )
    assert r.status_code == 422


def test_evidence_for_one_scope_blocks_submission_of_the_other(client):
    track_id = make_track(client)
    complete_rights(client, track_id)
    add_evidence(client, track_id, "COMPOSITION")
    r = submit(client, track_id)
    assert r.status_code == 409
    assert r.json()["blockers"] == ["Recording: no evidence has been attached."]


def test_approval_is_recorded_with_its_reviewer(client):
    track_id = approved_track(client)
    approvals = detail(client, track_id)["approvals"]
    assert [a["decision"] for a in approvals] == ["APPROVED"]
    assert approvals[0]["decided_by"] == ACTOR
    assert approvals[0]["self_approved"] is True  # solo workspace


def test_revoke_returns_an_approved_track_to_rejected(client):
    playlist_id = make_playlist(client)
    track_id = approved_track(client)
    add_to_playlist(client, playlist_id, track_id)

    r = revoke(client, track_id, "Licence withdrawn by provider")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["rights_status"] == "REJECTED"
    assert [a["decision"] for a in body["approvals"]] == ["APPROVED", "REVOKED"]
    assert body["events"][-1]["event"] == "REVOKED"

    blocked = client.post(
        f"{P}/playlists/{playlist_id}/render-requests", json={"render_type": "FINAL"}
    )
    assert blocked.status_code == 409


def test_revoke_needs_a_reason(client):
    track_id = approved_track(client)
    assert revoke(client, track_id, "   ").status_code == 422
    assert client.post(f"{P}/tracks/{track_id}/rights/revoke", json={}).status_code == 422
    assert status_of(client, track_id) == "APPROVED"


def test_only_approved_tracks_can_be_revoked(client):
    track_id = make_track(client)
    assert revoke(client, track_id, "No longer wanted").status_code == 409
