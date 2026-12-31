"""The database's own guarantees for jobs, which hold even if application code is wrong."""

import uuid

import pytest
from ams_core.jobs import FINISHED, JobKind, JobStatus, StageStatus
from ams_db.models import JobStage, ProductionJob
from ams_db.models.common import utc_now
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

PLAYLIST = {"name": "Night Drive", "genres": ["lofi"], "target_duration_minutes": 30}


def _playlist(client):
    created = client.post("/api/v1/playlists", json=PLAYLIST)
    assert created.status_code == 201, created.text
    workspace_id = client.get("/api/v1/me").json()["workspace"]["id"]
    return {
        "workspace_id": uuid.UUID(workspace_id),
        "playlist_id": uuid.UUID(created.json()["id"]),
    }


@pytest.fixture
def save(engine):
    def _save(row):
        with Session(engine, expire_on_commit=False) as session:
            session.add(row)
            session.commit()
        return row

    return _save


@pytest.fixture
def job(client, save):
    """Builds and saves a valid job. Keyword arguments override single fields."""
    scope = _playlist(client)

    def _job(**fields):
        values = {
            **scope,
            "kind": "PLAYLIST_PLAN",
            "idempotency_key": str(uuid.uuid4()),
            "cost_cap_aud": 1,
            "requested_by": "user@example.com",
            "requested_by_id": uuid.uuid4(),
        }
        return save(ProductionJob(**{**values, **fields}))

    return _job


def _stage(job, **fields):
    values = {"workspace_id": job.workspace_id, "job_id": job.id, "stage": "plan", "attempt": 1}
    values["lease_expires_at"] = utc_now()
    return JobStage(**{**values, **fields})


def test_the_database_accepts_exactly_the_shared_vocabulary(job, save):
    for kind in JobKind:
        if kind is not JobKind.AUDIO_CHECK:  # about an audio file: see test_audio_checks.py
            job(kind=kind.value)
    for status in JobStatus:
        job(status=status.value, finished_at=utc_now() if status in FINISHED else None)
    for status in StageStatus:
        done = None if status is StageStatus.PROCESSING else utc_now()
        save(_stage(job(), status=status.value, finished_at=done))


@pytest.mark.parametrize(
    "fields",
    [
        {"status": "QUEUED"},
        {"kind": "SOMETHING_ELSE"},
        {"kind": "AUDIO_CHECK"},  # needs an audio file, not a playlist
        {"playlist_id": None},
        {"source_url": "https://example.com"},
        {"cost_cap_aud": -1},
        {"cost_cap_aud": None},
        {"requested_by_id": None},
        {"status": "COMPLETED"},  # finished without a finish time
        {"finished_at": utc_now()},  # a finish time while still pending
    ],
)
def test_invalid_jobs_are_refused(job, fields):
    with pytest.raises(IntegrityError):
        job(**fields)


def test_a_repeated_request_cannot_create_a_second_job(job):
    job(idempotency_key="same")
    with pytest.raises(IntegrityError, match="production_jobs_idempotency_key"):
        job(idempotency_key="same")


def test_two_workspaces_can_use_the_same_idempotency_key(job, make_client):
    job(idempotency_key="same")
    job(idempotency_key="same", **_playlist(make_client()))


def test_a_job_cannot_point_at_another_workspaces_playlist(job, make_client):
    other = _playlist(make_client())
    with pytest.raises(IntegrityError, match="production_jobs_playlist_fk"):
        job(playlist_id=other["playlist_id"])


def test_a_stage_cannot_point_at_another_workspaces_job(job, save, make_client):
    other = _playlist(make_client())
    with pytest.raises(IntegrityError, match="job_stages_job_fk"):
        save(_stage(job(), workspace_id=other["workspace_id"]))


@pytest.mark.parametrize("first", ["PROCESSING", "COMPLETED"])
def test_a_running_or_completed_stage_cannot_be_started_again(job, save, first):
    parent = job()
    save(_stage(parent, status=first, finished_at=utc_now() if first == "COMPLETED" else None))
    with pytest.raises(IntegrityError, match="ux_job_stages_live"):
        save(_stage(parent, attempt=2))


def test_a_running_stage_must_hold_a_lease(job, save):
    with pytest.raises(IntegrityError, match="job_stages_lease_chk"):
        save(_stage(job(), lease_expires_at=None))


def test_a_failed_stage_can_be_tried_again_under_a_new_attempt(job, save, engine):
    parent = job()
    save(_stage(parent, status="FAILED", finished_at=utc_now(), error="timed out"))
    with pytest.raises(IntegrityError, match="job_stages_attempt_key"):
        save(_stage(parent))
    save(_stage(parent, attempt=2))
    with engine.connect() as conn:
        assert conn.execute(text("select count(*) from job_stages")).scalar() == 2
