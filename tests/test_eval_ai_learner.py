"""The AI learner (DESIGN-M2a §3.2), with the fake chat model. No AI call."""

import json

import pytest
from pydantic import ValidationError

from evals.ai_learner import AiLearner, LearnerConfig, LearnerFactory, LearnerFailed
from evals.learners import AiPersona, load_personas
from evals.scenarios import load_scenarios
from german_practice.prompts import Prompt
from german_practice.schemas import QuestionCard
from tests.fakes import USAGE, FakeModel, call, reply

PERSONA = AiPersona(id="ai_test", kind="ai", level="A1", behavior="Forgets verb endings.")
PROMPT = Prompt("learner-test", "You play a learner.")
CARD = QuestionCard(turn_id=7, seq=3, type="fill_gap", difficulty="A1", prompt="Ich ___ Anna.", meaning_en="I am Anna.")


def learner(*replies) -> tuple[AiLearner, FakeModel]:
    fake = FakeModel(replies=list(replies), seen=[], run_metadata=[])
    factory = LearnerFactory(LearnerConfig("fake:learner", {}), model=fake, prompt=PROMPT)
    return factory.learner(PERSONA), fake


async def test_the_learner_answers_and_records_its_call():
    ai, _ = learner(reply(call("LearnerAnswer", answer=" heiße ")))
    action, record = await ai.act(CARD)
    assert action.answer == "heiße" and action.persona_rule is None
    assert record["model"] == "fake:learner"
    assert (record["input_tokens"], record["output_tokens"]) == (USAGE["input_tokens"], USAGE["output_tokens"])
    assert record["latency_ms"] >= 0


@pytest.mark.parametrize("answer", [None, "", "   "])
async def test_no_answer_is_i_dont_know(answer):
    ai, _ = learner(reply(call("LearnerAnswer", answer=answer)))
    action, _ = await ai.act(CARD)
    assert action.gives_up


async def test_the_learner_sees_the_persona_and_the_card_only():
    ai, fake = learner(reply(call("LearnerAnswer", answer="bin")))
    await ai.act(CARD)
    system, human = fake.seen[0]
    assert system.content == PROMPT.text  # the fixed text first, for caching
    item = json.loads(human.content)
    assert item == {
        "persona": {"level": "A1", "behavior": "Forgets verb endings."},
        "card": {"type": "fill_gap", "difficulty": "A1", "prompt": "Ich ___ Anna.", "meaning_en": "I am Anna."},
    }


async def test_an_output_with_no_answer_fails():
    ai, _ = learner(reply())  # no tool call, so nothing to parse
    with pytest.raises(LearnerFailed):
        await ai.act(CARD)


def test_learner_model_overrides_the_model_of_learner_toml(tmp_path, monkeypatch):
    path = tmp_path / "learner.toml"
    path.write_text('model = "anthropic:claude-sonnet-5-5"\n[params]\neffort = "low"\n')
    monkeypatch.setenv("LEARNER_MODEL", "anthropic:claude-haiku-5-5")
    assert LearnerConfig.load(path) == LearnerConfig("anthropic:claude-haiku-5-5", {"effort": "low"})
    monkeypatch.delenv("LEARNER_MODEL")
    assert LearnerConfig.load(path).model == "anthropic:claude-sonnet-5-5"


def test_personas_of_both_kinds_load(tmp_path):
    path = tmp_path / "personas.yaml"
    path.write_text("- {id: s, level: A1, free_write: {A1: x}}\n- {id: a, kind: ai, level: B1, behavior: y}\n")
    personas = load_personas(path)
    assert personas["s"].kind == "scripted" and personas["a"] == AiPersona(id="a", kind="ai", level="B1", behavior="y")


def test_an_ai_persona_needs_a_behavior(tmp_path):
    path = tmp_path / "personas.yaml"
    path.write_text("- {id: a, kind: ai, level: B1}\n")
    with pytest.raises(ValidationError):
        load_personas(path)


@pytest.mark.parametrize("kind, persona", [("ai", "s"), ("scripted", "a")])
def test_a_scenario_needs_a_persona_of_its_kind(tmp_path, kind, persona):
    personas = {"s": PERSONA.model_copy(update={"kind": "scripted"}), "a": PERSONA}
    path = tmp_path / "scenarios.yaml"
    path.write_text(f"- {{id: x, persona: {persona}, kind: {kind}, evaluations: [5]}}\n")
    with pytest.raises(ValueError, match=f"not a {kind} persona"):
        load_scenarios(path, personas)  # type: ignore[arg-type]
