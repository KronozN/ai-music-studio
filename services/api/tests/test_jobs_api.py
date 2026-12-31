import uuid

import pytest
from ams_core.jobs import PIPELINES, JobStatus
from ams_core.planning import Brief, PlanTrack, plan_output
from ams_db.jobs import lock_job, move
from ams_db.models import JobStage
from ams_db.models.common import utc_now
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.repositories import jobs as repo

API = "/api/v1"
PLAYLIST = {"name": "Night Drive", "genres": ["lofi"], "target_duration_minutes": 30}
CHECK = {"kind": "PIPELINE_CHECK", "cost_cap_aud": "0"}


def _playlist(client):
    return client.post(f"{API}/playlists", json=PLAYLIST).json()["id"]


def _create(client, playlist_id, key="key-00001", **fields):
    return client.post(
        f"{API}/playlists/{playlist_id}/jobs",
        json={**CHECK, **fields},
        headers={"Idempotency-Key": key},
    )


@pytest.fixture
def playlist_id(client):
    return _playlist(client)


@pytest.fixture
def job_id(client, playlist_id):
    return _create(client, playlist_id).json()["id"]


@pytest.fixture
def advance(engine):
    """Move a job as the worker would."""

    def _advance(job_id, *statuses):
        with Session(engine) as db, db.begin():
            job = lock_job(db, uuid.UUID(job_id))
            for status in statuses:
                move(job, JobStatus(status), by_person=False)

    return _advance


def test_a_job_is_saved_as_pending_and_listed(client, playlist_id):
    created = _create(client, playlist_id)
    assert created.status_code == 202, created.text
    job = created.json()
    assert (job["status"], job["stages"], job["finished_at"]) == ("PENDING", [], None)
    assert [(s["name"], s["gate"], s["status"]) for s in job["steps"]] == [
        ("prepare", False, "NOT_STARTED"),
        ("review", True, "NOT_STARTED"),
        ("finish", False, "NOT_STARTED"),
    ]
    assert client.get(f"{API}/jobs/{job['id']}").json() == job
    assert [j["id"] for j in client.get(f"{API}/playlists/{playlist_id}/jobs").json()] == [
        job["id"]
    ]


def test_repeating_a_request_returns_the_same_job(client, playlist_id):
    first, second = _create(client, playlist_id), _create(client, playlist_id)
    assert first.json()["id"] == second.json()["id"]
    assert len(client.get(f"{API}/playlists/{playlist_id}/jobs").json()) == 1


def test_a_parallel_duplicate_also_returns_the_same_job(client, playlist_id, monkeypatch):
    """The other request commits between our look-up and our insert."""
    first = _create(client, playlist_id).json()["id"]
    real, calls = repo.get_by_key, []

    def miss_once(*args):
        calls.append(args)
        return None if len(calls) == 1 else real(*args)

    monkeypatch.setattr(repo, "get_by_key", miss_once)
    assert _create(client, playlist_id).json()["id"] == first
    assert len(calls) == 2


def test_a_key_cannot_be_reused_for_a_different_job(client, playlist_id):
    _create(client, playlist_id)
    assert _create(client, playlist_id, cost_cap_aud="5").status_code == 409
    assert _create(client, _playlist(client)).status_code == 409


@pytest.mark.parametrize(
    "fields", [{"cost_cap_aud": "-1"}, {"cost_cap_aud": None}, {"kind": "NOPE"}]
)
def test_invalid_jobs_are_refused(client, playlist_id, fields):
    assert _create(client, playlist_id, **fields).status_code == 422


def test_the_idempotency_key_is_required(client, playlist_id):
    assert client.post(f"{API}/playlists/{playlist_id}/jobs", json=CHECK).status_code == 422


def test_a_waiting_plan_is_shown_with_its_cost(client, engine, playlist_id, advance):
    """Uses the worker's own function for the stored plan, so both sides agree on its shape."""
    created = _create(client, playlist_id, kind="PLAYLIST_PLAN", cost_cap_aud="0.50").json()
    assert (created["plan"], created["cost_aud"]) == (None, "0")
    advance(created["id"], "PROCESSING")
    old, new = (PlanTrack(str(uuid.uuid4()), t, None, 60, "APPROVED") for t in ("Old", "New"))
    output = plan_output(
        brief=Brief("Night", None, ("lofi",), None, 1800),
        library=[old, new],
        current=[old],
        track_ids=[new.id],
        summary="Because.",
        provider="fake",
    )
    with Session(engine) as db, db.begin():
        job = lock_job(db, uuid.UUID(created["id"]))
        for attempt, status in enumerate(("FAILED", "COMPLETED"), start=1):
            db.add(
                JobStage(
                    workspace_id=job.workspace_id,
                    job_id=job.id,
                    stage="plan",
                    attempt=attempt,
                    status=status,
                    finished_at=utc_now(),
                    cost_aud="0.10",
                    output=output if status == "COMPLETED" else None,
                )
            )
    advance(created["id"], "PENDING_REVIEW")
    job = client.get(f"{API}/jobs/{created['id']}").json()
    assert float(job["cost_aud"]) == 0.2
    assert [(t["title"], t["is_new"]) for t in job["plan"]["tracks"]] == [("New", True)]
    assert [t["title"] for t in job["plan"]["removed"]] == ["Old"]
    assert (job["plan"]["known_seconds"], job["plan"]["target_seconds"]) == (60, 1800)


def test_a_kind_that_cannot_run_yet_is_refused(client, playlist_id, monkeypatch):
    monkeypatch.delitem(PIPELINES, "PLAYLIST_PLAN")
    response = _create(client, playlist_id, kind="PLAYLIST_PLAN")
    assert response.status_code == 409
    assert "not available yet" in response.json()["detail"]


def test_a_decision_is_recorded_with_the_person_who_made_it(client, engine, job_id, advance):
    advance(job_id, "PROCESSING")
    with engine.begin() as conn:
        conn.execute(
            text(
                "insert into job_stages (workspace_id, job_id, stage, attempt, status, finished_at)"
                " select workspace_id, id, 'prepare', 1, 'COMPLETED', now() from production_jobs"
            )
        )
    advance(job_id, "PENDING_REVIEW")
    waiting = client.get(f"{API}/jobs/{job_id}").json()["steps"]
    assert [s["status"] for s in waiting] == ["COMPLETED", "WAITING", "NOT_STARTED"]

    decided = client.post(f"{API}/jobs/{job_id}/decision", json={"decision": "APPROVED"})
    assert decided.status_code == 200, decided.text
    assert decided.json()["status"] == "APPROVED"
    assert [s["stage"] for s in decided.json()["stages"]] == ["prepare", "review"]
    steps = [s["status"] for s in decided.json()["steps"]]
    assert steps == ["COMPLETED", "APPROVED", "NOT_STARTED"]
    with engine.connect() as conn:
        output = conn.execute(
            text("select output from job_stages where stage = 'review'")
        ).scalar_one()
    assert output["decision"] == "APPROVED"
    assert output["decided_by"] == "user@example.com"

    again = client.post(f"{API}/jobs/{job_id}/decision", json={"decision": "REJECTED"})
    assert again.status_code == 409


def test_a_job_cannot_be_decided_before_its_review(client, job_id):
    response = client.post(f"{API}/jobs/{job_id}/decision", json={"decision": "APPROVED"})
    assert response.status_code == 409


def test_cancelling_is_final(client, job_id):
    cancelled = client.post(f"{API}/jobs/{job_id}/cancel").json()
    assert cancelled["status"] == "CANCELLED"
    assert cancelled["finished_at"] is not None
    assert client.post(f"{API}/jobs/{job_id}/cancel").status_code == 409
    assert client.post(f"{API}/jobs/{job_id}/retry").status_code == 409


def test_a_failed_job_can_be_retried(client, job_id, advance):
    assert client.post(f"{API}/jobs/{job_id}/retry").status_code == 409  # not failed yet
    advance(job_id, "PROCESSING", "FAILED")
    retried = client.post(f"{API}/jobs/{job_id}/retry").json()
    assert (retried["status"], retried["finished_at"]) == ("PENDING", None)


ACTIONS = [
    ("get", "", None),
    ("post", "/cancel", None),
    ("post", "/retry", None),
    ("post", "/decision", {"decision": "APPROVED"}),
]


@pytest.mark.parametrize(("method", "path", "body"), ACTIONS)
def test_another_workspaces_job_looks_missing(client, make_client, job_id, method, path, body):
    response = make_client().request(method, f"{API}/jobs/{job_id}{path}", json=body)
    assert response.status_code == 404
    assert client.get(f"{API}/jobs/{job_id}").json()["status"] == "PENDING"


def test_another_workspaces_playlist_cannot_get_or_list_jobs(make_client, playlist_id):
    other = make_client()
    assert _create(other, playlist_id).status_code == 404
    assert other.get(f"{API}/playlists/{playlist_id}/jobs").status_code == 404


@pytest.mark.parametrize(("method", "path", "body"), ACTIONS[1:])
def test_a_viewer_can_look_but_not_act(add_member, playlist_id, job_id, method, path, body):
    viewer = add_member("VIEWER")
    assert viewer.get(f"{API}/jobs/{job_id}").status_code == 200
    assert viewer.request(method, f"{API}/jobs/{job_id}{path}", json=body).status_code == 403
    assert _create(viewer, playlist_id, key="key-viewer").status_code == 403


def test_a_playlist_with_an_unmeasured_track_cannot_be_planned(client, playlist_id):
    track = client.post(
        f"{API}/tracks", json={"title": "Dawn", "source_type": "AI_GENERATED"}
    ).json()
    client.post(f"{API}/playlists/{playlist_id}/tracks", json={"track_id": track["id"]})
    refused = _create(client, playlist_id, kind="PLAYLIST_PLAN")
    assert refused.status_code == 409
    assert refused.json()["blockers"] == ["'Dawn' has no length."]
    assert _create(client, playlist_id, key="key-check").status_code == 202  # needs no lengths

    client.patch(f"{API}/tracks/{track['id']}", json={"duration_seconds": 200})
    assert _create(client, playlist_id, kind="PLAYLIST_PLAN").status_code == 202
