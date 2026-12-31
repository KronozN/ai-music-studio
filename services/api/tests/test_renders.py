"""Preview videos: what may be rendered, who may see it, and erasing it again (ADR-0028)."""

import pytest
from ams_db.models import JobStage, ProductionJob, RenderRequest
from ams_db.models.common import utc_now
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_audio_checks import _upload, checked_audio
from test_audio_files import wav
from test_rights_and_rendering import (
    add_to_playlist,
    approve_rights,
    approved_track,
    complete_rights,
    make_playlist,
    make_track,
    revoke,
)

from app.services.storage import StorageError

API = "/api/v1"


def _ask(client, playlist_id, kind="PREVIEW"):
    return client.post(f"{API}/playlists/{playlist_id}/render-requests", json={"render_type": kind})


def _ready(client, engine, *titles):
    playlist_id = make_playlist(client)
    # Each title in a call gets its own recording; the first ones of two calls are the same.
    tracks = [
        approved_track(client, engine, wav(3 + n), title=t)
        for n, t in enumerate(titles or ("Dawn",))
    ]
    for track_id in tracks:
        assert add_to_playlist(client, playlist_id, track_id).status_code == 201
    return playlist_id, tracks


def _saved(engine):
    with Session(engine) as db:
        return db.scalars(select(RenderRequest).order_by(RenderRequest.created_at.desc())).first()


def _worker(engine, media, *, stage="COMPLETED", job="PENDING_REVIEW"):
    """What the worker does: save the video through the link, then report it."""
    with Session(engine) as db:
        request = db.scalars(
            select(RenderRequest).order_by(RenderRequest.created_at.desc())
        ).first()
        media.objects[request.storage_path] = (b"mp4", "video/mp4")
        done = stage == "COMPLETED"
        output = {
            "render_request_id": str(request.id),
            "size_bytes": 3,
            "duration_ms": 3000,
            "chapters": [{"title": "Dawn", "start_ms": 0}],
        }
        db.add(
            JobStage(
                workspace_id=request.workspace_id,
                job_id=request.job_id,
                stage="render",
                attempt=1,
                status=stage,
                output=output if done else None,
                finished_at=utc_now() if done else None,
                lease_expires_at=utc_now(),
            )
        )
        db.get(ProductionJob, request.job_id).status = job
        db.commit()
        return f"{API}/playlists/{request.playlist_id}/render-requests/{request.id}/video"


def _worker_done(engine, status="COMPLETED"):
    with Session(engine) as db:
        job = db.get(ProductionJob, _saved(engine).job_id)
        job.status, job.finished_at = status, utc_now()
        db.commit()


def test_a_preview_is_a_job_with_an_exact_list_of_recordings(client, engine):
    playlist_id, _ = _ready(client, engine, "Dawn", "Dusk")
    response = _ask(client, playlist_id)
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["job_status"] == "PENDING"
    assert [i["title"] for i in body["manifest"]] == ["Dawn", "Dusk"]
    # -30.2 LUFS needs +16.2 dB, but the peak at -12 dBTP leaves room for 11.
    assert {(i["duration_ms"], i["gain_db"]) for i in body["manifest"]} == {(3000, 11.0)}

    [job] = client.get(f"{API}/playlists/{playlist_id}/jobs").json()
    assert (job["id"], job["kind"], job["render"]) == (body["job_id"], "RENDER_PREVIEW", None)
    assert [s["name"] for s in job["steps"]] == ["render", "review"]


def test_the_links_are_saved_for_the_worker_and_never_returned(client, engine):
    playlist_id, _ = _ready(client, engine)
    answer = _ask(client, playlist_id)
    saved = _saved(engine)
    assert list(saved.links["audio"]) == [str(saved.manifest[0]["audio_id"])]
    assert saved.storage_path in saved.links["video"]
    listed = client.get(f"{API}/playlists/{playlist_id}/render-requests")
    jobs = client.get(f"{API}/playlists/{playlist_id}/jobs")
    for response in (answer, listed, jobs):
        assert "token" not in response.text and "links" not in response.text


def test_audio_must_exist_be_checked_and_be_sound(client, engine):
    playlist_id = make_playlist(client)
    add_to_playlist(client, playlist_id, approved_track(client, title="No file"))

    unchecked = make_track(client, title="Unchecked")
    _upload(client, unchecked)
    failed = make_track(client, title="Broken")
    checked_audio(client, engine, failed, wav(4), verdict="FAILED")
    for track_id in (unchecked, failed):
        approve_rights(client, track_id)
        add_to_playlist(client, playlist_id, track_id)

    refused = _ask(client, playlist_id)
    assert refused.status_code == 409
    reasons = refused.json()["blockers"]
    assert len(reasons) == 3
    for reason, words in zip(
        reasons, ("no audio file", "not been checked", "check failed"), strict=True
    ):
        assert words in reason
    ready = client.get(f"{API}/playlists/{playlist_id}/render-readiness").json()
    assert [b["reason"] for b in ready["blockers"]] == reasons


def test_final_videos_and_very_long_ones_are_refused(client, engine):
    playlist_id, _ = _ready(client, engine)
    assert "cannot be made yet" in _ask(client, playlist_id, "FINAL").json()["detail"]
    long = make_track(client, title="Long")
    checked_audio(client, engine, long, wav(4), decoded_ms=121 * 60_000)
    approve_rights(client, long)
    add_to_playlist(client, playlist_id, long)
    assert "120 minutes" in _ask(client, playlist_id).json()["detail"]
    assert _saved(engine) is None


def test_one_preview_at_a_time(client, engine, media):
    playlist_id, _ = _ready(client, engine)
    assert _ask(client, playlist_id).status_code == 202
    again = _ask(client, playlist_id)
    assert again.status_code == 409 and "already" in again.json()["detail"]


def _add(client, playlist_id, track_id):
    assert add_to_playlist(client, playlist_id, track_id).status_code == 201


def test_the_same_video_is_not_made_twice(client, engine, media):
    playlist_id, _ = _ready(client, engine, "Dawn")
    _ask(client, playlist_id)
    _worker(engine, media)
    again = _ask(client, playlist_id)
    assert again.status_code == 409 and "already exists" in again.json()["detail"]
    _worker_done(engine)
    assert _ask(client, playlist_id).status_code == 409  # approved: still the same video

    # The same recording under another title in another playlist is the same video too.
    elsewhere, _ = _ready(client, engine, "Dawn again")
    assert "Autumn focus" in _ask(client, elsewhere).json()["detail"]

    _add(client, playlist_id, approved_track(client, engine, wav(9), title="Dusk"))
    assert _ask(client, playlist_id).status_code == 202  # the audio may be used with others


@pytest.mark.parametrize("status", ["REJECTED", "FAILED", "CANCELLED"])
def test_a_preview_nobody_wanted_or_got_may_be_made_again(client, engine, media, status):
    playlist_id, _ = _ready(client, engine)
    _ask(client, playlist_id)
    _worker_done(engine, status)
    assert _ask(client, playlist_id).status_code == 202


def test_a_video_that_cannot_be_watched_any_more_may_be_made_again(client, engine, media):
    playlist_id, [track_id] = _ready(client, engine)
    _ask(client, playlist_id)
    _worker(engine, media)
    revoke(client, track_id, "Licence withdrawn")
    complete_rights(client, track_id, terms_ref="Provider terms v4")  # reopens the track
    approve_rights(client, track_id)
    assert _ask(client, playlist_id).status_code == 202


def test_another_order_is_another_video(client, engine, media):
    playlist_id, [first, _] = _ready(client, engine, "Dawn", "Dusk")
    _ask(client, playlist_id)
    _worker(engine, media)
    client.delete(f"{API}/playlists/{playlist_id}/tracks/{first}")
    _add(client, playlist_id, first)
    assert _ask(client, playlist_id).status_code == 202


def test_one_recording_cannot_be_in_a_video_twice(client, engine):
    playlist_id, _ = _ready(client, engine, "Dawn")
    _add(client, playlist_id, approved_track(client, engine, title="Copy of Dawn"))
    [reason] = _ask(client, playlist_id).json()["blockers"]
    assert "'Copy of Dawn' (position 2)" in reason
    assert "same recording as 'Dawn' (position 1)" in reason


def test_a_storage_problem_saves_nothing(client, engine, media):
    playlist_id, _ = _ready(client, engine)
    media.fail_sign = True
    assert _ask(client, playlist_id).status_code == 503
    assert _saved(engine) is None
    assert client.get(f"{API}/playlists/{playlist_id}/jobs").json() == []


def test_a_change_while_the_links_are_made_is_noticed(client, engine, media, monkeypatch):
    playlist_id, [track_id] = _ready(client, engine)

    def sign(path):
        assert revoke(client, track_id, "Withdrawn").status_code == 200
        return "https://storage.test/upload"

    monkeypatch.setattr(media, "signed_upload_url", sign)
    assert _ask(client, playlist_id).status_code == 409
    assert _saved(engine) is None


def test_the_job_cannot_be_started_or_retried_directly(client, engine):
    playlist_id, _ = _ready(client, engine)
    direct = client.post(
        f"{API}/playlists/{playlist_id}/jobs",
        json={"kind": "RENDER_PREVIEW", "cost_cap_aud": 0},
        headers={"Idempotency-Key": "a-direct-start"},
    )
    assert direct.status_code == 409
    job_id = _ask(client, playlist_id).json()["job_id"]
    with Session(engine) as db:
        job = db.get(ProductionJob, job_id)
        job.status, job.finished_at = "FAILED", utc_now()
        db.commit()
    refused = client.post(f"{API}/jobs/{job_id}/retry")
    assert refused.status_code == 409 and "new preview" in refused.json()["detail"]


def test_the_video_can_be_watched_once_it_is_ready(client, make_client, engine, media):
    playlist_id, _ = _ready(client, engine)
    request_id = _ask(client, playlist_id).json()["id"]
    url = f"{API}/playlists/{playlist_id}/render-requests/{request_id}/video"
    assert client.get(url).status_code == 404
    assert _worker(engine, media) == url
    [job] = client.get(f"{API}/playlists/{playlist_id}/jobs").json()
    assert job["render"]["render_request_id"] == request_id
    video = client.get(url)
    assert (video.status_code, video.content) == (200, b"mp4")
    assert video.headers["content-type"] == "video/mp4"
    assert video.headers["cache-control"] == "private, no-store"
    assert make_client().get(url).status_code == 404

    other = make_playlist(client)
    assert client.get(url.replace(playlist_id, other)).status_code == 404
    media.fail_get = True
    assert client.get(url).status_code == 503


@pytest.mark.parametrize(
    ("role", "ask"), [("PRODUCER", 202), ("PUBLISHER", 202), ("REVIEWER", 403), ("VIEWER", 403)]
)
def test_who_may_ask_for_a_preview(client, engine, add_member, role, ask):
    playlist_id, _ = _ready(client, engine)
    assert _ask(add_member(role), playlist_id).status_code == ask


def test_removing_a_track_erases_the_videos_it_is_in(client, engine, media):
    playlist_id, [first, _] = _ready(client, engine, "Dawn", "Dusk")
    _ask(client, playlist_id)
    url, path = _worker(engine, media), _saved(engine).storage_path
    other, _ = _ready(client, engine, "Noon")
    _ask(client, other)
    kept_url, kept = _worker(engine, media), _saved(engine).storage_path

    removed = client.post(f"{API}/tracks/{first}/remove", json={"reason": "MISTAKE"})
    assert removed.status_code == 200 and removed.json()["audio_erased_at"]
    assert path not in media.objects and kept in media.objects
    assert client.get(url).status_code == 409
    assert client.get(kept_url).status_code == 200


def test_a_copyright_removal_erases_videos_with_the_same_recording(client, engine, media):
    _, [first] = _ready(client, engine, "Dawn")
    playlist_id, _ = _ready(client, engine, "The same file under another name")
    _ask(client, playlist_id)
    _worker(engine, media)
    path = _saved(engine).storage_path
    claim = {"reason": "COPYRIGHT", "note": "Claim from Acme Records"}
    assert client.post(f"{API}/tracks/{first}/remove", json=claim).status_code == 200
    assert path not in media.objects


def test_a_video_that_is_being_made_keeps_the_removal_open(client, engine, media):
    playlist_id, [track_id] = _ready(client, engine)
    _ask(client, playlist_id)
    _worker(engine, media, stage="PROCESSING", job="PROCESSING")
    url = f"{API}/tracks/{track_id}/remove"
    assert client.post(url, json={"reason": "MISTAKE"}).json()["audio_erased_at"] is None

    path = _saved(engine).storage_path
    media.objects[path] = (b"mp4", "video/mp4")  # saved a moment after the removal
    with Session(engine) as db:
        stage = db.scalars(select(JobStage).where(JobStage.stage == "render")).one()
        stage.status, stage.finished_at = "FAILED", utc_now()
        db.commit()
    assert client.post(url, json={"reason": "MISTAKE"}).json()["audio_erased_at"]
    assert path not in media.objects


def test_a_withdrawn_approval_stays_withdrawn_for_the_video(client, engine, media):
    playlist_id, [track_id] = _ready(client, engine)
    _ask(client, playlist_id)
    url = _worker(engine, media)
    revoke(client, track_id, "Licence withdrawn")
    assert client.get(url).status_code == 409
    complete_rights(client, track_id, terms_ref="Provider terms v4")  # reopens the track
    assert client.get(f"{API}/tracks/{track_id}").json()["rights_status"] == "PENDING"
    assert client.get(url).status_code == 409


def test_an_edit_that_only_needs_a_new_review_does_not_hide_the_video(client, engine, media):
    playlist_id, [track_id] = _ready(client, engine)
    _ask(client, playlist_id)
    url = _worker(engine, media)
    complete_rights(client, track_id, terms_ref="Provider terms v4")
    assert client.get(url).status_code == 200


def test_a_claimed_recording_is_hidden_even_if_its_video_cannot_be_erased(
    client, engine, media, monkeypatch
):
    _, [first] = _ready(client, engine, "Dawn")
    playlist_id, [other] = _ready(client, engine, "Other")
    _ask(client, playlist_id)
    url = _worker(engine, media)
    checked_audio(client, engine, other, wav(5))  # the other track has new audio by now

    def broken(path):
        raise StorageError("delete failed")

    monkeypatch.setattr(media, "delete", broken)
    claim = {"reason": "COPYRIGHT", "note": "Claim from Acme Records"}
    removed = client.post(f"{API}/tracks/{first}/remove", json=claim).json()
    assert removed["audio_erased_at"] is None
    assert client.get(f"{API}/tracks/{other}").json()["rights_status"] != "REJECTED"
    assert client.get(url).status_code == 409
