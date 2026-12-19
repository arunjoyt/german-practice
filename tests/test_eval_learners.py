"""The scripted learners and the scenario files (DESIGN-M2a §3, DESIGN-M4c §2.7). No AI call."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from evals import EVALS_DIR
from evals.learners import RULE_WEAK, RULE_WRONG_UNTIL, Persona, ScriptedLearner, load_personas
from evals.scenarios import Scenario, load_all, load_scenarios
from german_practice.turns import Turn


def turn(*answers: str) -> Turn:
    return Turn(
        id=1, learner_id=uuid4(), seq=1, source="tutor", origin_turn_id=None, theme="t", prompt="Ich ___ müde.",
        meaning_en="I am tired.", accepted_answers=list(answers), asked_at=datetime.now(UTC), answer=None,
        answered_at=None, result=None, checked_by=None, correct_answer=None, reason=None,
    )  # fmt: skip


def test_a_correct_answer_is_the_first_accepted_answer():
    action = ScriptedLearner(Persona(id="p")).act(1, turn("bin", "war"))
    assert (action.answer, action.persona_rule) == ("bin", None)


def test_wrong_until_gives_up_on_the_first_turns():
    learner = ScriptedLearner(Persona(id="p", wrong_until=2))
    assert [learner.act(n, turn("bin")).persona_rule for n in (1, 2, 3)] == [RULE_WRONG_UNTIL, RULE_WRONG_UNTIL, None]
    assert learner.act(1, turn("bin")).answer is None


def test_a_weak_pattern_matches_an_accepted_answer():
    learner = ScriptedLearner(Persona(id="p", weak=[r"\b(bin|ist)\b"]))
    assert learner.act(1, turn("Bin")).persona_rule == RULE_WEAK  # not case sensitive
    assert learner.act(1, turn("habe", "ist")).persona_rule == RULE_WEAK
    assert learner.act(1, turn("binde")).persona_rule is None  # a whole word only


def test_a_weak_pattern_must_compile():
    with pytest.raises(ValidationError):
        Persona(id="p", weak=["("])


def test_the_files_load():
    personas, scenarios = load_all()
    assert {s.persona for s in scenarios} <= personas.keys()
    assert all(s.turns == 30 for s in scenarios)


def test_a_scenario_with_a_missing_persona_stops(tmp_path):
    (tmp_path / "s.yaml").write_text("- id: a\n  persona: nobody\n")
    with pytest.raises(ValueError, match="no persona 'nobody'"):
        load_scenarios(tmp_path / "s.yaml", load_personas(EVALS_DIR / "personas.yaml"))


def test_scenario_ids_must_be_unique(tmp_path):
    (tmp_path / "s.yaml").write_text("- id: a\n  persona: steady\n- id: a\n  persona: steady\n")
    with pytest.raises(ValueError, match="unique"):
        load_scenarios(tmp_path / "s.yaml", load_personas(EVALS_DIR / "personas.yaml"))


def test_a_scenario_needs_turns():
    with pytest.raises(ValidationError):
        Scenario(id="a", persona="steady", turns=0)
