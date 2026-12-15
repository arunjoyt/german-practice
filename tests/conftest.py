import json
import os
from base64 import b64encode
from dataclasses import dataclass
from uuid import UUID

import httpx
import psycopg
import pytest
from itsdangerous import TimestampSigner

from german_practice.config import ROOT, CallConfig, Settings
from german_practice.db import Answer, Database
from german_practice.limits import Limits
from german_practice.schemas import Question
from german_practice.starter import StarterBank
from german_practice.turns import Draft
from german_practice.web.routes import LEARNER_KEY
from german_practice.web.server import build_app
from tests.fake_google import FakeGoogle
from tests.fakes import StubTutor, stub_practice

pytest_plugins = ["tests.run_log"]

SESSION_KEY = "test-session-key"
RETENTION_DAYS = 14  # the days of the privacy note in the tests
TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql://german:german@127.0.0.1:5433/german_practice_test")


def skip_unless_release(reason: str) -> None:
    """Skip the test, but fail in the release check: the release must not publish an image that no test ran."""
    if os.environ.get("CONTAINER_IMAGE"):
        pytest.fail(f"the release check cannot run: {reason}")
    pytest.skip(reason)


def settings(model: str = "anthropic:claude-haiku-5-5", **fields) -> Settings:
    """Settings with one model for all calls and no environment."""
    call = CallConfig(model=model)
    return Settings(database_url="", check=call, question=call, why=call, **fields)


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
        skip_unless_release(f"test database not available: {e}")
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


async def counts(db) -> tuple[int, int, int]:
    """The rows of learners, turns, and ai_calls."""
    async with db.pool.connection() as conn:
        cur = await conn.execute(
            "select (select count(*) from learners), (select count(*) from turns), (select count(*) from ai_calls)"
        )
        row = await cur.fetchone()
    assert row is not None
    return row


# The web app (DESIGN-M3 §7, DESIGN-M4 §7)


@dataclass
class Chat:
    http: httpx.AsyncClient
    tutor: StubTutor
    google: FakeGoogle


@pytest.fixture
async def chat(db, starters, learner):
    """An httpx client on the app, with the Practice of the test database, a stub tutor, and a fake Google.

    The client has the session cookie of learner_id. With learner_id=None, the client is a visitor.
    With limits, Practice checks the daily limits.
    """
    clients: list[httpx.AsyncClient] = []

    def make(
        learner_id: UUID | None = learner,
        google: FakeGoogle | None = None,
        secure_cookie: bool = False,
        limits: Limits | None = None,
        **queued,
    ) -> Chat:
        tutor, google = StubTutor(**queued), google or FakeGoogle()
        app = build_app(SESSION_KEY, secure_cookie=secure_cookie, trace_retention_days=RETENTION_DAYS)
        app.state.practice = stub_practice(db, starters, tutor, limits)
        app.state.google = google.client()
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        clients.append(httpx.AsyncClient(transport=transport, base_url="http://test"))
        if learner_id:
            clients[-1].cookies.set("session", session_cookie({LEARNER_KEY: str(learner_id)}))
        return Chat(clients[-1], tutor, google)

    yield make
    for client in clients:
        await client.aclose()


@pytest.fixture
def visitor(chat):
    """Like chat, but the client has no session cookie."""
    return lambda **kw: chat(learner_id=None, **kw)


def session_cookie(session: dict, key: str = SESSION_KEY) -> str:
    """A session cookie as Starlette's SessionMiddleware makes it: signed base64 JSON."""
    return TimestampSigner(key).sign(b64encode(json.dumps(session).encode())).decode()
