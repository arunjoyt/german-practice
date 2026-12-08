"""The scripted learner (DESIGN-M2a §14, test 1). No AI calls, no database."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from evals.learners import (
    RULE_ABOVE_LEVEL,
    RULE_WEAK,
    RULE_WRONG_UNTIL,
    Persona,
    ScriptedLearner,
    load_personas,
)
from evals.scenarios import load_all
from german_practice.turns import Turn

FREE_WRITE = {"A1": "Ich wohne in Berlin.", "A2": "Gestern bin ich gefahren."}


def persona(**overrides) -> Persona:
    fields = dict(id="p", level="A2", free_write=FREE_WRITE)
    return Persona.model_validate(fields | overrides)


def turn(**overrides) -> Turn:
    fields = dict(
        id=1,
        learner_id=uuid4(),
        seq=1,
        source="tutor",
        starter_id=None,
        type="fill_gap",
        difficulty="A1",
        topic="sein present",
        theme="daily life",
        prompt="Ich ___ müde.",
        meaning_en="I am tired.",
        accepted_answers=["bin", "bin wirklich"],
        asked_at=datetime.now(UTC),
        answer=None,
        answered_at=None,
        result=None,
        checked_by=None,
        correct_answer=None,
        reason=None,
        why_text=None,
        why_example=None,
        why_at=None,
    )
    return Turn.model_validate(fields | overrides)


WEAK = [{"topic": "perfekt"}, {"answer": r"\bbin\b"}]


@pytest.mark.parametrize(
    "turn_no, fields, rule",
    [
        # Each case also meets every later rule, so it shows the order.
        (3, dict(difficulty="B1", topic="Perfekt with sein"), RULE_WRONG_UNTIL),
        (4, dict(difficulty="B1", topic="Perfekt with sein"), RULE_ABOVE_LEVEL),
        (4, dict(difficulty="A2", topic="Perfekt with sein"), RULE_WEAK),
        (4, dict(topic="sein present"), RULE_WEAK),  # the answer rule matches "bin"
        (4, dict(topic="haben present", accepted_answers=["habe"]), None),
    ],
)
def test_rule_order(turn_no, fields, rule):
    learner = ScriptedLearner(persona(wrong_until=3, weak=WEAK))
    action = learner.act(turn_no, turn(**fields))
    assert action.persona_rule == rule
    assert action.gives_up == (rule is not None)


def test_weak_answer_rule_does_not_match_part_of_a_word():
    learner = ScriptedLearner(persona(weak=[{"answer": r"\bist\b"}]))
    assert learner.act(1, turn(accepted_answers=["Liste"])).persona_rule is None


@pytest.mark.parametrize(
    "fields, answer",
    [
        (dict(type="fill_gap"), "bin"),
        (
            dict(type="translate", prompt="I am tired.", accepted_answers=["Ich bin müde.", "Ich bin so müde."]),
            "Ich bin müde.",
        ),
        (dict(type="free_write", difficulty="A2", accepted_answers=[]), FREE_WRITE["A2"]),
    ],
)
def test_correct_action_for_each_type(fields, answer):
    action = ScriptedLearner(persona()).act(1, turn(**fields))
    assert (action.answer, action.persona_rule) == (answer, None)


@pytest.mark.parametrize("qtype", ["fill_gap", "translate", "free_write"])
def test_wrong_action_is_give_up_for_each_type(qtype):
    action = ScriptedLearner(persona(level="A1", free_write={"A1": "x"})).act(1, turn(type=qtype, difficulty="A2"))
    assert action.gives_up and action.answer is None


def test_free_write_needed_up_to_level():
    with pytest.raises(ValidationError, match="no free_write answer for A2"):
        persona(level="B1", free_write={"A1": "x", "B1": "y"})
    persona(level="A1", free_write={"A1": "x"})  # no answer needed above the level


def test_weak_rule_needs_one_pattern():
    with pytest.raises(ValidationError, match="exactly one"):
        persona(weak=[{"topic": "a", "answer": "b"}])


def test_duplicate_persona_ids(tmp_path):
    path = tmp_path / "personas.yaml"
    path.write_text("- {id: p, level: A1, free_write: {A1: x}}\n" * 2)
    with pytest.raises(ValueError, match="unique"):
        load_personas(path)


def test_files_in_git_load():
    personas, scenarios = load_all()
    assert {s.persona for s in scenarios} <= set(personas)
    assert [s.id for s in scenarios if s.history] == ["old_mistakes", "long_history"]
    assert [s.id for s in scenarios if s.kind == "ai"] == ["ai_a1", "ai_b1", "ai_haben_sein"]
