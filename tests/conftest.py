import os

import psycopg
import pytest

from german_practice.config import ROOT
from german_practice.db import Answer, Database
from german_practice.schemas import Question
from german_practice.starter import StarterBank
from german_practice.turns import Draft

pytest_plugins = ["tests.run_log"]

TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql://german:german@127.0.0.1:5433/german_practice_test")


@pytest.fixture(scope="session")
async def _schema():
    # The fixture drops the whole schema, so refuse any database that is not a test database.
    name = psycopg.conninfo.conninfo_to_dict(TEST_DB).get("dbname", "")
    if not str(name).endswith("_test"):
        pytest.exit(f"TEST_DATABASE_URL must name a database that ends in _test, not {name!r}", returncode=2)
    try:
        with psycopg.connect(TEST_DB, autocommit=True, connect_timeout=3) as conn:
            conn.execute("drop schema public cascade; create schema public")
    except psycopg.OperationalError as e:
        pytest.skip(f"test database not available: {e}")
    db = Database(TEST_DB)
    await db.open()
    await db.migrate(ROOT / "migrations")
    yield db
    await db.close()


@pytest.fixture
async def db(_schema) -> Database:
    async with _schema.pool.connection() as conn:
        await conn.execute("truncate learners, turns, ai_calls restart identity cascade")
    return _schema


@pytest.fixture
async def learner(db):
    return await db.create_learner()


@pytest.fixture(scope="session")
def starters() -> StarterBank:
    return StarterBank.load(ROOT / "data" / "starter_questions.yaml")


def question(**overrides) -> Question:
    fields = dict(
        type="fill_gap",
        difficulty="A1",
        topic="sein present",
        theme="daily life",
        prompt="Ich ___ müde.",
        meaning_en="I am tired.",
        accepted_answers=["bin"],
    )
    return Question(**(fields | overrides))


async def add_turn(
    db: Database,
    learner_id,
    *,
    result="correct",
    checked_by="exact",
    source="tutor",
    starter_id=None,
    answer="x",
    correct_answer=None,
    open_turn=False,
    **question_fields,
):
    """Insert a turn, answered unless open_turn is set."""
    draft = Draft(question=question(**question_fields), source=source, starter_id=starter_id)
    turn = await db.insert_turn(learner_id, draft)
    if open_turn:
        return turn
    return await db.save_answer(turn.id, Answer(answer, result, checked_by, correct_answer, None))


async def add_answers(db: Database, learner_id, results: list[str | None], **fields):
    """Answered turns "Frage n" with the answers "Antwort n" and the given results. None is an unchecked answer."""
    for i, result in enumerate(results, 1):
        checked_by = {"correct": "exact", "wrong": "tutor", None: "none"}[result]
        await add_turn(
            db, learner_id, result=result, checked_by=checked_by, prompt=f"Frage {i}", answer=f"Antwort {i}", **fields
        )


async def add_open_turn(db: Database, learner_id, **question_fields):
    """One answered turn, then an open turn with the given question. Practice then makes no question call."""
    await add_turn(db, learner_id, topic="warm up", prompt="Er ___ hier.", accepted_answers=["ist"])
    return await add_turn(db, learner_id, open_turn=True, **question_fields)
