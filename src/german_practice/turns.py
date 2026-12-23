"""The turn record (design §5.2) and the draft of a new turn."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from german_practice.checks import GAP
from german_practice.schemas import CheckedBy, Question, Result

Source = Literal["tutor", "mistake"]


class Turn(BaseModel):
    id: int
    learner_id: UUID
    seq: int
    source: Source
    origin_turn_id: int | None  # a mistake question: the first turn of its question (DESIGN-M4c §4)
    prompt: str
    meaning_en: str
    accepted_answers: list[str]
    asked_at: datetime
    answer: str | None
    answered_at: datetime | None
    result: Result | None
    checked_by: CheckedBy | None
    correct_answer: str | None
    reason: str | None

    @property
    def is_open(self) -> bool:
        return self.answered_at is None

    @property
    def question_id(self) -> int:
        """The first turn of the question. A mistake question that comes back is the same question."""
        return self.origin_turn_id or self.id

    @property
    def sentence(self) -> str:
        """The full sentence: the first accepted answer in the gap."""
        return self.prompt.replace(GAP, self.accepted_answers[0], 1) if self.accepted_answers else self.prompt

    def as_question(self) -> Question:
        return Question.model_validate(self.model_dump(include=set(Question.model_fields)))


class Draft(BaseModel):
    """A question that is about to become a new open turn."""

    question: Question
    source: Source
    origin_turn_id: int | None = None

    @classmethod
    def mistake(cls, turn: Turn) -> "Draft":
        """The same question again: the same sentence, English meaning, and accepted answers (SPEC §6.2)."""
        return cls(question=turn.as_question(), source="mistake", origin_turn_id=turn.question_id)
