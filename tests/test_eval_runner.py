"""The target function, the evaluator, and the raw result files (DESIGN-M2a §14, test 5), also with an AI learner.

No AI call and no LangSmith: the tutor uses the fake chat model.
"""

import json

import pytest

from evals.ai_learner import LearnerConfig, LearnerFactory
from evals.learners import RULE_WRONG_UNTIL, AiPersona, Persona
from evals.metrics import answered_turns
from evals.report import write_report
from evals.results import RowResult, RunInfo, load_results, write_results
from evals.runner import ScenarioPlayer, eval_database_url
from evals.scenarios import Scenario
from german_practice.app import App
from german_practice.prices import Prices
from german_practice.prompts import Prompt
from german_practice.records import Records
from tests.fakes import FakeModel, call, make_llm, make_practice, reply

PERSONA = Persona(id="test", level="A1", wrong_until=2, free_write={"A1": "Ich wohne in Berlin."})
SCENARIO = Scenario(id="five", persona="test", kind="scripted", turns=5, evaluations=[5])
# Turn 1 is a starter question. Turns 2 to 5 come from the fake question model.
QUESTIONS = [
    dict(topic="sein present", prompt="Du ___ nett.", accepted_answers=["bist"]),
    dict(topic="haben present", prompt="Ich ___ einen Hund.", accepted_answers=["habe"]),
    dict(topic="articles", prompt="Das ist ___ Tisch.", accepted_answers=["der"]),
    dict(topic="verb endings", prompt="Wir ___ Deutsch.", accepted_answers=["lernen"]),
]


def tutor_reply(fields: dict):
    q = dict(type="fill_gap", difficulty="A1", theme="daily life", meaning_en=None) | fields
    return reply(call("Question", **q))


@pytest.fixture
async def outputs(db, starters) -> dict:
    llm, _ = make_llm(record=db.insert_ai_call, question=[tutor_reply(q) for q in QUESTIONS])
    player = ScenarioPlayer(App(make_practice(db, starters, llm), Records(db)), {"test": PERSONA})
    return await player.play_scenario(SCENARIO.model_dump(mode="json"))


async def test_plays_the_scenario(outputs):
    turns = outputs["turns"]
    assert outputs["seeded_turns"] == 0
    assert not any(t["seeded"] for t in turns)
    assert [t["seq"] for t in turns] == [1, 2, 3, 4, 5]
    assert turns[0]["source"] == "starter" and all(t["source"] == "tutor" for t in turns[1:])
    # wrong_until: 2, so the learner gives up on turns 1 and 2, then sends the first accepted answer.
    assert [t["persona_rule"] for t in turns] == [RULE_WRONG_UNTIL, RULE_WRONG_UNTIL, None, None, None]
    assert [t["checked_by"] for t in turns] == ["gave_up", "gave_up", "exact", "exact", "exact"]
    assert [t["answer"] for t in turns[2:]] == ["habe", "der", "lernen"]
    assert [c["kind"] for c in outputs["ai_calls"]] == ["question"] * 4
    json.dumps(outputs)  # LangSmith and the raw files get the outputs as they are


async def test_evaluator(outputs):
    inputs = SCENARIO.model_dump(mode="json")
    assert answered_turns(inputs, outputs) == {"key": "answered_turns", "score": 1.0}
    outputs["turns"][-1]["answered_at"] = None
    assert answered_turns(inputs, outputs)["score"] == 0.8
    assert answered_turns(inputs, None)["score"] is None


async def test_raw_results(outputs, tmp_path):
    score = answered_turns(SCENARIO.model_dump(mode="json"), outputs) | {"comment": None}
    row = RowResult("five", outputs["learner_id"], outputs["turns"], outputs["ai_calls"], [score])
    failed = RowResult("broken", None, [], [], [], error="RuntimeError('fake model has no more replies')")
    info = RunInfo("run1", "scripted", "abc1234def", "main", "2026-12-06T10:00:00+00:00", {"question": "fake"}, {})
    write_results(tmp_path, info, [row, failed])
    write_report(tmp_path, info, [row, failed], Prices("2026-12-04", {"fake": {"input": 1.0, "output": 1.0}}))

    assert json.loads((tmp_path / "run.json").read_text())["suite"] == "scripted"
    turns = [json.loads(line) for line in (tmp_path / "turns.jsonl").read_text().splitlines()]
    assert len(turns) == 5 and {t["scenario"] for t in turns} == {"five"}
    assert len((tmp_path / "ai_calls.jsonl").read_text().splitlines()) == 4
    assert json.loads((tmp_path / "scores.jsonl").read_text())["score"] == 1.0
    report = (tmp_path / "report.md").read_text()
    assert "| five | 100% |" in report  # turn 1 is a random starter, so the other cells change
    assert "| broken | no data | no data |" in report and "RuntimeError" in report
    assert "| question | 4 |" in report

    loaded_info, loaded = load_results(tmp_path)
    assert loaded_info == info
    assert [(r.scenario, r.error) for r in loaded] == [("broken", failed.error), ("five", None)]
    assert loaded[1].turns == outputs["turns"]
    assert loaded[1].ai_calls == outputs["ai_calls"]


def test_eval_database_only(monkeypatch):
    monkeypatch.setenv("EVAL_DATABASE_URL", "postgresql://german:german@127.0.0.1:5433/german_practice")
    with pytest.raises(SystemExit, match="_eval"):
        eval_database_url()


AI_PERSONA = AiPersona(id="ai_test", kind="ai", level="A1", behavior="Forgets verb endings.")
AI_SCENARIO = Scenario(id="ai_three", persona="ai_test", kind="ai", turns=3, evaluations=[5])


@pytest.fixture
async def ai_outputs(db, starters) -> dict:
    """Turn 1 is a random starter, so the learner gives up on it; then it sends the accepted answers."""
    llm, _ = make_llm(record=db.insert_ai_call, question=[tutor_reply(q) for q in QUESTIONS[:2]])
    answers = [None, "bist", "habe"]
    fake = FakeModel(replies=[reply(call("LearnerAnswer", answer=a)) for a in answers], seen=[], run_metadata=[])
    learners = LearnerFactory(LearnerConfig("fake:learner", {}), model=fake, prompt=Prompt("learner-test", "x"))
    player = ScenarioPlayer(
        App(make_practice(db, starters, llm), Records(db)),
        {"ai_test": AI_PERSONA},
        learners,
    )
    return await player.play_scenario(AI_SCENARIO.model_dump(mode="json"))


async def test_plays_an_ai_scenario(ai_outputs):
    turns = ai_outputs["turns"]
    assert [t["checked_by"] for t in turns] == ["gave_up", "exact", "exact"]
    assert all(t["learner_call"]["model"] == "fake:learner" for t in turns)
    assert not any("persona_rule" in t for t in turns)  # the persona counts are for scripted learners only
    assert [c["kind"] for c in ai_outputs["ai_calls"]] == ["question"] * 2  # the learner writes no ai_calls rows
    json.dumps(ai_outputs)


async def test_an_ai_scenario_needs_a_learner_model(db, starters):
    llm, _ = make_llm(record=db.insert_ai_call)
    player = ScenarioPlayer(App(make_practice(db, starters, llm), Records(db)), {"ai_test": AI_PERSONA})
    with pytest.raises(RuntimeError, match="needs a learner model"):
        await player.play_scenario(AI_SCENARIO.model_dump(mode="json"))


async def test_the_report_shows_the_ai_learner_on_its_own_line(ai_outputs, tmp_path):
    row = RowResult("ai_three", ai_outputs["learner_id"], ai_outputs["turns"], ai_outputs["ai_calls"], [])
    info = RunInfo("run1", "ai", "abc", "main", "2026-12-08", {"question": "fake"}, {}, learner_model="fake:learner")
    prices = Prices(
        "2026-12-08", {"fake": {"input": 1.0, "output": 1.0}, "fake:learner": {"input": 10.0, "output": 10.0}}
    )
    report = (write_report(tmp_path, info, [row], prices)).read_text()
    assert "- AI learner model: `fake:learner`" in report
    assert "| Total | 2 |" in report  # the tutor calls only
    assert "| AI learner | 3 | 300 | 60 | $0.004 |" in report


def test_the_raw_results_keep_the_repetitions_apart(tmp_path):
    turn = {"seq": 1, "seeded": False}
    rows = [
        RowResult("a1", "learner-1", [turn], [], [{"key": "k", "score": 1.0, "comment": None}]),
        RowResult("a1", "learner-2", [turn], [], [{"key": "k", "score": 0.5, "comment": None}]),
        RowResult("a1", None, [], [], [{"key": "k", "score": None, "comment": None}], error="first"),
        RowResult("a1", None, [], [], [{"key": "k", "score": None, "comment": None}], error="second"),
    ]
    info = RunInfo("run1", "ai", "abc", "main", "2026-12-08", {}, {})
    write_results(tmp_path, info, rows)
    _, loaded = load_results(tmp_path)
    assert [(r.learner_id, r.score("k"), r.error) for r in loaded] == [
        (None, None, "first"),
        (None, None, "second"),
        ("learner-1", 1.0, None),
        ("learner-2", 0.5, None),
    ]


def test_old_raw_results_load(tmp_path):
    """Runs before slice 7 have a model profile and keep the errors as a map."""
    info = RunInfo("run1", "scripted", "abc", "main", "2026-12-06", {}, {})
    write_results(tmp_path, info, [])
    run = json.loads((tmp_path / "run.json").read_text()) | {"profile": "anthropic", "errors": {"b1": "boom"}}
    (tmp_path / "run.json").write_text(json.dumps(run))
    loaded_info, loaded = load_results(tmp_path)
    assert loaded_info == info
    assert [(r.scenario, r.error) for r in loaded] == [("b1", "boom")]


async def test_the_judge_calls_go_to_the_raw_results_and_the_report(outputs, tmp_path):
    """DESIGN-M2b §2.6 and §4."""
    labels = sorted({t["topic"].lower() for t in outputs["turns"]})
    usage = {"model": "fake", "input_tokens": 100, "output_tokens": 20, "latency_ms": 300}
    good = {"judge": "duplicate_topics", "judge_key": "k" * 64, "input": {"labels": labels}, "error": None}
    good |= {"verdict": {"groups": [[labels[0], "not a label"]]}} | usage
    failed = good | {"verdict": None, "error": "RuntimeError('timeout')"}
    rows = [
        RowResult("five", outputs["learner_id"], outputs["turns"], outputs["ai_calls"], [], judge_calls=[good]),
        RowResult("five", "learner-2", outputs["turns"], [], [], judge_calls=[failed]),
    ]
    state = {"judge_key": "k" * 64, "state": "not tested", "experiment": None}
    info = RunInfo(
        "run1",
        "scripted",
        "abc1234def",
        "main",
        "2026-12-09",
        {"question": "fake"},
        {},
        judges={"duplicate_topics": state},
    )
    write_results(tmp_path, info, rows)
    write_report(tmp_path, info, rows, Prices("2026-12-04", {"fake": {"input": 1.0, "output": 1.0}}))

    loaded_info, loaded = load_results(tmp_path)
    assert loaded_info == info
    assert [r.judge_calls for r in loaded] == [[good], [failed]]
    report = (tmp_path / "report.md").read_text()
    assert "| Tutor questions with a duplicate topic (judge: not tested) | 0% |" in report
    assert "- Duplicate topics judge: `not tested`, judge key `kkkkkkkkkkkk`, no `test` check" in report
    assert "- Failed: Duplicate topics judge, `five`: RuntimeError('timeout')" in report
    assert "- Labels removed from the duplicate topics judge output: 1" in report
    assert "| Duplicate topics judge | 1 | 100 | 20 | $0.000 |" in report


def test_a_report_without_judge_calls_has_no_judge_part(tmp_path):
    info = RunInfo("run1", "scripted", "abc", "main", "2026-12-09", {}, {})
    write_results(tmp_path, info, [])
    write_report(tmp_path, info, [], Prices("2026-12-04", {}))
    report = (tmp_path / "report.md").read_text()
    assert "## Judge calls" not in report and "Duplicate topics judge |" not in report
    assert "| Tutor questions with a duplicate topic (judge: not tested) | no data |" in report
