"""The quality run (DESIGN-M2b §2.1, §7): the target, the progress lines, the raw result files, and the report.

No AI call and no LangSmith: the tutor uses the fake chat model.
"""

import json
from collections import Counter

import pytest

from evals.__main__ import remake_report
from evals.dataset import QUESTIONS_PER_THEME, question_examples
from evals.metrics import question_check
from evals.report import report, write_report
from evals.results import OldRun, RowResult, RunInfo, load_results, write_results
from evals.runner import CallLog, Progress, QuestionAsker
from german_practice.prices import Prices
from german_practice.tutor import THEMES
from tests.fakes import Slow, call, make_llm, reply

PRICES = Prices("2026-12-04", {"fake:question": {"input": 1.0, "output": 1.0}})
INFO = RunInfo("run1", "quality", "abc1234def", "main", "2026-12-20T10:00:00+00:00", {"question": "fake:question"}, {})


def question(prompt: str, answer: str):
    q = dict(theme="work", prompt=prompt, meaning_en="Meaning.", accepted_answers=[answer])
    return reply(call("Question", **q))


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


def test_the_run_asks_the_same_number_of_questions_for_each_theme():
    examples = question_examples()
    themes = Counter(e["inputs"]["theme"] for e in examples.values())
    assert themes == dict.fromkeys(THEMES, QUESTIONS_PER_THEME)
    assert len(examples) == 90 and all(e["inputs"]["id"] == i for i, e in examples.items())
    assert "daily-life-01" in examples


async def test_a_valid_question():
    target, lines, fakes = asker(question("Ich ___ müde.", "bin"))
    outputs = await target.ask({"id": "work-01", "kind": "question", "theme": "work"})
    assert outputs["outcome"] == "ok" and outputs["check_errors"] == []
    assert outputs["question"]["prompt"] == "Ich ___ müde."
    assert fakes["question"].seen[0][1].content == "theme: work"  # the theme of the example, not a random one
    assert [c["kind"] for c in outputs["ai_calls"]] == ["question"]
    assert question_check({}, outputs) == {"key": "question_check", "score": 1.0, "comment": None}
    assert lines.lines == ["1/9 rows, 3 s, $0.000"]
    json.dumps(outputs)  # LangSmith and the raw files get the outputs as they are


async def test_a_question_that_fails_the_question_check_is_kept_but_not_scored():
    target, lines, _ = asker(question("Ich bin ___.", "bin"))
    outputs = await target.ask({"id": "work-02", "kind": "question", "theme": "work"})
    assert outputs["outcome"] == "invalid_question"
    assert outputs["question"]["prompt"] == "Ich bin ___."
    assert outputs["check_errors"] == ["the sentence contains an accepted answer"]
    assert question_check({}, outputs)["score"] == 0.0
    assert lines.lines[0].startswith("work-02: invalid_question the sentence contains")


async def test_a_late_call():
    target, lines, _ = asker(Slow(1, question("Ich ___ müde.", "bin")), time_limits={"question": 0.01})
    outputs = await target.ask({"id": "work-03", "kind": "question", "theme": "work"})
    assert outputs["outcome"] == "timeout" and outputs["question"] is None
    assert [c["outcome"] for c in outputs["ai_calls"]] == ["timeout"]
    assert lines.lines[0] == "work-03: timeout"


async def test_a_row_that_fails_writes_a_line(monkeypatch):
    target, lines, _ = asker()
    monkeypatch.setattr(target.calls, "pop", lambda trace_id: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        await target.ask({"id": "work-04", "kind": "question", "theme": "work"})
    assert lines.lines == ["work-04: failed: ZeroDivisionError('division by zero')", "1/9 rows, 3 s, $0.000"]


def test_progress_adds_the_cost():
    lines = Lines()
    progress = Progress(2, PRICES, clock=iter([0, 4, 10]).__next__, out=lines)
    priced = {"model": "fake:question", "input_tokens": 1_000_000, "output_tokens": 0}
    progress.row("a", {"outcome": "ok", "detail": "", "ai_calls": [priced]})
    progress.row("b", {"outcome": "ok", "detail": "", "ai_calls": [priced | {"model": "other"}]})
    assert lines.lines == ["1/2 rows, 4 s, $1.000", "2/2 rows, 10 s, $1.000 and calls with no price"]


def row(id: str, outcome: str | None, theme: str = "work", **outputs) -> RowResult:
    calls = [{"kind": "question", "model": "fake:question", "input_tokens": 100, "output_tokens": 20}]
    out = {"outcome": outcome, "question": None, "check_errors": [], "detail": "", "ai_calls": calls} | outputs
    return RowResult(id, {"id": id, "kind": "question", "theme": theme}, out if outcome else {}, [])


ROWS = [
    row("work-01", "ok"),
    row("work-02", "ok"),
    row(
        "work-03",
        "invalid_question",
        question={"prompt": "Ich bin ___.", "accepted_answers": ["bin"]},
        check_errors=["the sentence contains an accepted answer"],
    ),
    row("work-04", "timeout"),
    RowResult("work-05", {"id": "work-05", "kind": "question", "theme": "work"}, {}, [], error="RuntimeError('x')"),
]


def test_the_report():
    text = report(INFO, ROWS, PRICES)
    assert "| Pass the question check | 2 of 5 (40%) | no data |" in text
    assert "| Fail the question check | 1 of 5 (20%) | no data |" in text
    assert "| Late calls | 1 of 5 (20%) | no data |" in text
    assert "| Failed calls | 1 of 5 (20%) | no data |" in text
    assert "| work-03 | Ich bin ___. | bin | the sentence contains an accepted answer |" in text
    assert "| work-04 | timeout |  |" in text and "| work-05 | row failed | RuntimeError('x') |" in text
    assert "| question | 4 | 400 | 80 | $0.000 |" in text
    assert "Latency" not in text


def test_the_report_compares_with_the_baseline():
    base = [row("work-01", "ok"), row("work-02", "invalid_question")]
    text = report(INFO, ROWS[:2], PRICES, baseline=(INFO, base))
    assert "| Pass the question check | 2 of 2 (100%) | 1 of 2 (50%) |" in text


def test_the_raw_results_load_again(tmp_path):
    write_results(tmp_path, INFO, ROWS)
    write_report(tmp_path, INFO, ROWS, PRICES)
    assert json.loads((tmp_path / "run.json").read_text())["errors"] == [
        {"id": "work-05", "error": "RuntimeError('x')"}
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
