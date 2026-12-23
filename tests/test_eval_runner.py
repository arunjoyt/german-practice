"""The question run (DESIGN-M2b §2.1, §7): the target, the progress lines, the raw result files, and the report.

No AI call and no LangSmith: the tutor uses the fake chat model.
"""

import json

import pytest

from evals.__main__ import remake_report
from evals.dataset import RunSize
from evals.metrics import question_check
from evals.report import report, write_report
from evals.results import OldRun, RowResult, RunInfo, load_results, write_results
from evals.runner import CallLog, Learners, Progress, QuestionAsker
from german_practice.practice import RECENT_TURNS
from german_practice.prices import Prices
from tests.fakes import Slow, call, make_llm, reply

PRICES = Prices("2026-12-04", {"fake:question": {"input": 1.0, "output": 1.0}})
INFO = RunInfo("run1", "quality", "abc1234def", "main", "2026-12-20T10:00:00+00:00", {"question": "fake:question"}, {})


def question(sentence: str, gap: str):
    return reply(call("QuestionDraft", sentence=sentence, meaning_en="Meaning.", gap=gap))


class Lines:
    def __init__(self):
        self.lines: list[str] = []

    def __call__(self, line: str) -> None:
        self.lines.append(line)


def asker(*replies, time_limits=None) -> tuple[QuestionAsker, Lines, dict]:
    calls, lines = CallLog(), Lines()
    llm, fakes = make_llm(record=calls, time_limits=time_limits, question=list(replies))
    ticks = iter(range(0, 1000, 3))
    return QuestionAsker(llm, calls, Progress(9, PRICES, clock=lambda: next(ticks), out=lines)), lines, fakes


def inputs(learner: int, number: int) -> dict:
    return {"id": f"learner-{learner:02}-question-{number:02}", "kind": "question"} | {
        "learner": learner,
        "question": number,
    }


def test_the_default_run_has_one_learner_with_ten_questions():
    examples = RunSize().examples()
    assert list(examples) == [f"learner-01-question-{n:02}" for n in range(1, 11)]
    assert all(e["inputs"]["id"] == i for i, e in examples.items())


def test_the_examples_are_in_the_order_of_the_calls():
    found = [(e["inputs"]["learner"], e["inputs"]["question"]) for e in RunSize(2, 3).examples().values()]
    assert found == [(1, 1), (1, 2), (1, 3), (2, 1), (2, 2), (2, 3)]


async def test_each_call_gets_the_earlier_sentences_of_its_learner_only():
    target, _, fakes = asker(
        question("Ich bin müde.", "bin"),
        question("Du bist hier.", "war"),  # fails the question check, so it is not in the list
        question("Er ist da.", "ist"),
        question("Wir sind alt.", "sind"),
        question("Sie sind neu.", "sind"),
    )
    for learner, number in [(1, 1), (1, 2), (1, 3), (1, 4), (2, 1)]:
        await target.ask(inputs(learner, number))
    seen = [json.loads(messages[1].content)["recent_questions"] for messages in fakes["question"].seen]
    assert seen == [[], ["Ich bin müde."], ["Ich bin müde."], ["Er ist da.", "Ich bin müde."], []]


def test_a_call_gets_no_more_sentences_than_in_the_app():
    learners = Learners()
    learners.sentences[1] = [str(n) for n in range(30)]
    assert learners.recent(1, 1) == [str(n) for n in range(29, 29 - RECENT_TURNS, -1)]


def test_a_question_out_of_order_stops():
    with pytest.raises(RuntimeError, match="question 2 of learner 1 came as number 1"):
        Learners().recent(1, 2)


async def test_a_valid_question():
    target, lines, fakes = asker(question("Ich bin müde.", "bin"))
    outputs = await target.ask(inputs(1, 1))
    assert outputs["outcome"] == "ok" and outputs["check_errors"] == []
    assert outputs["question"]["prompt"] == "Ich ___ müde."
    assert outputs["recent"] == [] and len(fakes["question"].seen) == 1
    assert [c["kind"] for c in outputs["ai_calls"]] == ["question"]
    assert question_check({}, outputs) == {"key": "question_check", "score": 1.0, "comment": None}
    assert lines.lines == ["1/9 rows, 3 s, $0.000"]
    json.dumps(outputs)  # LangSmith and the raw files get the outputs as they are


async def test_a_question_that_fails_the_question_check_is_kept_but_not_labeled():
    target, lines, _ = asker(question("Ich bin müde.", "war"))
    outputs = await target.ask(inputs(1, 1))
    assert outputs["outcome"] == "invalid_question"
    assert outputs["question"]["prompt"] == "Ich bin müde."
    assert outputs["check_errors"] == ["the gap must be in the sentence one time, as a whole word"]
    assert question_check({}, outputs)["score"] == 0.0
    assert lines.lines[0].startswith("learner-01-question-01: invalid_question the gap must")


async def test_a_late_call():
    target, lines, _ = asker(Slow(1, question("Ich bin müde.", "bin")), time_limits={"question": 0.01})
    outputs = await target.ask(inputs(1, 1))
    assert outputs["outcome"] == "timeout" and outputs["question"] is None
    assert [c["outcome"] for c in outputs["ai_calls"]] == ["timeout"]
    assert lines.lines[0] == "learner-01-question-01: timeout"


async def test_a_row_that_fails_writes_a_line(monkeypatch):
    target, lines, _ = asker()
    monkeypatch.setattr(target.calls, "pop", lambda trace_id: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        await target.ask(inputs(1, 1))
    assert lines.lines == [
        "learner-01-question-01: failed: ZeroDivisionError('division by zero')",
        "1/9 rows, 3 s, $0.000",
    ]


def test_progress_adds_the_cost():
    lines = Lines()
    progress = Progress(2, PRICES, clock=iter([0, 4, 10]).__next__, out=lines)
    priced = {"model": "fake:question", "input_tokens": 1_000_000, "output_tokens": 0}
    progress.row("a", {"outcome": "ok", "detail": "", "ai_calls": [priced]})
    progress.row("b", {"outcome": "ok", "detail": "", "ai_calls": [priced | {"model": "other"}]})
    assert lines.lines == ["1/2 rows, 4 s, $1.000", "2/2 rows, 10 s, $1.000 and calls with no price"]


def row(id: str, outcome: str | None, **outputs) -> RowResult:
    calls = [{"kind": "question", "model": "fake:question", "input_tokens": 100, "output_tokens": 20}]
    out = {"outcome": outcome, "question": None, "check_errors": [], "detail": "", "ai_calls": calls} | outputs
    return RowResult(id, {"id": id, "kind": "question", "learner": 1}, out if outcome else {}, [])


MUEDE = {"prompt": "Ich ___ müde.", "meaning_en": "I am tired.", "accepted_answers": ["bin"]}
ROWS = [
    row("question-01", "ok", question=MUEDE),
    row("question-02", "ok", question=MUEDE),
    row(
        "question-03",
        "invalid_question",
        question={"prompt": "Ich bin ___.", "accepted_answers": ["bin"]},
        check_errors=["the sentence contains an accepted answer"],
    ),
    row("question-04", "timeout"),
    RowResult("question-05", {"id": "question-05", "kind": "question"}, {}, [], error="RuntimeError('x')"),
]


def test_the_report():
    text = report(INFO, ROWS, PRICES)
    assert "| Pass the question check | 2 of 5 (40%) | no data |" in text
    assert "| Fail the question check | 1 of 5 (20%) | no data |" in text
    assert "| Late calls | 1 of 5 (20%) | no data |" in text
    assert "| Failed calls | 1 of 5 (20%) | no data |" in text
    assert "| question-03 | Ich bin ___. | bin | the sentence contains an accepted answer |" in text
    assert "| question-04 | timeout |  |" in text and "| question-05 | row failed | RuntimeError('x') |" in text
    assert "| question | 4 | 400 | 80 | $0.000 |" in text
    assert "Latency" not in text


def test_the_report_compares_with_the_baseline():
    base = [row("question-01", "ok"), row("question-02", "invalid_question")]
    text = report(INFO, ROWS[:2], PRICES, baseline=(INFO, base))
    assert "| Pass the question check | 2 of 2 (100%) | 1 of 2 (50%) |" in text


def test_the_raw_results_load_again(tmp_path):
    write_results(tmp_path, INFO, ROWS)
    write_report(tmp_path, INFO, ROWS, PRICES)
    assert json.loads((tmp_path / "run.json").read_text())["errors"] == [
        {"id": "question-05", "error": "RuntimeError('x')"}
    ]
    info, rows = load_results(tmp_path)
    assert info == INFO and rows == ROWS
    assert report(info, rows, PRICES) == (tmp_path / "report.md").read_text()  # the same report from the raw results


def test_a_run_of_the_scripted_suite_does_not_load(tmp_path, capsys):
    (tmp_path / "run.json").write_text(json.dumps({"suite": "scripted"}))
    (tmp_path / "turns.jsonl").write_text("")
    with pytest.raises(OldRun):
        load_results(tmp_path)
    assert remake_report(tmp_path) == 1
    assert "scripted suite" in capsys.readouterr().out
