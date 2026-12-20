"""The target function, the evaluators, the raw result files, and the report (DESIGN-M2a §14, test 5).

No AI call and no LangSmith: the tutor uses the fake chat model.
"""

import json

import pytest

from evals.learners import RULE_WRONG_UNTIL, Persona
from evals.metrics import answered_turns, invalid_questions
from evals.report import write_report
from evals.results import RowResult, RunInfo, load_results, write_results
from evals.runner import ScenarioPlayer, eval_database_url
from evals.scenarios import Scenario
from german_practice.app import App
from german_practice.prices import Prices
from german_practice.records import Records
from tests.fakes import call, make_llm, make_practice, reply

PERSONA = Persona(id="test", wrong_until=1)
SCENARIO = Scenario(id="five", persona="test", turns=5)
PRICES = Prices("2026-12-04", {"fake:question": {"input": 1.0, "output": 1.0}})


def question(prompt: str, answer: str, **fields):
    q = dict(theme="daily life", prompt=prompt, meaning_en="Meaning.", accepted_answers=[answer]) | fields
    return reply(call("Question", **q))


# Turn 1: the learner gives up, so the question comes back at turn 4 with no question call.
# The second call gives a question that is not valid, so the learner taps "Try again".
REPLIES = [
    question("Ich ___ müde.", "bin"),
    question("Du bist ___.", "bist"),  # not valid: the sentence contains the answer
    question("Du ___ nett.", "bist"),
    question("Ich ___ einen Hund.", "habe"),
    question("Das ist ___ Tisch.", "der"),
]


@pytest.fixture
async def outputs(db) -> dict:
    llm, _ = make_llm(record=db.insert_ai_call, question=REPLIES)
    player = ScenarioPlayer(App(make_practice(db, llm), Records(db)), {"test": PERSONA})
    return await player.play_scenario(SCENARIO.model_dump(mode="json"))


async def test_plays_the_scenario(outputs):
    turns = outputs["turns"]
    assert [t["seq"] for t in turns] == [1, 2, 3, 4, 5]
    assert [t["source"] for t in turns] == ["tutor", "tutor", "tutor", "mistake", "tutor"]
    assert [t["persona_rule"] for t in turns] == [RULE_WRONG_UNTIL, None, None, None, None]
    assert [t["checked_by"] for t in turns] == ["gave_up", "exact", "exact", "exact", "exact"]
    assert [t["prompt"] for t in turns] == ["Ich ___ müde.", "Du ___ nett.", "Ich ___ einen Hund.", "Ich ___ müde."] + [
        "Das ist ___ Tisch."
    ]
    outcomes = [c["outcome"] for c in outputs["ai_calls"]]
    assert outcomes == ["ok", "invalid_question", "ok", "ok", "ok"]  # no call for the mistake question
    json.dumps(outputs)  # LangSmith and the raw files get the outputs as they are


async def test_a_scenario_stops_after_the_last_try(db):
    bad = question("Ich bin ___.", "bin")
    llm, _ = make_llm(record=db.insert_ai_call, question=[bad] * 5)
    player = ScenarioPlayer(App(make_practice(db, llm), Records(db)), {"test": PERSONA})
    with pytest.raises(Exception, match="the tutor gave no question"):
        await player.play_scenario(SCENARIO.model_dump(mode="json"))


async def test_evaluators(outputs):
    inputs = SCENARIO.model_dump(mode="json")
    assert answered_turns(inputs, outputs) == {"key": "answered_turns", "score": 1.0}
    assert invalid_questions(inputs, outputs) == {"key": "invalid_questions", "score": 0.2, "comment": "1/5"}


async def test_raw_results_and_report(outputs, tmp_path):
    scores = [answered_turns(SCENARIO.model_dump(mode="json"), outputs) | {"comment": None}]
    row = RowResult("five", outputs["learner_id"], outputs["turns"], outputs["ai_calls"], scores)
    failed = RowResult("broken", None, [], [], [], error="RuntimeError('fake model has no more replies')")
    info = RunInfo("run1", "scripted", "abc1234def", "main", "2026-12-19T10:00:00+00:00", {"question": "fake"}, {})
    write_results(tmp_path, info, [row, failed])
    write_report(tmp_path, info, [row, failed], PRICES)

    assert json.loads((tmp_path / "run.json").read_text())["suite"] == "scripted"
    assert len((tmp_path / "turns.jsonl").read_text().splitlines()) == 5
    assert len((tmp_path / "ai_calls.jsonl").read_text().splitlines()) == 5
    report = (tmp_path / "report.md").read_text()
    assert "| Questions that are not valid | 20% | no data |" in report
    assert '| Question calls with no question ("Try again") | 20% | no data |' in report
    assert "| AI cost for each played turn | $0.00012 | no data |" in report  # 5 calls, $0.00012 each, 5 turns
    assert "- Question calls: 5. Valid 4, not valid 1, late 0, failed 0." in report
    assert "- Mistake questions that came back: 1" in report
    assert "| five | 100% | 1 | 5 | 1 of 5 (20%) | 5 | $0.001 |  |" in report
    assert "| broken | no data | 0 | 0 | 0 of 0 | 0 | $0.000 | RuntimeError" in report
    assert "| question | 5 |" in report and "## Latency of the tutor calls" in report

    loaded_info, loaded = load_results(tmp_path)
    assert loaded_info == info
    assert [(r.scenario, r.error) for r in loaded] == [("broken", failed.error), ("five", None)]
    assert loaded[1].turns == outputs["turns"] and loaded[1].ai_calls == outputs["ai_calls"]


async def test_the_report_compares_with_the_baseline(outputs, tmp_path):
    row = RowResult("five", outputs["learner_id"], outputs["turns"], outputs["ai_calls"], [])
    base_calls = [c | {"outcome": "ok"} for c in outputs["ai_calls"]]
    base = RowResult("five", "old", outputs["turns"], base_calls, [])
    info = RunInfo("run2", "scripted", "abc", "branch", "2026-12-19", {}, {})
    report = write_report(tmp_path, info, [row], PRICES, baseline=(info, [base])).read_text()
    assert "| Questions that are not valid | 20% | 0% |" in report


def test_old_raw_results_load(tmp_path):
    """Runs before M4c have judge calls, seeded turns, and the AI learner model. Runs before slice 7 keep the
    errors as a map."""
    info = RunInfo("run1", "scripted", "abc", "main", "2026-12-06", {}, {})
    write_results(tmp_path, info, [])
    run = json.loads((tmp_path / "run.json").read_text()) | {
        "profile": "anthropic",
        "errors": {"b1": "boom"},
        "learner_model": "x",
        "judges": {"j": {}},
    }
    (tmp_path / "run.json").write_text(json.dumps(run))
    (tmp_path / "judges.jsonl").write_text('{"scenario": "b1", "learner_id": null, "judge": "j"}\n')
    loaded_info, loaded = load_results(tmp_path)
    assert loaded_info == info
    assert [(r.scenario, r.error) for r in loaded] == [("b1", "boom")]


def test_the_raw_results_keep_the_rows_of_one_scenario_apart(tmp_path):
    rows = [
        RowResult("a1", "learner-1", [{"seq": 1}], [], [{"key": "k", "score": 1.0, "comment": None}]),
        RowResult("a1", "learner-2", [{"seq": 1}], [], [{"key": "k", "score": 0.5, "comment": None}]),
        RowResult("a1", None, [], [], [{"key": "k", "score": None, "comment": None}], error="first"),
        RowResult("a1", None, [], [], [{"key": "k", "score": None, "comment": None}], error="second"),
    ]
    info = RunInfo("run1", "scripted", "abc", "main", "2026-12-08", {}, {})
    write_results(tmp_path, info, rows)
    _, loaded = load_results(tmp_path)
    assert [(r.learner_id, r.score("k"), r.error) for r in loaded] == [
        (None, None, "first"),
        (None, None, "second"),
        ("learner-1", 1.0, None),
        ("learner-2", 0.5, None),
    ]


def test_eval_database_only(monkeypatch):
    monkeypatch.setenv("EVAL_DATABASE_URL", "postgresql://german:german@127.0.0.1:5433/german_practice")
    with pytest.raises(SystemExit, match="_eval"):
        eval_database_url()
