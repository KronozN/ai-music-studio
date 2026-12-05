import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

API = "/api/v1"
PLAYLIST = {"name": "Autumn focus", "genres": ["Lo-fi"], "target_duration_minutes": 45}
TRACK = {"title": "Quiet morning", "source_type": "AI_GENERATED"}
LICENCE = {
    "basis": "OWNED",
    "commercial_use_allowed": True,
    "youtube_use_allowed": True,
    "terms_ref": "Owned outright",
}
EVIDENCE = {"kind": "OTHER", "description": "d", "reference": "r", "applies_to": "BOTH"}


def prepare_submitted_track(c) -> str:
    """Create a track and take it all the way to PENDING_REVIEW. `c` needs EDIT_CONTENT."""
    track_id = c.post(f"{API}/tracks", json=TRACK).json()["id"]
    for scope in ("COMPOSITION", "RECORDING"):
        response = c.put(f"{API}/tracks/{track_id}/licences/{scope}", json=LICENCE)
        assert response.status_code == 200, response.text
    assert c.post(f"{API}/tracks/{track_id}/evidence", json=EVIDENCE).status_code == 201
    assert c.post(f"{API}/tracks/{track_id}/rights/submit").status_code == 200
    return track_id


def decide(c, track_id: str, **body):
    return c.post(f"{API}/tracks/{track_id}/rights/decision", json=body)


def approved_event(response) -> dict:
    return next(e for e in response.json()["events"] if e["event"] == "APPROVED")


# ---------- who may do what ----------
def test_viewer_can_read_but_not_write(client, add_member):
    viewer = add_member("VIEWER")
    assert viewer.get(f"{API}/playlists").status_code == 200
    assert viewer.get(f"{API}/me").json()["permissions"] == ["READ"]
    assert viewer.post(f"{API}/playlists", json=PLAYLIST).status_code == 403
    assert viewer.post(f"{API}/tracks", json=TRACK).status_code == 403


def test_owner_has_every_permission(client):
    assert client.get(f"{API}/me").json()["permissions"] == [
        "EDIT_CONTENT",
        "PUBLISH",
        "READ",
        "REQUEST_RENDER",
        "REVIEW_RIGHTS",
    ]


def test_producer_can_edit_and_submit_but_not_review(client, add_member):
    producer = add_member("PRODUCER")
    track_id = prepare_submitted_track(producer)
    assert decide(producer, track_id, decision="APPROVED").status_code == 403


def test_reviewer_can_review_but_not_edit(client, add_member):
    producer = add_member("PRODUCER")
    reviewer = add_member("REVIEWER")
    track_id = prepare_submitted_track(producer)

    assert reviewer.post(f"{API}/tracks", json=TRACK).status_code == 403
    assert (
        reviewer.put(f"{API}/tracks/{track_id}/licences/COMPOSITION", json=LICENCE).status_code
        == 403
    )
    assert decide(reviewer, track_id, decision="APPROVED").status_code == 200


def test_publisher_can_neither_edit_nor_review(client, add_member):
    publisher = add_member("PUBLISHER")
    assert publisher.post(f"{API}/tracks", json=TRACK).status_code == 403
    track_id = prepare_submitted_track(client)
    assert decide(publisher, track_id, decision="APPROVED").status_code == 403


def test_only_reviewers_can_revoke(client, add_member):
    producer = add_member("PRODUCER")
    reviewer = add_member("REVIEWER")
    track_id = prepare_submitted_track(producer)
    assert decide(reviewer, track_id, decision="APPROVED").status_code == 200

    body = {"reason": "Terms changed"}
    assert producer.post(f"{API}/tracks/{track_id}/rights/revoke", json=body).status_code == 403
    assert reviewer.post(f"{API}/tracks/{track_id}/rights/revoke", json=body).status_code == 200


# ---------- separation of duties ----------
def test_submitter_cannot_approve_when_the_workspace_has_other_members(client, add_member):
    add_member("REVIEWER")
    track_id = prepare_submitted_track(client)

    response = decide(client, track_id, decision="APPROVED")
    assert response.status_code == 403
    assert "different reviewer" in response.json()["detail"]
    assert client.get(f"{API}/tracks/{track_id}").json()["rights_status"] == "PENDING_REVIEW"


def test_submitter_may_still_reject_their_own_submission(client, add_member):
    add_member("REVIEWER")
    track_id = prepare_submitted_track(client)
    response = decide(client, track_id, decision="REJECTED", comments="Withdrawn")
    assert response.status_code == 200
    assert response.json()["rights_status"] == "REJECTED"


def test_a_second_person_can_approve_and_it_is_not_flagged(client, add_member):
    reviewer = add_member("REVIEWER")
    track_id = prepare_submitted_track(client)

    response = decide(reviewer, track_id, decision="APPROVED")
    assert response.status_code == 200
    event = approved_event(response)
    assert event["self_approved"] is False
    assert event["actor"] == "reviewer@example.com"


def test_solo_self_approval_is_allowed_and_flagged(client):
    track_id = prepare_submitted_track(client)
    response = decide(client, track_id, decision="APPROVED")
    assert response.status_code == 200
    assert approved_event(response)["self_approved"] is True


def test_render_manifest_records_self_approval(client):
    track_id = prepare_submitted_track(client)
    assert decide(client, track_id, decision="APPROVED").status_code == 200
    playlist_id = client.post(f"{API}/playlists", json=PLAYLIST).json()["id"]
    client.post(f"{API}/playlists/{playlist_id}/tracks", json={"track_id": track_id})

    response = client.post(
        f"{API}/playlists/{playlist_id}/render-requests", json={"render_type": "PREVIEW"}
    )
    assert response.status_code == 202
    assert response.json()["manifest"][0]["self_approved"] is True


# ---------- workspace selection ----------
def test_a_workspace_you_do_not_belong_to_looks_like_it_does_not_exist(client, make_client):
    other_workspace = make_client().get(f"{API}/me").json()["workspace"]["id"]
    response = client.get(f"{API}/playlists", headers={"X-Workspace-Id": other_workspace})
    assert response.status_code == 404


def test_a_malformed_workspace_header_is_rejected(client):
    response = client.get(f"{API}/playlists", headers={"X-Workspace-Id": "not-a-uuid"})
    assert response.status_code == 400


# ---------- verified identity ----------
def test_the_actor_comes_from_the_token_not_from_a_header(client):
    created = client.post(f"{API}/tracks", json=TRACK, headers={"X-Actor": "someone-else"})
    track_id = created.json()["id"]
    event = client.get(f"{API}/tracks/{track_id}").json()["events"][0]
    assert event["actor"] == "user@example.com"


def test_new_audit_rows_must_name_a_verified_actor(client, engine):
    track_id = client.post(f"{API}/tracks", json=TRACK).json()["id"]
    workspace_id = client.get(f"{API}/me").json()["workspace"]["id"]
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(
            text(
                "insert into rights_events (workspace_id, track_id, event, to_status, actor) "
                "values (:w, :t, 'TEST', 'PENDING', 'nobody')"
            ),
            {"w": workspace_id, "t": track_id},
        )
