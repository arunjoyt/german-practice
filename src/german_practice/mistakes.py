"""Mistake topics (design §4.3). Read from the turn log before each question call."""

from datetime import datetime, timezone
from uuid import UUID

from german_practice.db import Database

MAX_MISTAKE_TOPICS = 5
RECENT_TURNS = 10


async def mistake_topics(db: Database, learner_id: UUID, limit: int = MAX_MISTAKE_TOPICS) -> list[str]:
    """Topics whose last checked result is wrong, oldest practice first.

    Topics of the last 10 answered turns are left out: the question call already sees them.
    """
    recent = {t.topic for t in await db.recent_answered(learner_id, RECENT_TURNS)}
    stats = await db.topic_stats(learner_id)
    open_mistakes = [s for s in stats if s.last_result == "wrong" and s.topic not in recent]
    open_mistakes.sort(key=lambda s: s.last_practiced or datetime.min.replace(tzinfo=timezone.utc))
    return [s.topic for s in open_mistakes[:limit]]
