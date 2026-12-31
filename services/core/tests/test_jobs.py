from decimal import Decimal
from itertools import pairwise

import pytest
from ams_core.jobs import (
    _NEXT,
    AGENT_PERMISSIONS,
    FINISHED,
    PIPELINES,
    RUNNABLE,
    InvalidTransition,
    JobStatus,
    check_transition,
    is_runnable_kind,
    next_step,
    within_budget,
)
from ams_core.permissions import Permission


def test_every_status_has_a_transition_rule():
    assert set(_NEXT) == set(JobStatus)


def test_a_job_can_pause_for_review_and_then_complete():
    path = ["PENDING", "PROCESSING", "PENDING_REVIEW", "APPROVED", "PROCESSING", "COMPLETED"]
    for current, new in pairwise(path):
        assert check_transition(current, new, by_person=True) == new


@pytest.mark.parametrize("status", ["COMPLETED", "REJECTED", "CANCELLED"])
@pytest.mark.parametrize("new", list(JobStatus))
def test_a_closed_job_never_reopens(status, new):
    with pytest.raises(InvalidTransition):
        check_transition(status, new, by_person=True)


@pytest.mark.parametrize("status", sorted(set(JobStatus) - FINISHED))
def test_any_unfinished_job_can_be_cancelled(status):
    assert check_transition(status, "CANCELLED", by_person=True) == "CANCELLED"


@pytest.mark.parametrize(
    ("current", "new"),
    [("PENDING_REVIEW", "APPROVED"), ("PENDING_REVIEW", "REJECTED"), ("FAILED", "PENDING")],
)
def test_only_a_person_decides_a_review_or_a_retry(current, new):
    assert check_transition(current, new, by_person=True) == new
    with pytest.raises(InvalidTransition, match="Only a person"):
        check_transition(current, new, by_person=False)


def test_review_cannot_be_skipped():
    with pytest.raises(InvalidTransition):
        check_transition("PENDING_REVIEW", "PROCESSING", by_person=True)


@pytest.mark.parametrize(("current", "new"), [("NOPE", "PENDING"), ("PENDING", "NOPE")])
def test_unknown_statuses_are_refused(current, new):
    with pytest.raises(InvalidTransition, match="Unknown"):
        check_transition(current, new, by_person=True)


def test_agents_can_never_review_rights_publish_or_request_renders():
    assert AGENT_PERMISSIONS == {Permission.READ, Permission.EDIT_CONTENT}


@pytest.mark.parametrize(
    ("spent", "cost", "cap", "allowed"),
    [
        ("0", "1", "1", True),
        ("0.5", "0.51", "1", False),
        ("0", "0", "0", True),
        ("0", "0.01", "0", False),
    ],
)
def test_budget(spent, cost, cap, allowed):
    assert within_budget(Decimal(spent), Decimal(cost), Decimal(cap)) is allowed


def test_a_negative_cost_is_an_error():
    with pytest.raises(ValueError, match="negative"):
        within_budget(Decimal(0), Decimal(-1), Decimal(1))


def test_every_status_is_finished_runnable_or_waiting_for_a_person():
    assert set(JobStatus) == FINISHED | RUNNABLE | {JobStatus.PENDING_REVIEW}
    assert not FINISHED & RUNNABLE


def test_steps_run_in_order_and_then_stop():
    done, seen = set(), []
    while step := next_step("PIPELINE_CHECK", done):
        seen.append((step.name, step.gate))
        done.add(step.name)
    assert seen == [("prepare", False), ("review", True), ("finish", False)]


def test_step_names_are_unique_within_a_pipeline():
    for steps in PIPELINES.values():
        assert len({s.name for s in steps}) == len(steps)


def test_a_kind_without_a_pipeline_is_not_runnable():
    assert is_runnable_kind("PIPELINE_CHECK")
    assert not is_runnable_kind("PLAYLIST_PLAN")
    assert not is_runnable_kind("NOPE")
