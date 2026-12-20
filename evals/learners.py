"""The personas and the scripted learners (DESIGN-M2a §3.1, DESIGN-M4c §2.7). A scripted learner makes no AI call."""

import re
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import BaseModel, field_validator

from german_practice.turns import Turn

# The rule numbers that `persona_rule` records.
RULE_WRONG_UNTIL = 1
RULE_WEAK = 2


class Persona(BaseModel):
    id: str
    wrong_until: int = 0  # "I don't know" on all turns up to this scenario turn
    weak: list[str] = []  # regular expressions, not case sensitive, on the accepted answers

    @field_validator("weak")
    @classmethod
    def _patterns_compile(cls, patterns: list[str]) -> list[str]:
        for p in patterns:
            try:
                re.compile(p)
            except re.error as e:
                raise ValueError(f"weak pattern {p!r} is not valid: {e}") from e
        return patterns


@dataclass(frozen=True)
class Action:
    """What the learner does with one question. No answer means "I don't know"."""

    answer: str | None
    persona_rule: int | None  # the rule that made the decision wrong; None when correct


class ScriptedLearner:
    def __init__(self, persona: Persona):
        self.persona = persona

    def act(self, turn_no: int, turn: Turn) -> Action:
        """`turn_no` counts the turns of the scenario from 1. A correct answer is the first accepted answer, an exact
        match, so the check call never runs. A wrong answer is "I don't know", so a mistake question opens."""
        rule = self.wrong_rule(turn_no, turn)
        return Action(None, rule) if rule is not None else Action(turn.accepted_answers[0], None)

    def wrong_rule(self, turn_no: int, turn: Turn) -> int | None:
        if turn_no <= self.persona.wrong_until:
            return RULE_WRONG_UNTIL
        if any(re.search(p, a, re.IGNORECASE) for p in self.persona.weak for a in turn.accepted_answers):
            return RULE_WEAK
        return None


def load_personas(path: Path) -> dict[str, Persona]:
    """Raises a ValueError when a persona is not valid, so the run stops before it starts."""
    personas = [Persona.model_validate(item) for item in yaml.safe_load(path.read_text())]
    by_id = {p.id: p for p in personas}
    if len(by_id) != len(personas):
        raise ValueError("persona ids must be unique")
    return by_id
