"""The question check results of a run (DESIGN-M2b §2.1). No AI call."""

from evals.metrics import QuestionCounts, question_check, summary_metrics


def test_each_row_is_one_request():
    q = QuestionCounts.of(["ok", "invalid_question", "timeout", "error", "ok", None])
    assert (q.asked, q.valid, q.invalid, q.timeout, q.error) == (6, 2, 1, 1, 2)
    assert q.valid_share == 2 / 6


def test_no_rows_give_no_share():
    assert QuestionCounts.of([]).valid_share is None


def test_a_failed_row_has_no_score():
    assert question_check({}, None) == {"key": "question_check", "score": None, "comment": "the row failed"}


def test_a_late_call_scores_zero():
    outputs = {"outcome": "timeout", "check_errors": [], "detail": ""}
    assert question_check({}, outputs) == {"key": "question_check", "score": 0.0, "comment": None}


def test_summary():
    outputs = [{"outcome": "ok"}, {"outcome": "invalid_question"}, None, {"outcome": "ok"}]
    assert summary_metrics(outputs) == [{"key": "run_valid_questions", "score": 0.5}]
