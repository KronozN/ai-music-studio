import hashlib

import pytest
from ams_db.models import Track
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_audio_files import wav

API = "/api/v1"


@pytest.fixture
def track_id(client):
    body = {"title": "Dawn", "source_type": "AI_GENERATED", "duration_seconds": 99}
    return client.post(f"{API}/tracks", json=body).json()["id"]


def _upload(client, track_id, content=None, name="dawn.wav"):
    data = wav() if content is None else content
    return client.post(f"{API}/tracks/{track_id}/audio", files={"file": (name, data, "x/y")})


def _set_status(engine, track_id, status):
    with engine.begin() as conn:
        conn.execute(
            text("update tracks set rights_status = :s where id = :i"), {"s": status, "i": track_id}
        )


def test_an_upload_is_stored_measured_and_sets_the_length(client, track_id, media, storage):
    workspace_id = client.get(f"{API}/me").json()["workspace"]["id"]
    response = _upload(client, track_id)
    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["has_audio"], body["duration_seconds"]) == (True, 3)
    audio = body["audio"]
    assert (audio["file_name"], audio["content_type"]) == ("dawn.wav", "audio/wav")
    assert (audio["duration_ms"], audio["sample_rate"], audio["channels"]) == (3000, 8000, 1)
    assert audio["sha256"] == hashlib.sha256(wav()).hexdigest()
    assert "storage_path" not in audio
    [path] = media.objects
    assert path.startswith(f"audio/{workspace_id}/{track_id}/") and path.endswith(".wav")
    assert storage.objects == {}  # never in the evidence bucket
    assert body["events"][-1]["event"] == "AUDIO_ADDED"
    assert client.get(f"{API}/tracks").json()[0]["has_audio"] is True


def test_an_unreadable_file_is_refused_and_nothing_is_stored(client, track_id, media):
    response = _upload(client, track_id, b"%PDF-1.7 not audio")
    assert response.status_code == 422
    assert "Only MP3" in response.json()["detail"]
    assert media.objects == {}


@pytest.mark.parametrize(
    ("before", "after", "event"),
    [
        ("PENDING_REVIEW", "PENDING_REVIEW", "AUDIO_ADDED"),
        ("APPROVED", "PENDING_REVIEW", "INVALIDATED_BY_EDIT"),
        ("REJECTED", "PENDING", "REOPENED_BY_EDIT"),
    ],
)
def test_new_audio_needs_a_new_review(client, engine, track_id, before, after, event):
    _set_status(engine, track_id, before)
    body = _upload(client, track_id).json()
    assert (body["rights_status"], body["events"][-1]["event"]) == (after, event)


def test_an_approval_given_during_the_upload_does_not_cover_the_new_file(
    client, engine, track_id, media
):
    _set_status(engine, track_id, "PENDING_REVIEW")
    real_put = media.put

    def slow_put(*args):
        real_put(*args)
        _set_status(engine, track_id, "APPROVED")

    media.put = slow_put
    assert _upload(client, track_id).json()["rights_status"] == "PENDING_REVIEW"


def test_the_same_file_again_changes_nothing(client, engine, track_id, media):
    _upload(client, track_id)
    _set_status(engine, track_id, "APPROVED")
    body = _upload(client, track_id, name="renamed.wav").json()
    assert (body["rights_status"], body["audio"]["file_name"]) == ("APPROVED", "dawn.wav")
    assert len(media.objects) == 1


def test_a_replacement_becomes_current_and_the_old_file_is_kept(client, track_id, media):
    _upload(client, track_id)
    old = client.get(f"{API}/tracks/{track_id}").json()["audio"]["id"]
    body = _upload(client, track_id, wav(5)).json()
    assert (body["audio"]["duration_ms"], body["duration_seconds"]) == (5000, 5)
    assert len(media.objects) == 2
    url = f"{API}/tracks/{track_id}/audio"
    assert client.get(f"{url}/{body['audio']['id']}").content == wav(5)
    assert client.get(f"{url}/{old}").content == wav()  # what an approval may refer to


def test_a_measured_length_cannot_be_overwritten(client, track_id):
    _upload(client, track_id)
    response = client.patch(f"{API}/tracks/{track_id}", json={"duration_seconds": 200})
    assert response.status_code == 409
    assert client.get(f"{API}/tracks/{track_id}").json()["duration_seconds"] == 3


def test_listening_and_permissions(client, make_client, add_member, track_id, media):
    viewer = add_member("VIEWER")
    assert _upload(viewer, track_id).status_code == 403
    assert _upload(make_client(), track_id).status_code == 404
    assert media.objects == {}

    url = f"{API}/tracks/{track_id}/audio/{_upload(client, track_id).json()['audio']['id']}"
    heard = viewer.get(url)
    assert (heard.status_code, heard.content) == (200, wav())
    assert heard.headers["content-type"] == "audio/wav"
    assert heard.headers["cache-control"] == "private, no-store"
    assert make_client().get(url).status_code == 404
    assert viewer.get(url + "0").status_code == 404
    media.fail_get = True
    assert viewer.get(url).status_code == 503


def test_a_failed_upload_or_save_leaves_nothing_behind(client, track_id, media, monkeypatch):
    media.fail_put = True
    assert _upload(client, track_id).status_code == 503
    media.fail_put = False

    def broken(*args, **kwargs):
        raise ValueError("db boom")

    monkeypatch.setattr(Session, "flush", broken)
    with pytest.raises(ValueError, match="db boom"):
        _upload(client, track_id)
    monkeypatch.undo()
    assert media.objects == {}
    assert client.get(f"{API}/tracks/{track_id}").json()["audio"] is None


def test_the_record_cannot_be_changed(client, engine, track_id):
    _upload(client, track_id)
    with Session(engine) as db:
        assert db.get(Track, track_id).audio.file_name == "dawn.wav"
    with pytest.raises(DBAPIError, match="(?i)append|modif"), engine.begin() as conn:
        conn.execute(text("update media_assets set file_name = 'x'"))


def _decide(client, track_id, **body):
    return client.post(
        f"{API}/tracks/{track_id}/rights/decision", json={"decision": "APPROVED", **body}
    )


def test_a_decision_only_counts_for_the_audio_that_was_reviewed(client, engine, track_id):
    heard = _upload(client, track_id).json()["audio"]["id"]
    _set_status(engine, track_id, "PENDING_REVIEW")
    current = _upload(client, track_id, wav(5)).json()["audio"]["id"]
    for stale in ({"audio_id": heard}, {}):
        refused = _decide(client, track_id, **stale)
        assert refused.status_code == 409
        assert "audio changed" in refused.json()["detail"]
    # The right recording gets past this check, to the rights checklist.
    assert "audio changed" not in _decide(client, track_id, audio_id=current).json()["detail"]


def test_whoever_replaced_the_audio_cannot_approve_it(client, add_member, engine, track_id):
    producer = add_member("PRODUCER")
    _set_status(engine, track_id, "PENDING_REVIEW")
    _upload(producer, track_id)
    audio_id = _upload(client, track_id, wav(5)).json()["audio"]["id"]
    refused = _decide(client, track_id, audio_id=audio_id)
    assert refused.status_code == 403
    assert "different reviewer" in refused.json()["detail"]


def test_the_same_file_twice_at_once_is_kept_once(client, engine, track_id, media):
    real_put = media.put

    def other_upload_first(*args):
        media.put = real_put
        _upload(client, track_id)
        _set_status(engine, track_id, "APPROVED")
        real_put(*args)

    media.put = other_upload_first
    body = _upload(client, track_id).json()
    assert body["rights_status"] == "APPROVED"
    assert len(media.objects) == 1


def test_a_slow_transfer_does_not_hold_a_database_connection(client, engine, track_id, media):
    busy = []
    real_put, real_get = media.put, media.get
    media.put = lambda *a: (busy.append(engine.pool.checkedout()), real_put(*a))[1]
    media.get = lambda *a: (busy.append(engine.pool.checkedout()), real_get(*a))[1]
    audio_id = _upload(client, track_id).json()["audio"]["id"]
    assert client.get(f"{API}/tracks/{track_id}/audio/{audio_id}").status_code == 200
    assert busy == [0, 0]
