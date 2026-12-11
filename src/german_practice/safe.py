"""Safe questions (design §9): used when the app cannot use a question from the tutor."""

import random
from uuid import UUID

from german_practice.checks import RECENT_QUESTIONS, question_key
from german_practice.db import Database
from german_practice.mistakes import mistake_topics
from german_practice.schemas import Question
from german_practice.starter import StarterBank, StarterQuestion
from german_practice.turns import Draft, Turn


class SafePicker:
    def __init__(self, db: Database, starters: StarterBank):
        self.db = db
        self.starters = starters

    async def pick(self, learner_id: UUID) -> Draft:
        """Use the first tier that has a question. Never free write, never a recent question."""
        recent = {question_key(t.type, t.prompt) for t in await self.db.last_turns(learner_id, RECENT_QUESTIONS)}
        for tier in (self._mistake_tier, self._proven_tier):
            candidates = await tier(learner_id, recent)
            if candidates:
                return Draft.copy_of(random.choice(candidates))  # noqa: S311 - picks a question, not a secret
        return starter_draft(await self._starter(learner_id, recent))

    async def _mistake_tier(self, learner_id: UUID, recent: set) -> list[Turn]:
        topics = await mistake_topics(self.db, learner_id)
        if not topics:
            return []
        turns = _unique_newest(await self.db.wrong_turns_on(learner_id, topics), recent)
        newest_per_topic: dict[str, Turn] = {}
        for t in turns:
            newest_per_topic.setdefault(t.topic, t)
        return list(newest_per_topic.values())

    async def _proven_tier(self, learner_id: UUID, recent: set) -> list[Turn]:
        return _unique_newest(await self.db.proven_turns(learner_id), recent)

    async def _starter(self, learner_id: UUID, recent: set[tuple[str, str]]) -> StarterQuestion:
        fresh = [q for q in self.starters.active if question_key(q.type, q.prompt) not in recent]
        if fresh:
            return random.choice(fresh)  # noqa: S311 - picks a question, not a secret
        last_seq = await self.db.starter_last_seq(learner_id)
        return min(self.starters.active, key=lambda q: last_seq.get(q.id, 0))


def starter_draft(question: StarterQuestion) -> Draft:
    plain = Question.model_validate(question.model_dump(include=set(Question.model_fields)))
    return Draft(question=plain, source="starter", starter_id=question.id)


def _unique_newest(turns: list[Turn], recent: set[tuple[str, str]]) -> list[Turn]:
    """Drop recent questions and repeated copies. Turns come newest first, so the newest copy stays."""
    seen = set(recent)
    unique = []
    for t in turns:
        key = question_key(t.type, t.prompt)
        if key not in seen:
            seen.add(key)
            unique.append(t)
    return unique
