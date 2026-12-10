"""The tutor's tools (design §6). The learner ID comes from the runtime context, never the model."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from langchain.tools import ToolRuntime, tool

from german_practice.db import Database
from german_practice.domain import TopicStat

MAX_SEARCH = 20
MAX_TOPICS = 50


@dataclass
class TutorContext:
    learner_id: UUID
    db: Database


@tool
async def search_turn_log(
    runtime: ToolRuntime[TutorContext],
    topic: str | None = None,
    result: Literal["correct", "wrong"] | None = None,
    since_days: int | None = None,
    limit: int = 10,
) -> str:
    """Find earlier turns of the learner by topic, result, or time. Newest first.

    Args:
        topic: case-insensitive part of the topic label.
        result: only turns with this result.
        since_days: only turns answered in the last N days.
        limit: maximum number of turns, 1 to 20.
    """
    ctx = runtime.context
    limit = max(1, min(limit, MAX_SEARCH))
    turns = await ctx.db.search_turns(ctx.learner_id, topic, result, since_days, limit)
    return "\n".join(t.model_line() for t in turns) or "No turns found."


@tool
async def list_topics(runtime: ToolRuntime[TutorContext]) -> str:
    """List the learner's topics with wrong and total answers, last result, and days since last practice."""
    ctx = runtime.context
    stats = await ctx.db.topic_stats(ctx.learner_id, MAX_TOPICS)
    return "\n".join(_topic_line(s) for s in stats) or "No topics yet."


TOOLS = [search_turn_log, list_topics]


def _topic_line(stat: TopicStat) -> str:
    days = (datetime.now(UTC) - stat.last_practiced).days if stat.last_practiced else None
    return json.dumps(
        {
            "topic": stat.topic,
            "wrong": stat.wrong,
            "answers": stat.answers,
            "last_result": stat.last_result,
            "days_ago": days,
        },
        ensure_ascii=False,
    )
