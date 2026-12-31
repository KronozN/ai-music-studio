import pytest
from ams_core.planning import MAX_PLAN_TRACKS, PlanTrack, clean_text, plan_problem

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


def test_text_that_postgres_cannot_store_is_cleaned():
    assert clean_text("Calm\x00 é\n🎵\ud800") == "Calm é\n🎵"
    spaced = "45\u202fminutes\u00a0: 夜\u3000空 👩\u200d🎤"
    assert clean_text(spaced) == spaced
