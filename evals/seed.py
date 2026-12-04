"""Seeded history (DESIGN-M2a §3.3): earlier turns, written directly to `turns`."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal
from uuid import UUID

import yaml
from pydantic import BaseModel, Field, model_validator

from german_practice.checks import normalize_topic, question_errors
from german_practice.db import Database
from german_practice.schemas import Question

MINUTES_PER_TURN = 2  # keeps the asked_at values of one day in order
ANSWER_SECONDS = 30


class HistoryQuestion(Question):
    """A question of the history, with the answers that the history turns use."""

    answer: str | None = None  # free_write only: the learner text of a correct turn
    wrong_answer: str | None = None  # fill_gap and translate: the learner answer of a wrong turn
    reason: str | None = None  # the tutor reason of a wrong turn


class HistoryTurn(BaseModel):
    q: str
    days_ago: int = Field(ge=0)
    result: Literal["correct", "wrong", "gave_up"]


class History(BaseModel):
    questions: dict[str, HistoryQuestion]
    turns: list[HistoryTurn]

    @classmethod
    def load(cls, path: Path) -> "History":
        return cls.model_validate(yaml.safe_load(path.read_text()))

    @model_validator(mode="after")
    def _consistent(self) -> "History":
        for qid, q in self.questions.items():
            _check_question(qid, q)
        days = [t.days_ago for t in self.turns]
        if days != sorted(days, reverse=True):
            raise ValueError("days_ago must not grow from one turn to the next")
        for n, t in enumerate(self.turns, 1):
            _check_turn(n, t, self.questions.get(t.q))
        return self


async def seed_history(db: Database, learner_id: UUID, history: History, now: datetime | None = None) -> None:
    """Write the history as answered tutor turns with seq 1 to N. The learner must have no turns."""
    if await db.has_turns(learner_id):
        raise ValueError("seed a history only for a new learner")
    now = now or datetime.now(UTC)
    rows = [_row(learner_id, n, t, history, now) for n, t in enumerate(history.turns, 1)]
    async with db.pool.connection() as conn, conn.cursor() as cur:
        await cur.executemany(_INSERT, rows)


def _row(learner_id: UUID, seq: int, t: HistoryTurn, history: History, now: datetime) -> tuple:
    q = history.questions[t.q]
    # One step more than the turns left, so that the last answered_at is in the past too.
    steps = len(history.turns) - seq + 1
    asked = now - timedelta(days=t.days_ago, minutes=MINUTES_PER_TURN * steps)
    answer, result, checked_by, correct_answer, reason = _answer(q, t.result)
    return (
        learner_id,
        seq,
        q.type,
        q.difficulty,
        q.topic,
        q.theme,
        q.prompt,
        q.meaning_en,
        q.accepted_answers,
        asked,
        answer,
        asked + timedelta(seconds=ANSWER_SECONDS),
        result,
        checked_by,
        correct_answer,
        reason,
    )


def _answer(q: HistoryQuestion, result: str) -> tuple:
    """(answer, result, checked_by, correct_answer, reason), as `Practice` saves them."""
    first = q.accepted_answers[0] if q.accepted_answers else None
    if result == "gave_up":
        return None, "wrong", "gave_up", first, None
    if result == "wrong":
        return q.wrong_answer, "wrong", "tutor", first, q.reason
    if q.type == "free_write":
        return q.answer, "correct", "tutor", q.answer, None
    return first, "correct", "exact", first, None


def _check_question(qid: str, q: HistoryQuestion) -> None:
    # 99 answered turns: the history is not new, so the A1-only rule does not apply.
    errors = question_errors(q, answered_count=99)
    if q.topic != normalize_topic(q.topic):
        errors.append("the topic label is not normalized")
    if q.type == "free_write" and not q.answer:
        errors.append("a free_write question needs an answer")
    if q.type != "free_write" and not (q.wrong_answer and q.reason):
        errors.append("needs a wrong_answer and a reason")
    if errors:
        raise ValueError(f"history question {qid!r}: {'; '.join(errors)}")


def _check_turn(n: int, t: HistoryTurn, q: HistoryQuestion | None) -> None:
    if q is None:
        raise ValueError(f"history turn {n}: no question {t.q!r}")
    if q.type == "free_write" and t.result == "wrong":
        raise ValueError(f"history turn {n}: a free_write turn can be correct or gave_up only")


_INSERT = """
insert into turns (learner_id, seq, source, type, difficulty, topic, theme, prompt, meaning_en,
                   accepted_answers, asked_at, answer, answered_at, result, checked_by, correct_answer, reason)
values (%s, %s, 'tutor', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""
