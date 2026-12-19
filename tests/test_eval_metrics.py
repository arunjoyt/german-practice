"""The values of a run (DESIGN-M4c §2.7). No AI call."""

from evals.metrics import QuestionCalls, Transcript, answered_turns, invalid_questions, mistake_turns, summary_metrics


def calls(*outcomes: str) -> list[dict]:
    return [{"kind": "question", "outcome": o} for o in outcomes] + [{"kind": "check", "outcome": "timeout"}]


def test_each_question_call_is_one_request():
    q = QuestionCalls.of([Transcript([], calls("ok", "invalid_question", "timeout", "error", "ok_repeated_topic"))])
    assert (q.calls, q.ok, q.invalid, q.timeout, q.error) == (5, 2, 1, 1, 1)
    assert q.invalid_share == 0.2 and q.failed_share == 0.6


def test_no_question_call_gives_no_share():
    q = QuestionCalls.of([Transcript([], [])])
    assert q.invalid_share is None and q.failed_share is None


def test_mistake_turns():
    turns = [{"seq": 1, "source": "tutor"}, {"seq": 2, "source": "mistake"}]
    assert mistake_turns(Transcript(turns, [])) == 1


def test_row_evaluators():
    outputs = {"turns": [{"seq": 1, "answered_at": "x"}, {"seq": 2, "answered_at": None}], "ai_calls": calls("ok")}
    assert answered_turns({"turns": 2}, outputs)["score"] == 0.5
    assert invalid_questions({"turns": 2}, outputs) == {"key": "invalid_questions", "score": 0.0, "comment": "0/1"}
    assert answered_turns({"turns": 2}, None)["score"] is None
    assert invalid_questions({"turns": 2}, None)["score"] is None


def test_summary_adds_the_calls_of_all_scenarios():
    outputs = [{"turns": [], "ai_calls": calls("ok", "ok")}, {"turns": [], "ai_calls": calls("invalid_question")}, None]
    assert summary_metrics(outputs) == [
        {"key": "run_invalid_questions", "score": 1 / 3},
        {"key": "run_failed_questions", "score": 1 / 3},
    ]
