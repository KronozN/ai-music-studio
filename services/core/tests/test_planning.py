import pytest
from ams_core.planning import MAX_PLAN_TRACKS, PlanTrack, plan_problem

LIBRARY = [PlanTrack(str(i), f"T{i}", None, None, "APPROVED") for i in range(MAX_PLAN_TRACKS + 1)]


def test_a_good_plan_has_no_problem():
    assert plan_problem(["2", "1"], LIBRARY) is None


@pytest.mark.parametrize(
    ("ids", "words"),
    [
        ([], "did not choose"),
        (["1", "1"], "twice"),
        (["1", "nope"], "not in your library"),
        ([t.id for t in LIBRARY], "more than"),
    ],
)
def test_bad_plans_are_explained(ids, words):
    assert words in plan_problem(ids, LIBRARY)
