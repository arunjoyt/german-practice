"""The three AI calls with their inputs (design §4). Raises AICallFailed when a call fails."""

import json
from uuid import UUID

from german_practice.checks import RECENT_QUESTIONS, normalize_topic, question_errors, question_key, repeats_topic
from german_practice.db import Database
from german_practice.llm import LLM, AICallFailed, QuestionOutput
from german_practice.mistakes import mistake_topics
from german_practice.schemas import CheckResult, Question, WhyResult
from german_practice.tools import TutorContext
from german_practice.turns import Turn

RECENT_TURNS = 10
MAX_TOPIC_LABELS = 100
CHECK_FIELDS = ("type", "difficulty", "prompt", "meaning_en", "accepted_answers", "learner_answer")
WHY_FIELDS = ("type", "difficulty", "prompt", "learner_answer", "correct_answer", "reason")


class Tutor:
    def __init__(self, db: Database, llm: LLM):
        self.db = db
        self.llm = llm

    async def check(self, turn: Turn, answer: str) -> CheckResult:
        data = turn.model_copy(update={"answer": answer}).model_line(CHECK_FIELDS)
        return await self.llm.check(turn.learner_id, turn.id, data)

    async def why(self, turn: Turn) -> WhyResult:
        return await self.llm.why(turn.learner_id, turn.id, turn.model_line(WHY_FIELDS))

    async def question(self, learner_id: UUID) -> QuestionOutput:
        """Write the next question. Its topic label is normalized (§8.1)."""
        recent = await self.db.recent_answered(learner_id, RECENT_TURNS)
        answered = await self.db.answered_count(learner_id)
        data = _question_input(
            answered,
            recent,
            await mistake_topics(self.db, learner_id),
            await self.db.topic_labels(learner_id, MAX_TOPIC_LABELS),
        )
        context = TutorContext(learner_id=learner_id, db=self.db)
        seen = {question_key(t.type, t.prompt) for t in await self.db.last_turns(learner_id, RECENT_QUESTIONS)}

        previous = recent[0] if recent else None

        def validate(q: Question) -> list[str]:
            return question_errors(q, answered, seen)

        def style(q: Question) -> str | None:
            if previous and repeats_topic(q, previous.topic, previous.result):
                return "ok_repeated_topic"
            return None

        try:
            out = await self.llm.question(learner_id, context, data, validate, style)
        except AICallFailed as first:
            if first.outcome != "invalid_question":
                raise
            out = await self._retry(learner_id, context, data, validate, style, first)
        out.question.topic = normalize_topic(out.question.topic)
        return out

    async def _retry(self, learner_id, context, data, validate, style, first: AICallFailed) -> QuestionOutput:
        """Ask one time again, with the rejected question and the failed rules (§8.2)."""
        try:
            out = await self.llm.question(learner_id, context, _retry_input(data, first), validate, style)
        except AICallFailed as second:
            second.earlier_call_ids = first.call_ids
            raise
        out.earlier_call_ids = first.call_ids
        return out


def _question_input(answered: int, recent: list[Turn], mistakes: list[str], labels: list[str]) -> str:
    """Learner data for the question call. The fixed system prompt comes first, for caching."""
    oldest_first = list(reversed(recent))
    return "\n\n".join(
        [
            f"answered_turns: {answered}",
            f"last_result: {_last_result(recent[0]) if recent else 'none'}",
            "recent_turns:\n" + ("\n".join(t.model_line() for t in oldest_first) or "(none)"),
            "mistake_topics: " + (", ".join(mistakes) or "(none)"),
            "topic_labels: " + (", ".join(labels) or "(none)"),
        ]
    )


def _retry_input(data: str, failed: AICallFailed) -> str:
    rejected = failed.raw.model_dump_json() if isinstance(failed.raw, Question) else json.dumps(str(failed.raw))
    return "\n\n".join(
        [
            data,
            f"rejected_question: {rejected}",
            f"rejected_because: {failed.detail}",
        ]
    )


def _last_result(turn: Turn) -> str:
    if turn.checked_by == "gave_up":
        return "wrong (gave up)"
    return turn.result or "unchecked"
