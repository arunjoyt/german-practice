"""The question check results and the question metrics of a run (DESIGN-M2b §2.1, §2.3). No AI call."""

from evals.metrics import QUESTION_METRICS, QuestionCounts, fully_labeled, question_check, summary_metrics
from evals.sheet import RowLabels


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


def test_the_question_metrics_leave_out_empty_labels():
    rows = [
        RowLabels({"correct_german": False, "a1": True, "meaning_matches": True}),
        RowLabels({"correct_german": True, "a1": False}),
        RowLabels(),
    ]
    found = {m.item: (m.count(rows).n, m.count(rows).of) for m in QUESTION_METRICS}
    assert found == {"correct_german": (1, 2), "a1": (1, 2), "meaning_matches": (1, 1)}
    assert fully_labeled(rows)
    assert not fully_labeled(rows[1:]) and not fully_labeled([])
