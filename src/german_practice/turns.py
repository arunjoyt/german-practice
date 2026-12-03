"""The turn record (design §5.2) and its compact format for the model (§6.3)."""

import json
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from german_practice.schemas import CheckedBy, Level, Question, QuestionType, Result

ALL_FIELDS = (
    "seq",
    "type",
    "difficulty",
    "topic",
    "prompt",
    "learner_answer",
    "result",
    "correct_answer",
    "why",
    "days_ago",
)


class Turn(BaseModel):
    id: int
    learner_id: UUID
    seq: int
    source: str
    starter_id: str | None
    type: QuestionType
    difficulty: Level
    topic: str
    theme: str
    prompt: str
    meaning_en: str | None
    accepted_answers: list[str]
    asked_at: datetime
    answer: str | None
    answered_at: datetime | None
    result: Result | None
    checked_by: CheckedBy | None
    correct_answer: str | None
    reason: str | None
    why_text: str | None
    why_example: str | None
    why_at: datetime | None

    @property
    def is_open(self) -> bool:
        return self.answered_at is None

    def as_question(self) -> Question:
        return Question.model_validate(self.model_dump(include=set(Question.model_fields)))

    def model_line(self, fields: tuple[str, ...] = ALL_FIELDS) -> str:
        """One JSON line. The learner's text is only ever a string value (SPEC §7.3, rule 9)."""
        values = {name: self._field(name) for name in fields}
        if self.checked_by == "gave_up":
            values["gave_up"] = True
        elif self.checked_by in ("none", "code"):
            values["unchecked"] = True
        return json.dumps(values, ensure_ascii=False)

    def _field(self, name: str):
        if name == "learner_answer":
            return self.answer
        if name == "why":
            return self.why_at is not None
        if name == "days_ago":
            moment = self.answered_at or self.asked_at
            return (datetime.now(UTC) - moment).days
        return getattr(self, name)


def model_lines(turns: list[Turn]) -> str:
    return "\n".join(t.model_line() for t in turns) or "(none)"


class Draft(BaseModel):
    """A question that is about to become a new open turn."""

    question: Question
    source: Literal["starter", "tutor", "safe"]
    starter_id: str | None = None

    @classmethod
    def copy_of(cls, turn: Turn) -> "Draft":
        """A safe copy of an old turn. It keeps starter_id for the fixed reason (§9)."""
        return cls(question=turn.as_question(), source="safe", starter_id=turn.starter_id)
