"""The personas, and the scripted learners (DESIGN-M2a §3.1). A scripted learner makes no AI call."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, get_args

import yaml
from pydantic import BaseModel, model_validator

from german_practice.schemas import Level
from german_practice.turns import Turn

LEVELS: tuple[Level, ...] = get_args(Level)

# The rule numbers that `persona_rule` records (§3.1).
RULE_WRONG_UNTIL = 1
RULE_ABOVE_LEVEL = 2
RULE_WEAK = 3


class WeakRule(BaseModel):
    """A regular expression, not case sensitive, on the topic label or on an accepted answer."""

    topic: str | None = None
    answer: str | None = None

    @model_validator(mode="after")
    def _one_pattern(self) -> "WeakRule":
        if (self.topic is None) == (self.answer is None):
            raise ValueError("a weak rule needs exactly one of topic and answer")
        re.compile(self.topic or self.answer or "")
        return self

    def matches(self, turn: Turn) -> bool:
        if self.topic is not None:
            return re.search(self.topic, turn.topic, re.IGNORECASE) is not None
        assert self.answer is not None
        return any(re.search(self.answer, a, re.IGNORECASE) for a in turn.accepted_answers)


class Persona(BaseModel):
    id: str
    kind: Literal["scripted"] = "scripted"
    level: Level  # the highest difficulty that the learner answers correctly
    weak: list[WeakRule] = []
    wrong_until: int = 0  # wrong on all turns up to this scenario turn
    free_write: dict[Level, str]  # a fixed answer for each difficulty from A1 to level

    @model_validator(mode="after")
    def _free_write_up_to_level(self) -> "Persona":
        missing = [lv for lv in LEVELS[: _rank(self.level) + 1] if not self.free_write.get(lv, "").strip()]
        if missing:
            raise ValueError(f"persona {self.id!r} has no free_write answer for {', '.join(missing)}")
        return self


class AiPersona(BaseModel):
    """A persona for an AI learner (§3.2)."""

    id: str
    kind: Literal["ai"]
    level: Level  # the level that the learner plays
    behavior: str  # how the learner answers, in plain English, for the learner prompt


AnyPersona = Persona | AiPersona


@dataclass(frozen=True)
class Action:
    """What the learner does with one question. No answer means "I don't know"."""

    answer: str | None
    persona_rule: int | None  # the first rule that made the decision wrong; None when correct

    @property
    def gives_up(self) -> bool:
        return self.answer is None


class ScriptedLearner:
    def __init__(self, persona: Persona):
        self.persona = persona

    def act(self, turn_no: int, turn: Turn) -> Action:
        """`turn_no` counts the turns of the scenario from 1, without the seeded history."""
        rule = self.wrong_rule(turn_no, turn)
        if rule is not None:
            return Action(answer=None, persona_rule=rule)
        return Action(answer=self._correct_answer(turn), persona_rule=None)

    def wrong_rule(self, turn_no: int, turn: Turn) -> int | None:
        """The rules in the order of §3.1."""
        if turn_no <= self.persona.wrong_until:
            return RULE_WRONG_UNTIL
        if _rank(turn.difficulty) > _rank(self.persona.level):
            return RULE_ABOVE_LEVEL
        if any(rule.matches(turn) for rule in self.persona.weak):
            return RULE_WEAK
        return None

    def _correct_answer(self, turn: Turn) -> str:
        if turn.type == "free_write":
            return self.persona.free_write[turn.difficulty]
        if not turn.accepted_answers:
            # The question checks make this impossible for fill_gap and translate (DESIGN-M1 §8).
            raise ValueError(f"turn {turn.id} has no accepted answer")
        return turn.accepted_answers[0]  # an exact match, so no AI call


def load_personas(path: Path) -> dict[str, AnyPersona]:
    """Raises a ValueError when a persona is not valid, so the run stops before it starts."""
    personas = [_persona(item) for item in yaml.safe_load(path.read_text())]
    by_id = {p.id: p for p in personas}
    if len(by_id) != len(personas):
        raise ValueError("persona ids must be unique")
    return by_id


def _persona(item: dict) -> AnyPersona:
    return AiPersona.model_validate(item) if item.get("kind") == "ai" else Persona.model_validate(item)


def _rank(level: Level) -> int:
    return LEVELS.index(level)
