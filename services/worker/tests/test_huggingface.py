import json
from decimal import Decimal

import httpx
import pytest
from ams_core.planning import Brief, PlanTrack
from pydantic import SecretStr

from ams_worker.errors import PermanentStepError, StepError
from ams_worker.huggingface import MAX_OUTPUT_TOKENS, HuggingFacePlanner

BRIEF = Brief("Night", "Slow", ("lofi",), "calm", 600)
LIBRARY = [
    PlanTrack("uuid-a", "Ålesund", "Ana", 300, "APPROVED"),
    PlanTrack("uuid-b", "Beta", None, 280, "PENDING"),
]
TOKEN = "hf_very-secret"


def _reply(content, *, finish="stop", usage=(1000, 500)):
    body = {"choices": [{"message": {"content": content}, "finish_reason": finish}]}
    if usage:
        body["usage"] = {"prompt_tokens": usage[0], "completion_tokens": usage[1]}
    return httpx.Response(200, json=body)


GOOD = json.dumps({"tracks": [2, 1], "summary": "Calm."})


def _planner(answer, seen=None, token=TOKEN):
    def handle(request):
        if seen is not None:
            seen.append(request)
        if isinstance(answer, Exception):
            raise answer
        return answer

    client = httpx.Client(transport=httpx.MockTransport(handle))
    return HuggingFacePlanner(token and SecretStr(token), "parasail", Decimal(2), client)


def test_a_plan_is_read_back_with_its_cost():
    seen = []
    draft = _planner(_reply(GOOD), seen).draft(BRIEF, LIBRARY)
    assert draft.track_ids == ["uuid-b", "uuid-a"]
    assert draft.summary == "Calm."
    # (1000 x 0.24 + 500 x 2.20) / 1,000,000 US dollars, times 2
    assert draft.cost_aud == Decimal("0.00268")
    assert (draft.reply.input_tokens, draft.reply.output_tokens) == (1000, 500)

    (request,) = seen
    assert str(request.url) == "https://router.huggingface.co/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {TOKEN}"
    body = json.loads(request.content)
    assert body["model"] == "Qwen/Qwen3.8-27B:parasail"
    assert body["response_format"]["json_schema"]["strict"] is True
    assert body["response_format"]["json_schema"]["schema"]["additionalProperties"] is False
    assert "uuid-a" not in request.content.decode()
    assert "Ålesund" in body["messages"][1]["content"]
    assert TOKEN not in json.dumps(draft.reply.messages)


def test_the_highest_cost_covers_the_whole_request_and_answer():
    seen = []
    planner = _planner(_reply(GOOD), seen)
    planner.draft(BRIEF, LIBRARY)
    tokens_at_most = len(seen[0].content)
    least = (tokens_at_most * Decimal("0.24") + MAX_OUTPUT_TOKENS * Decimal("2.20")) / 1_000_000 * 2
    assert least <= planner.highest_cost_aud(BRIEF, LIBRARY) < Decimal("0.10")


@pytest.mark.parametrize(
    ("reply", "words"),
    [
        (_reply(GOOD, finish="length"), "cut off"),
        (_reply("Sure! Here is a plan"), "right format"),
        (_reply(None), "right format"),
        (_reply('{"tracks": ["1"], "summary": "x"}'), "right format"),
        (_reply('{"tracks": [1]}'), "right format"),
    ],
)
def test_an_unusable_answer_is_tried_again_and_still_paid_for(reply, words):
    with pytest.raises(StepError, match=words) as caught:
        _planner(reply).draft(BRIEF, LIBRARY)
    assert not isinstance(caught.value, PermanentStepError)
    assert caught.value.cost_aud == Decimal("0.00268")
    assert caught.value.reply is not None


def test_a_number_outside_the_library_is_not_guessed():
    reply = _reply('{"tracks": [0, 3, 1], "summary": "x"}')
    assert _planner(reply).draft(BRIEF, LIBRARY).track_ids == ["unknown-0", "unknown-3", "uuid-a"]


@pytest.mark.parametrize("usage", [None, (None, 5), (-1, 5), ("7", 5)])
def test_a_cost_that_was_not_reported_stays_unknown(usage):
    assert _planner(_reply(GOOD, usage=usage)).draft(BRIEF, LIBRARY).cost_aud is None


@pytest.mark.parametrize(
    ("answer", "permanent", "cost"),
    [
        (httpx.Response(401, text=TOKEN), True, 0),
        (httpx.Response(403), True, 0),
        (httpx.Response(402), True, 0),
        (httpx.Response(400), True, 0),
        (httpx.Response(302, headers={"location": "https://elsewhere.example"}), True, 0),
        (httpx.Response(429), False, 0),
        (httpx.Response(425), False, 0),
        (httpx.Response(408), False, None),
        (httpx.ConnectError("x"), False, 0),
        (httpx.Response(503), False, None),
        (httpx.ReadTimeout("x"), False, None),
        (httpx.Response(200, text="<html>"), False, None),
        (httpx.Response(200, json={"choices": []}), False, None),
        (httpx.Response(200, json=[]), False, None),
        (httpx.Response(200, json={"choices": [{"message": "x"}]}), False, None),
    ],
)
def test_failures_say_whether_to_retry_and_what_they_cost(answer, permanent, cost, caplog):
    seen = []
    with pytest.raises(StepError) as caught:
        _planner(answer, seen).draft(BRIEF, LIBRARY)
    assert isinstance(caught.value, PermanentStepError) is permanent
    assert caught.value.cost_aud == cost
    assert len(seen) == 1  # never repeated or redirected behind the job's back
    assert TOKEN not in str(caught.value) + caplog.text


def test_a_missing_key_is_explained_without_a_call():
    seen = []
    with pytest.raises(PermanentStepError, match="LLM_API_KEY"):
        _planner(_reply(GOOD), seen, token=None).draft(BRIEF, LIBRARY)
    assert seen == []


def test_a_reply_that_stopped_while_thinking_is_kept_with_its_cost():
    body = {
        "choices": [{"message": {"reasoning": "Hmm"}, "finish_reason": "length"}],
        "usage": {"prompt_tokens": 1000, "completion_tokens": 500},
    }
    with pytest.raises(StepError, match="cut off") as caught:
        _planner(httpx.Response(200, json=body)).draft(BRIEF, LIBRARY)
    assert caught.value.cost_aud == Decimal("0.00268")
    assert caught.value.reply.output_tokens == 500


@pytest.mark.parametrize(
    ("answer", "seconds"),
    [
        (httpx.Response(429, headers={"retry-after": "45"}), 45),
        (httpx.Response(503, headers={"retry-after": "999999"}), 600),
        (httpx.Response(429, headers={"retry-after": "Thu, 31 Dec 2026 05:00:00 GMT"}), 30),
        (httpx.Response(500), 30),
        (httpx.ReadTimeout("x"), 30),
        (httpx.ConnectError("x"), 30),
    ],
)
def test_a_struggling_service_is_given_time(answer, seconds):
    with pytest.raises(StepError) as caught:
        _planner(answer).draft(BRIEF, LIBRARY)
    assert caught.value.retry_after == seconds


def test_spaces_around_a_pasted_key_are_ignored():
    seen = []
    _planner(_reply(GOOD), seen, token=f" {TOKEN}\n").draft(BRIEF, LIBRARY)
    assert seen[0].headers["authorization"] == f"Bearer {TOKEN}"


@pytest.mark.parametrize("token", ["hf_a b", "\u201chf_abc\u201d", "hf_\x00a"])
def test_a_key_that_cannot_be_right_is_explained_without_a_call(token):
    seen = []
    with pytest.raises(PermanentStepError, match="Paste it again") as caught:
        _planner(_reply(GOOD), seen, token=token).draft(BRIEF, LIBRARY)
    assert (seen, caught.value.cost_aud) == ([], 0)
    assert token not in str(caught.value)
