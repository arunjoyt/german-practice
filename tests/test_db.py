"""Database tests: the turn log, the open mistake questions, and the M4c migration (design §15, item 3)."""

import asyncio

import psycopg
import pytest
from psycopg.errors import CheckViolation, UniqueViolation

from german_practice.config import ROOT
from german_practice.db import Answer
from german_practice.mistakes import OpenMistake
from tests.conftest import TEST_DB, add_turn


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
                "insert into turns (learner_id, seq, source, theme, prompt, meaning_en, accepted_answers)"
                " values (%s, 99, 'tutor', 't', 'p', 'm', '{}')",
                (learner,),
            )
    assert await add_turn(db, learner, open_turn=True, prompt="other") == first


async def test_a_mistake_question_needs_its_first_turn(db, learner):
    with pytest.raises(CheckViolation):
        async with db.pool.connection() as conn:
            await conn.execute(
                "insert into turns (learner_id, seq, source, theme, prompt, meaning_en, accepted_answers)"
                " values (%s, 1, 'mistake', 't', 'p', 'm', '{}')",
                (learner,),
            )


async def test_save_answer_only_once(db, learner):
    turn = await add_turn(db, learner, open_turn=True)
    assert await db.save_answer(turn.id, Answer("bin", "correct", "exact", None, None))
    assert await db.save_answer(turn.id, Answer("habe", "wrong", "tutor", None, None)) is None


async def test_a_learner_cannot_read_the_turn_of_another_learner(db, learner):
    other = await db.create_learner()
    turn = await add_turn(db, other, answer="secret")
    assert await db.get_turn(learner, turn.id) is None
    assert await db.answered_turns(learner, None, 10) == []


async def test_open_mistakes(db, learner):
    closed = await add_turn(db, learner, result="wrong", checked_by="tutor")  # seq 1
    gave_up = await add_turn(db, learner, result="wrong", checked_by="gave_up", answer=None)  # seq 2
    await add_turn(db, learner, origin=closed)  # seq 3: one correct answer closes it
    unchecked = await add_turn(db, learner, result="wrong", checked_by="tutor")  # seq 4
    await add_turn(db, learner, origin=unchecked, result=None, checked_by="none")  # seq 5: still open
    await add_turn(db, learner, result=None, checked_by="none")  # seq 6: only unchecked, not a mistake
    await add_turn(db, learner, origin=gave_up, open_turn=True)  # seq 7: open, still a mistake
    next_seq, mistakes = await db.open_mistakes(learner)
    assert next_seq == 8
    assert mistakes == [OpenMistake(gave_up.id, 7, 2), OpenMistake(unchecked.id, 5, 4)]


async def test_open_mistakes_of_a_new_learner(db, learner):
    assert await db.open_mistakes(learner) == (1, [])


async def test_google_learner_is_made_once_for_each_account(db):
    """The first sign-in makes the learner. Two sign-ins at the same time get the same learner (DESIGN-M4 §2.2)."""
    first = await asyncio.gather(*(db.google_learner("account-a") for _ in range(4)))
    assert len(set(first)) == 1 and await db.learner_exists(first[0])
    assert await db.google_learner("account-a") == first[0]
    assert await db.google_learner("account-b") != first[0]


M4B_TURN = """
insert into turns (learner_id, seq, source, starter_id, type, difficulty, topic, theme, prompt, accepted_answers,
                   answered_at, answer, result, checked_by, why_text, why_at)
values (%s, 1, 'starter', 's1', 'translate', 'A2', 'word order', 'work', 'I work.', '{Ich arbeite.}',
        now(), 'Ich arbeite', 'correct', 'exact', 'why', now())
returning id
"""


def test_migration_deletes_the_turns_and_keeps_the_learners(db):
    """DESIGN-M4c §2.6: the release deletes all turns once. The learners and the AI call records stay."""
    with psycopg.connect(TEST_DB, autocommit=True) as conn:
        conn.execute("drop schema if exists m4c cascade; create schema m4c")
        try:
            conn.execute("set search_path to m4c")
            for name in ("001_init.sql", "002_tool_calls.sql", "003_google_sign_in.sql", "004_daily_limits.sql"):
                conn.execute((ROOT / "migrations" / name).read_bytes())
            learner = conn.execute("insert into learners (id, google_sub) values (gen_random_uuid(), 'g') returning id")
            learner_id = learner.fetchone()[0]  # type: ignore[index]
            turn_id = conn.execute(M4B_TURN, (learner_id,)).fetchone()[0]  # type: ignore[index]
            conn.execute(
                "insert into ai_calls (learner_id, call_id, turn_id, kind, model, prompt_version, latency_ms,"
                " usage_complete, outcome) values (%s, gen_random_uuid(), %s, 'why', 'm', 'v', 1, true, 'ok')",
                (learner_id, turn_id),
            )
            conn.execute((ROOT / "migrations" / "005_simpler_practice.sql").read_bytes())
            assert conn.execute("select count(*) from turns").fetchone() == (0,)
            assert conn.execute("select id, google_sub from learners").fetchall() == [(learner_id, "g")]
            assert conn.execute("select kind, turn_id from ai_calls").fetchall() == [("why", None)]
            columns = {
                r[0]
                for r in conn.execute(
                    "select column_name from information_schema.columns"
                    " where table_schema = 'm4c' and table_name = 'turns'"
                )
            }
            assert {"type", "difficulty", "topic", "starter_id", "why_text"}.isdisjoint(columns)
            assert "origin_turn_id" in columns
        finally:
            conn.execute("drop schema m4c cascade")
