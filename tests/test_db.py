"""Database tests: tools, mistake topics, topic labels (design §15, item 3)."""

import asyncio
import json
from types import SimpleNamespace

import pytest
from psycopg.errors import UniqueViolation

from german_practice.db import Answer
from german_practice.mistakes import mistake_topics
from german_practice.tools import TutorContext, list_topics, search_turn_log
from tests.conftest import add_turn


def runtime(db, learner_id):
    return SimpleNamespace(context=TutorContext(learner_id=learner_id, db=db))


async def call_tool(tool, rt, **args) -> str:
    # Call the wrapped function directly: invoking through LangChain needs a full ToolRuntime.
    return await tool.coroutine(runtime=rt, **args)


async def test_seq_counts_per_learner(db, learner):
    other = await db.create_learner()
    a = await add_turn(db, learner)
    b = await add_turn(db, learner)
    c = await add_turn(db, other)
    assert (a.seq, b.seq, c.seq) == (1, 2, 1)


async def test_one_open_turn_per_learner(db, learner):
    first = await add_turn(db, learner, open_turn=True)
    with pytest.raises(UniqueViolation):
        async with db.pool.connection() as conn:
            await conn.execute(
                "insert into turns (learner_id, seq, source, type, difficulty, topic, theme, prompt, accepted_answers)"
                " values (%s, 99, 'tutor', 'fill_gap', 'A1', 't', 't', 'p', '{}')",
                (learner,),
            )
    assert await add_turn(db, learner, open_turn=True, prompt="other") == first


async def test_save_answer_only_once(db, learner):
    turn = await add_turn(db, learner, open_turn=True)
    assert await db.save_answer(turn.id, Answer("bin", "correct", "exact", None, None))
    assert await db.save_answer(turn.id, Answer("habe", "wrong", "tutor", None, None)) is None


async def test_search_cannot_read_other_learner(db, learner):
    other = await db.create_learner()
    await add_turn(db, other, topic="dativ", answer="secret")
    await add_turn(db, learner, topic="akkusativ", answer="mine")
    out = await call_tool(search_turn_log, runtime(db, learner))
    assert "mine" in out and "secret" not in out
    assert "secret" not in await call_tool(list_topics, runtime(db, learner))
    assert await db.get_turn(learner, (await db.last_turns(other))[0].id) is None


async def test_search_filters(db, learner):
    await add_turn(db, learner, topic="perfekt with sein", result="wrong", checked_by="tutor")
    await add_turn(db, learner, topic="perfekt with haben")
    await add_turn(db, learner, topic="dativ", result="wrong", checked_by="tutor")
    out = await call_tool(search_turn_log, runtime(db, learner), topic="PERFEKT", result="wrong")
    lines = [json.loads(line) for line in out.splitlines()]
    assert [line["topic"] for line in lines] == ["perfekt with sein"]


async def test_search_limit_is_capped(db, learner):
    for _ in range(25):
        await add_turn(db, learner)
    out = await call_tool(search_turn_log, runtime(db, learner), limit=100)
    assert len(out.splitlines()) == 20


async def test_turn_line_flags(db, learner):
    await add_turn(db, learner, result="wrong", checked_by="gave_up", answer=None)
    await add_turn(db, learner, result=None, checked_by="none")
    lines = [json.loads(x) for x in (await call_tool(search_turn_log, runtime(db, learner))).splitlines()]
    assert lines[0]["unchecked"] and lines[0]["result"] is None
    assert lines[1]["gave_up"] and lines[1]["learner_answer"] is None


async def test_list_topics_counts(db, learner):
    await add_turn(db, learner, topic="dativ", result="wrong", checked_by="tutor")
    await add_turn(db, learner, topic="dativ")
    await add_turn(db, learner, topic="dativ", result=None, checked_by="none")
    (row,) = [json.loads(x) for x in (await call_tool(list_topics, runtime(db, learner))).splitlines()]
    assert row == {"topic": "dativ", "wrong": 1, "answers": 3, "last_result": "correct", "days_ago": 0}


async def test_topic_labels_most_recent_first(db, learner):
    for topic in ["a", "b", "a", "c"]:
        await add_turn(db, learner, topic=topic)
    await add_turn(db, learner, topic="open", open_turn=True)
    assert await db.topic_labels(learner) == ["c", "a", "b"]
    assert await db.topic_labels(learner, limit=2) == ["c", "a"]


async def _fill_recent(db, learner, n=10):
    for i in range(n):
        await add_turn(db, learner, topic=f"recent {i}")


async def test_mistake_topics(db, learner):
    await add_turn(db, learner, topic="closed", result="wrong", checked_by="tutor")
    await add_turn(db, learner, topic="closed")  # one correct answer closes it
    await add_turn(db, learner, topic="old", result="wrong", checked_by="tutor")
    await add_turn(db, learner, topic="gave up", result="wrong", checked_by="gave_up")
    await add_turn(db, learner, topic="unchecked stays", result="wrong", checked_by="tutor")
    await add_turn(db, learner, topic="unchecked stays", result=None, checked_by="none")
    await add_turn(db, learner, topic="only unchecked", result=None, checked_by="none")
    await _fill_recent(db, learner)
    assert await mistake_topics(db, learner) == ["old", "gave up", "unchecked stays"]


async def test_mistake_topics_skip_recent_and_cap(db, learner):
    for i in range(7):
        await add_turn(db, learner, topic=f"m{i}", result="wrong", checked_by="tutor")
    await _fill_recent(db, learner, 9)
    # m6 is in the last 10 answered turns, so it is left out.
    assert await mistake_topics(db, learner) == ["m0", "m1", "m2", "m3", "m4"]


async def test_google_learner_is_made_once_for_each_account(db):
    """The first sign-in makes the learner. Two sign-ins at the same time get the same learner (DESIGN-M4 §2.2)."""
    first = await asyncio.gather(*(db.google_learner("account-a") for _ in range(4)))
    assert len(set(first)) == 1 and await db.learner_exists(first[0])
    assert await db.google_learner("account-a") == first[0]
    assert await db.google_learner("account-b") != first[0]
