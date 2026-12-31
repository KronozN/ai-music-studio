import pytest
from ams_core.jobs import JobStatus
from ams_db.models import JobStage, ProductionJob
from ams_db.models.common import utc_now
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.orm import Session
from test_audio_files import wav

from app.db import engine as app_engine
from app.services import audio_checks

API = "/api/v1"
REPORT = {
    "verdict": "WARNINGS",
    "findings": [{"level": "WARNING", "message": "The music is very quiet."}],
    "expected_ms": 3000,
    "decoded_ms": 3000,
    "decode_errors": 0,
    "loudness_lufs": -30.2,
    "true_peak_dbtp": -12.0,
    "sample_peak_dbfs": -12.1,
    "flat_peaks": 0.0,
    "silences": [],
}


def _track(client):
    body = {"title": "Dawn", "source_type": "AI_GENERATED"}
    return client.post(f"{API}/tracks", json=body).json()["id"]


def _upload(client, track_id, data=None):
    files = {"file": ("a.wav", data or wav(), "audio/wav")}
    return client.post(f"{API}/tracks/{track_id}/audio", files=files)


def _url(client, track_id):
    audio_id = client.get(f"{API}/tracks/{track_id}").json()["audio"]["id"]
    return f"{API}/tracks/{track_id}/audio/{audio_id}/check"


def _jobs(engine):
    with Session(engine) as db:
        return list(db.scalars(select(ProductionJob).order_by(ProductionJob.created_at)))


def _finish(engine, status=JobStatus.COMPLETED, output=REPORT, error=None):
    with Session(engine) as db:
        job = db.scalars(select(ProductionJob).order_by(ProductionJob.created_at.desc())).first()
        job.status, job.finished_at, job.error = status.value, utc_now(), error
        db.add(
            JobStage(
                workspace_id=job.workspace_id,
                job_id=job.id,
                stage="check",
                attempt=1,
                status="COMPLETED" if output else "FAILED",
                output=output,
                finished_at=utc_now(),
            )
        )
        db.commit()


def checked_audio(client, engine, track_id, data=None, **report):
    """Give the track an audio file whose check has finished."""
    assert _upload(client, track_id, data).status_code == 201
    _finish(engine, output={**REPORT, "verdict": "PASSED", "findings": [], **report})


def test_an_upload_starts_a_check_and_its_report_can_be_read(client, engine):
    track_id = _track(client)
    audio_id = _upload(client, track_id).json()["audio"]["id"]

    [job] = _jobs(engine)
    assert (job.kind, job.media_asset_id, job.playlist_id) == ("AUDIO_CHECK", audio_id, None)
    assert job.source_url.startswith("https://storage.test/audio/")
    waiting = client.get(_url(client, track_id))
    assert waiting.json()["status"] == "PENDING"
    assert "token" not in waiting.text
    assert "token" not in client.get(f"{API}/jobs/{job.id}").text  # the link is a secret

    _finish(engine)
    done = client.get(_url(client, track_id)).json()
    assert done["status"] == "COMPLETED"
    assert done["report"]["verdict"] == "WARNINGS"
    assert done["report"]["loudness_lufs"] == -30.2


def test_the_same_file_again_starts_nothing_and_a_new_file_starts_over(client, engine):
    track_id = _track(client)
    _upload(client, track_id)
    _finish(engine)
    _upload(client, track_id)
    assert len(_jobs(engine)) == 1

    _upload(client, track_id, wav(5))
    check = client.get(_url(client, track_id)).json()
    assert (check["status"], check["report"]) == ("PENDING", None)


def test_starting_by_hand_reuses_a_waiting_check_with_a_fresh_link(client, engine):
    track_id = _track(client)
    _upload(client, track_id)
    first = _jobs(engine)[0].source_url
    assert client.post(_url(client, track_id)).status_code == 202
    [job] = _jobs(engine)
    assert job.source_url != first

    _finish(engine, JobStatus.FAILED, None, "The link to the audio file has expired.")
    assert "expired" in client.get(_url(client, track_id)).json()["error"]
    assert client.post(_url(client, track_id)).json()["status"] == "PENDING"
    assert len(_jobs(engine)) == 2


def test_an_upload_succeeds_even_if_its_check_cannot_start(client, media, engine):
    media.fail_sign = True
    track_id = _track(client)
    response = _upload(client, track_id)
    assert response.status_code == 201
    assert response.json()["audio"] is not None
    assert _jobs(engine) == []
    assert client.post(_url(client, track_id)).status_code == 503


def test_the_track_and_the_file_must_exist(client):
    track_id = _track(client)
    unknown = f"{API}/tracks/{track_id}/audio/999999/check"
    assert client.get(unknown).status_code == 404
    assert client.post(unknown).status_code == 409
    _upload(client, track_id)
    url = _url(client, track_id)
    client.post(f"{API}/tracks/{track_id}/remove", json={"reason": "MISTAKE"})
    assert client.get(url).status_code == 404
    assert client.post(url).status_code == 404


def test_a_result_always_belongs_to_the_file_that_was_asked_about(client, engine):
    track_id = _track(client)
    _upload(client, track_id)
    old = _url(client, track_id)
    _finish(engine)
    _upload(client, track_id, wav(5))
    assert client.get(old).json()["report"]["verdict"] == "WARNINGS"  # still about the old file
    refused = client.post(old)
    assert refused.status_code == 409
    assert "replaced" in refused.json()["detail"]
    assert client.get(_url(client, track_id)).json()["status"] == "PENDING"


def test_a_failed_check_is_started_again_from_the_track_only(client, engine):
    track_id = _track(client)
    _upload(client, track_id)
    _finish(engine, JobStatus.FAILED, None, "The link to the audio file has expired.")
    [job] = _jobs(engine)
    refused = client.post(f"{API}/jobs/{job.id}/retry")
    assert refused.status_code == 409
    assert "track" in refused.json()["detail"]


def test_a_database_problem_with_the_check_does_not_fail_the_upload(client, engine, monkeypatch):
    def broken(*args):
        raise OperationalError("insert", {}, Exception("connection lost"))

    monkeypatch.setattr(audio_checks, "start", broken)
    track_id = _track(client)
    response = _upload(client, track_id)
    assert response.status_code == 201, response.text
    assert response.json()["audio"] is not None


def test_a_database_error_does_not_show_values():
    with pytest.raises(DBAPIError) as caught, app_engine.connect() as conn:
        conn.execute(text("select cast(:link as integer)"), {"link": "x?token=secret-token"})
    assert "[parameters" not in str(caught.value) or "hidden" in str(caught.value)


@pytest.mark.parametrize(("role", "start"), [("PRODUCER", 202), ("REVIEWER", 403), ("VIEWER", 403)])
def test_who_may_start_and_read(client, add_member, make_client, role, start):
    track_id = _track(client)
    _upload(client, track_id)
    url, member = _url(client, track_id), add_member(role)
    assert member.get(url).status_code == 200
    assert member.post(url).status_code == start
    stranger = make_client()
    assert stranger.get(url).status_code == 404
    assert stranger.post(url).status_code == 404


def test_a_playlist_cannot_start_one(client):
    body = {"name": "Night", "genres": ["lofi"], "target_duration_minutes": 30}
    playlist = client.post(f"{API}/playlists", json=body).json()["id"]
    response = client.post(
        f"{API}/playlists/{playlist}/jobs",
        json={"kind": "AUDIO_CHECK", "cost_cap_aud": 0},
        headers={"Idempotency-Key": "12345678"},
    )
    assert response.status_code == 409
