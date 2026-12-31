import threading
import time

import pytest
from ams_core.jobs import PIPELINES
from ams_db.models import ProductionJob
from sqlalchemy import func

from ams_worker.errors import StepError
from ams_worker.handlers import make_handlers
from ams_worker.providers import FakePlanner
from ams_worker.runner import WORKER_LOST, Runner

HANDLERS = make_handlers(FakePlanner())


@pytest.fixture
def make_runner(sessions):
    def _make(*, lease_seconds=30, max_retries=1, **replace) -> Runner:
        handlers = {**HANDLERS, **{("PIPELINE_CHECK", k): v for k, v in replace.items()}}
        return Runner(sessions, handlers, lease_seconds=lease_seconds, max_retries=max_retries)

    return _make


def _stages(job):
    return [(s.stage, s.attempt, s.status) for s in job.stages]


def _fail(_):
    raise RuntimeError("secret-token-123")


def test_every_working_step_has_a_handler():
    needed = {(kind, s.name) for kind, steps in PIPELINES.items() for s in steps if not s.gate}
    assert needed == set(HANDLERS)


def test_a_job_pauses_for_approval_and_then_completes(make_runner, new_job, load, approve):
    runner, job_id = make_runner(), new_job()
    assert runner.sweep() == [job_id]
    runner.run(job_id)
    job = load(job_id)
    assert job.status == "PENDING_REVIEW"
    assert _stages(job) == [("prepare", 1, "COMPLETED")]
    assert job.stages[0].output == {"playlist": "Night", "tracks": 0}

    assert runner.sweep() == []  # waiting for a person
    runner.run(job_id)  # a stray message cannot skip the review
    assert load(job_id).status == "PENDING_REVIEW"

    approve(job_id)
    assert runner.sweep() == [job_id]
    runner.run(job_id)
    job = load(job_id)
    assert job.status == "COMPLETED"
    assert job.finished_at is not None
    assert [s.stage for s in job.stages] == ["prepare", "review", "finish"]
    assert runner.sweep() == []


def test_a_failing_step_is_retried_and_then_fails_the_job(make_runner, new_job, load, person_moves):
    runner, job_id = make_runner(prepare=_fail), new_job()
    for _ in range(2):  # the first attempt and one retry
        assert runner.sweep() == [job_id]
        runner.run(job_id)
        assert load(job_id).status == "PROCESSING"
    runner.run(job_id)
    job = load(job_id)
    assert job.status == "FAILED"
    assert _stages(job) == [("prepare", 1, "FAILED"), ("prepare", 2, "FAILED")]
    assert job.error == "The step failed (RuntimeError)."  # never the message itself
    assert runner.sweep() == []

    person_moves(job_id, "PENDING", retries=1)  # a person's retry grants fresh attempts
    make_runner().run(job_id)
    assert load(job_id).status == "PENDING_REVIEW"


def test_the_same_job_run_twice_at_once_does_the_work_once(make_runner, new_job, load):
    started, release, calls = threading.Event(), threading.Event(), []

    def slow(ctx):
        calls.append(ctx.attempt)
        started.set()
        assert release.wait(10)
        return {}

    runner, job_id = make_runner(prepare=slow), new_job()
    first = threading.Thread(target=runner.run, args=(job_id,))
    first.start()
    assert started.wait(10)
    assert runner.sweep() == []
    runner.run(job_id)  # the duplicate returns at once
    release.set()
    first.join(10)
    assert calls == [1]
    assert load(job_id).status == "PENDING_REVIEW"


def test_an_abandoned_step_is_retried_and_its_late_result_is_discarded(make_runner, new_job, load):
    runner, job_id = make_runner(lease_seconds=0.05), new_job()
    claim = runner._claim(job_id)  # a worker takes the step and then freezes
    time.sleep(0.1)

    assert runner.sweep() == [job_id]
    assert load(job_id).stages[0].error == WORKER_LOST
    make_runner().run(job_id)
    assert load(job_id).status == "PENDING_REVIEW"

    assert runner._execute(claim) is False  # it wakes up too late
    assert _stages(load(job_id)) == [("prepare", 1, "FAILED"), ("prepare", 2, "COMPLETED")]


def test_a_long_step_keeps_its_lease(make_runner, new_job, load):
    def longer_than_the_lease(_):
        time.sleep(1.5)
        return {}

    runner, job_id = make_runner(lease_seconds=0.5, prepare=longer_than_the_lease), new_job()
    working = threading.Thread(target=runner.run, args=(job_id,))
    working.start()
    while working.is_alive():
        assert WORKER_LOST not in [s.error for s in load(job_id).stages]
        runner.sweep()
        working.join(0.1)
    assert _stages(load(job_id)) == [("prepare", 1, "COMPLETED")]


def test_cancelling_during_a_step_stops_the_job(make_runner, new_job, load, person_moves):
    job_id = new_job()

    def cancelled_meanwhile(_):
        person_moves(job_id, "CANCELLED")
        return {}

    runner = make_runner(prepare=cancelled_meanwhile)
    runner.run(job_id)
    job = load(job_id)
    assert job.status == "CANCELLED"
    assert _stages(job) == [("prepare", 1, "CANCELLED")]
    assert runner.sweep() == []


def test_a_kind_without_a_pipeline_fails_instead_of_looping(
    make_runner, new_job, load, monkeypatch
):
    monkeypatch.delitem(PIPELINES, "PLAYLIST_PLAN")
    runner, job_id = make_runner(), new_job(kind="PLAYLIST_PLAN")
    runner.run(job_id)
    assert load(job_id).status == "FAILED"
    assert runner.sweep() == []


def test_a_step_that_asks_to_wait_is_not_tried_again_too_soon(make_runner, new_job, load, sessions):
    calls = []

    def busy_once(_):
        calls.append(1)
        if len(calls) == 1:
            raise StepError("Too busy.", retry_after=60)
        return {}

    runner, job_id = make_runner(prepare=busy_once), new_job()
    runner.run(job_id)
    assert runner.sweep() == []
    runner.run(job_id)  # an older message
    assert (len(calls), load(job_id).status) == (1, "PROCESSING")

    with sessions.begin() as db:
        db.get(ProductionJob, job_id).run_after = func.now()
    assert runner.sweep() == [job_id]
    runner.run(job_id)
    assert (len(calls), load(job_id).status) == (2, "PENDING_REVIEW")
