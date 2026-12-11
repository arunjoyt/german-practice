"""Starter question loader (design §12)."""

import random
from collections import Counter
from pathlib import Path

import yaml

from german_practice.checks import normalize_topic, question_errors
from german_practice.schemas import Question


class StarterQuestion(Question):
    id: str
    reason: str
    preview: bool
    retired: bool = False


class StarterError(ValueError):
    """The starter file is not valid. The app does not start."""


class StarterBank:
    def __init__(self, questions: list[StarterQuestion]):
        self._by_id = {q.id: q for q in questions}
        self.active = [q for q in questions if not q.retired]

    @classmethod
    def load(cls, path: Path) -> "StarterBank":
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or []
        questions = [StarterQuestion.model_validate(item) for item in raw]
        for q in questions:
            q.topic = normalize_topic(q.topic)
        _validate(questions)
        return cls(questions)

    def get(self, starter_id: str | None) -> StarterQuestion | None:
        """Find any question by ID, also a retired one (§12 rule 3)."""
        return self._by_id.get(starter_id) if starter_id else None

    def random_first(self) -> StarterQuestion:
        """The first question of a new learner: never a preview question."""
        return random.choice([q for q in self.active if not q.preview])  # noqa: S311 - picks a question, not a secret


def _validate(questions: list[StarterQuestion]) -> None:
    repeated = [i for i, n in Counter(q.id for q in questions).items() if n > 1]
    if repeated:
        raise StarterError(f"repeated starter ids: {repeated}")
    active = [q for q in questions if not q.retired]
    for q in active:
        if q.type == "free_write":
            raise StarterError(f"starter {q.id} is free_write")
        if errors := question_errors(q, answered_count=0):
            raise StarterError(f"starter {q.id}: {'; '.join(errors)}")
    if not any(not q.preview for q in active):
        raise StarterError("no starter question with preview: false")
