from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text
from test_audio_files import mp3, wav
from test_audio_tags import frame, id3

from app.api.deps import get_media_storage_if_configured
from app.main import app
from app.services.storage import StorageError

API = "/api/v1"
COPYRIGHT = {"reason": "COPYRIGHT", "note": "Claim from Acme Records"}


def _track(client, title="Dawn", **extra):
    body = {"title": title, "source_type": "AI_GENERATED", **extra}
    return client.post(f"{API}/tracks", json=body).json()["id"]


def _upload(client, track_id, data=None):
    files = {"file": ("a.wav", data or wav(), "audio/wav")}
    return client.post(f"{API}/tracks/{track_id}/audio", files=files)


def _remove(client, track_id, body=COPYRIGHT):
    return client.post(f"{API}/tracks/{track_id}/remove", json=body)


def _playlist(client, *track_ids):
    body = {"name": "Night", "genres": ["lofi"], "target_duration_minutes": 30}
    playlist = client.post(f"{API}/playlists", json=body).json()["id"]
    for track_id in track_ids:
        client.post(f"{API}/playlists/{playlist}/tracks", json={"track_id": track_id})
    return playlist


def test_a_removed_track_is_gone_everywhere_and_its_audio_is_erased(client, media, engine):
    first, bad, last = (_track(client, t) for t in ("First", "Bad", "Last"))
    _upload(client, bad)
    audio_id = _upload(client, bad, wav(5)).json()["audio"]["id"]
    playlist = _playlist(client, first, bad, last)
    assert len(media.objects) == 2

    response = _remove(client, bad)
    assert response.status_code == 200, response.text
    assert response.json()["audio_erased_at"] is not None
    assert media.objects == {}  # the replaced file too

    assert [t["title"] for t in client.get(f"{API}/tracks").json()] == ["Last", "First"]
    items = client.get(f"{API}/playlists/{playlist}/tracks").json()
    assert [(i["position"], i["track"]["title"]) for i in items] == [(1, "First"), (2, "Last")]
    url = f"{API}/tracks/{bad}"
    assert client.get(url).status_code == 404
    assert client.get(f"{url}/audio/{audio_id}").status_code == 404
    assert client.patch(url, json={"duration_seconds": 5}).status_code == 404
    assert _upload(client, bad, wav(6)).status_code == 404
    again = client.post(f"{API}/playlists/{playlist}/tracks", json={"track_id": bad})
    assert again.status_code == 404

    [record] = client.get(f"{API}/tracks/removed").json()
    assert (record["title"], record["removal_reason"]) == ("Bad", "COPYRIGHT")
    assert record["removal_note"] == "Claim from Acme Records"
    with engine.connect() as conn:
        event = conn.execute(
            text("select event, to_status, comments from rights_events order by id desc limit 1")
        ).one()
    assert tuple(event) == ("REMOVED", "REJECTED", "COPYRIGHT: Claim from Acme Records")


def test_if_erasing_fails_the_track_is_still_gone_and_it_can_be_repeated(client, media):
    track_id = _track(client)
    _upload(client, track_id)
    real_delete = media.delete

    def broken(path):
        raise StorageError("down")

    media.delete = broken
    assert _remove(client, track_id).json()["audio_erased_at"] is None
    assert client.get(f"{API}/tracks").json() == []
    assert len(media.objects) == 1

    media.delete = real_delete
    repeated = _remove(client, track_id, {"reason": "MISTAKE"}).json()
    assert repeated["audio_erased_at"] is not None
    assert repeated["removal_reason"] == "COPYRIGHT"  # the first record stands
    assert media.objects == {}


def test_a_recording_removed_over_copyright_cannot_come_back(client, make_client):
    track_id, other = _track(client), _track(client, "Same song")
    _upload(client, track_id)
    assert _upload(client, other).json()["also_used_by"] == ["Dawn"]
    _remove(client, track_id)

    third = _track(client, "Third")
    refused = _upload(client, third)
    assert refused.status_code == 409
    assert "copyright" in refused.json()["detail"]
    files = {"file": ("a.wav", wav(), "audio/wav")}
    assert client.post(f"{API}/tracks/inspect-audio", files=files).status_code == 409
    assert client.get(f"{API}/tracks/{other}").json()["also_used_by"] == []

    stranger = make_client()  # another workspace learns nothing about it
    assert _upload(stranger, _track(stranger)).status_code == 201


def test_a_duplicate_can_be_added_again(client):
    track_id = _track(client)
    _upload(client, track_id)
    assert _remove(client, track_id, {"reason": "DUPLICATE"}).status_code == 200
    assert _upload(client, _track(client)).status_code == 201


@pytest.mark.parametrize(
    "body",
    [{"reason": "COPYRIGHT"}, {"reason": "OTHER", "note": "  "}, {"reason": "BORED"}, {}],
)
def test_a_reason_is_needed(client, body):
    track_id = _track(client)
    assert _remove(client, track_id, body).status_code == 422
    assert client.get(f"{API}/tracks/{track_id}").status_code == 200


@pytest.mark.parametrize(
    ("role", "status"), [("PRODUCER", 200), ("REVIEWER", 200), ("PUBLISHER", 403), ("VIEWER", 403)]
)
def test_who_may_remove(client, add_member, role, status):
    assert _remove(add_member(role), _track(client)).status_code == status


def test_other_workspaces_cannot_see_or_remove(client, make_client):
    track_id, stranger = _track(client), make_client()
    assert _remove(stranger, track_id).status_code == 404
    _remove(client, track_id)
    assert _remove(stranger, track_id).status_code == 404
    assert stranger.get(f"{API}/tracks/removed").json() == []


def test_a_track_removed_during_an_upload_does_not_keep_the_new_file(client, media):
    track_id = _track(client)
    real_put = media.put

    def removed_meanwhile(*args):
        media.put = real_put
        _remove(client, track_id)
        real_put(*args)

    media.put = removed_meanwhile
    response = _upload(client, track_id)
    assert response.status_code == 409
    assert "removed" in response.json()["detail"]
    assert media.objects == {}


SONG = id3(
    frame(b"TIT2", b"\3Night Drive"),
    frame(b"TPE1", b"\3Ana"),
    frame(b"TCOP", b"\0\xa9 2024 Acme"),
) + mp3(200)


def test_inspecting_a_file_fills_in_a_form_and_stores_nothing(client, add_member, media):
    files = {"file": ("x.mp3", SONG, "audio/mpeg")}
    body = client.post(f"{API}/tracks/inspect-audio", files=files).json()
    assert body["duration_seconds"] == 5
    assert (body["tags"]["title"], body["tags"]["copyright"]) == ("Night Drive", "© 2024 Acme")
    assert body["tags"]["licence"] is None
    assert media.objects == {}
    viewer = add_member("VIEWER")
    assert viewer.post(f"{API}/tracks/inspect-audio", files=files).status_code == 403


def test_an_upload_keeps_the_tags_but_never_sets_rights(client):
    track_id = _track(client, "My title")
    before = client.get(f"{API}/tracks/{track_id}").json()
    after = _upload(client, track_id, SONG).json()
    # The artist may have been cleared on purpose, so the file never fills it in here.
    assert (after["title"], after["artist_or_provider"]) == ("My title", None)
    assert after["audio"]["tags"]["copyright"] == "© 2024 Acme"
    assert after["licences"] == before["licences"]
    assert after["unmet_requirements"] == before["unmet_requirements"]


def test_other_tracks_with_the_recording_are_rejected_until_it_is_replaced(client):
    bad, dusk = _track(client, "Dawn"), _track(client, "Dusk")
    for track_id in (bad, dusk):
        _upload(client, track_id)
    _remove(client, bad)

    track = client.get(f"{API}/tracks/{dusk}").json()
    assert track["rights_status"] == "REJECTED"
    assert track["events"][-1]["event"] == "RECORDING_REMOVED"
    assert "copyright" in track["unmet_requirements"][0]

    # Reopening it by an edit does not get the recording past a review.
    licence = {"basis": "OWNED", "rights_holder": "Me"}
    client.put(f"{API}/tracks/{dusk}/licences/RECORDING", json=licence)
    refused = client.post(f"{API}/tracks/{dusk}/rights/submit")
    assert refused.status_code == 409
    assert any("recording was removed" in b for b in refused.json()["blockers"])

    replaced = _upload(client, dusk, wav(5)).json()
    assert not any("recording was removed" in b for b in replaced["unmet_requirements"])


def test_other_reasons_leave_tracks_with_the_same_recording_alone(client):
    first, second = _track(client), _track(client, "Dusk")
    for track_id in (first, second):
        _upload(client, track_id)
    _remove(client, first, {"reason": "DUPLICATE"})
    assert client.get(f"{API}/tracks/{second}").json()["rights_status"] == "PENDING"


def test_a_replaced_file_is_neither_blocked_nor_reported(client):
    dawn, other = _track(client), _track(client, "Other")
    _upload(client, dawn, wav(7))
    _upload(client, dawn, wav(5))
    assert _upload(client, other, wav(7)).json()["also_used_by"] == []
    _remove(client, dawn)
    assert client.get(f"{API}/tracks/{other}").json()["rights_status"] == "PENDING"
    assert _upload(client, _track(client), wav(7)).status_code == 201
    assert _upload(client, _track(client), wav(5)).status_code == 409


def test_a_recording_removed_during_its_upload_elsewhere_is_refused(client, media):
    dawn, other = _track(client), _track(client, "Other")
    _upload(client, dawn)
    real_put = media.put

    def removed_meanwhile(*args):
        media.put = real_put
        _remove(client, dawn)
        real_put(*args)

    media.put = removed_meanwhile
    assert _upload(client, other).status_code == 409
    assert media.objects == {}


def test_one_file_that_cannot_be_erased_does_not_protect_the_others(client, media):
    track_id = _track(client)
    for seconds in (5, 6, 7):
        _upload(client, track_id, wav(seconds))
    stuck, real_delete = next(iter(media.objects)), media.delete

    def delete(path):
        if path == stuck:
            raise StorageError("down")
        real_delete(path)

    media.delete = delete
    assert _remove(client, track_id).json()["audio_erased_at"] is None
    assert list(media.objects) == [stuck]


def test_a_track_can_be_removed_when_storage_is_not_configured(client):
    track_id = _track(client)
    _upload(client, track_id)
    bare = _track(client)
    app.dependency_overrides[get_media_storage_if_configured] = lambda: None
    assert _remove(client, track_id).json()["audio_erased_at"] is None
    assert _remove(client, bare).json()["audio_erased_at"] is not None  # it had no files
    assert client.get(f"{API}/tracks").json() == []


def test_evidence_uploaded_while_the_track_is_removed_is_refused(client, storage):
    track_id = _track(client)
    real_put = storage.put

    def removed_meanwhile(*args):
        storage.put = real_put
        _remove(client, track_id)
        real_put(*args)

    storage.put = removed_meanwhile
    response = client.post(
        f"{API}/tracks/{track_id}/evidence/files",
        data={"applies_to": "BOTH", "kind": "LICENCE_DOCUMENT", "description": "Licence"},
        files={"file": ("a.pdf", b"%PDF-1.4\n%%EOF\n", "application/pdf")},
    )
    assert response.status_code == 409, response.text
    assert storage.objects == {}


def test_removals_and_playlist_changes_at_once_all_succeed(client):
    """Six tracks share a recording and two playlists; everything happens at the same moment."""
    tracks = [_track(client, f"T{i}") for i in range(6)]
    for track_id in tracks[:3]:
        _upload(client, track_id)
    playlists = [_playlist(client, *tracks), _playlist(client, *reversed(tracks))]

    def take_out(i):
        url = f"{API}/playlists/{playlists[i % 2]}/tracks/{tracks[i]}"
        return client.delete(url).status_code

    with ThreadPoolExecutor(8) as pool:
        removed = [pool.submit(_remove, client, t) for t in tracks[:4]]
        taken = [pool.submit(take_out, i) for i in (4, 5)]
        assert [r.result().status_code for r in removed] == [200] * 4
        assert [t.result() for t in taken] == [200, 200]

    for playlist, left in zip(playlists, (tracks[5], tracks[4]), strict=True):
        items = client.get(f"{API}/playlists/{playlist}/tracks").json()
        assert [(i["position"], i["track"]["id"]) for i in items] == [(1, left)]
