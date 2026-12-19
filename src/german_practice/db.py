"""Connection pool, migrations, and the SQL of the turn log (design §5)."""

import asyncio
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import LiteralString
from uuid import UUID, uuid4

import psycopg
from psycopg import AsyncConnection, sql
from psycopg.rows import class_row, dict_row
from psycopg_pool import AsyncConnectionPool

from german_practice.domain import AICallRecord
from german_practice.mistakes import OpenMistake
from german_practice.turns import Draft, Turn

PING_TIMEOUT = 2.0  # seconds. The health check route answers 503, and does not wait on a stuck database.


@dataclass
class Answer:
    """What submit_answer and give_up save, in one statement."""

    answer: str | None
    result: str | None
    checked_by: str
    correct_answer: str | None
    reason: str | None


class Database:
    def __init__(self, url: str):
        self.pool = AsyncConnectionPool(url, open=False, min_size=1, max_size=4)

    async def open(self) -> None:
        await self.pool.open()

    async def close(self) -> None:
        await self.pool.close()

    async def ping(self, timeout: float = PING_TIMEOUT) -> bool:
        """True if the database answers in timeout seconds. The time includes the wait for a pool connection."""
        try:
            async with asyncio.timeout(timeout), self.pool.connection() as conn:
                await conn.execute("select 1")
        except (TimeoutError, psycopg.Error):
            return False
        return True

    async def migrate(self, migrations_dir: Path) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(
                "create table if not exists schema_migrations"
                " (name text primary key, applied_at timestamptz not null default now())"
            )
            done = {r[0] for r in await (await conn.execute("select name from schema_migrations")).fetchall()}
            for path in sorted(migrations_dir.glob("*.sql")):
                if path.name not in done:
                    await _apply(conn, path)

    async def create_learner(self, learner_id: UUID | None = None) -> UUID:
        learner_id = learner_id or uuid4()
        async with self.pool.connection() as conn:
            await conn.execute("insert into learners (id) values (%s) on conflict do nothing", (learner_id,))
        return learner_id

    async def google_learner(self, google_sub: str) -> UUID:
        """The learner of a Google account. The first sign-in makes it (DESIGN-M4 §2.2)."""
        made = await self._one(
            "insert into learners (id, google_sub) values (%s, %s) on conflict (google_sub) do nothing returning id",
            (uuid4(), google_sub),
        )
        # On a conflict, the insert returns no row: the learner exists already.
        row = made or await self._one("select id from learners where google_sub = %s", (google_sub,))
        assert row is not None
        return row[0]

    async def learner_exists(self, learner_id: UUID) -> bool:
        row = await self._one("select 1 from learners where id = %s", (learner_id,))
        return row is not None

    # Turns -------------------------------------------------------------

    async def get_turn(self, learner_id: UUID, turn_id: int) -> Turn | None:
        """Read a turn only when it belongs to the learner."""
        return await self._turn("where learner_id = %s and id = %s", (learner_id, turn_id))

    async def open_turn(self, learner_id: UUID) -> Turn | None:
        return await self._turn(_OPEN_TURN, (learner_id,))

    async def answered_turns(self, learner_id: UUID, before_seq: int | None, limit: int) -> list[Turn]:
        """Answered turns with seq less than before_seq (all without it), newest first."""
        return await self._turns(
            "where learner_id = %s and answered_at is not null and (%s::int is null or seq < %s)"
            " order by seq desc limit %s",
            (learner_id, before_seq, before_seq, limit),
        )

    async def answered_turn(self, learner_id: UUID, seq: int) -> Turn | None:
        """The answered turn with this seq. None when that turn is open."""
        return await self._turn("where learner_id = %s and seq = %s and answered_at is not null", (learner_id, seq))

    async def last_turns(self, learner_id: UUID, limit: int = 10) -> list[Turn]:
        """Newest first, open or answered."""
        return await self._turns("where learner_id = %s order by seq desc limit %s", (learner_id, limit))

    async def open_mistakes(self, learner_id: UUID) -> tuple[int, list[OpenMistake]]:
        """The seq of the next turn, and the open mistake questions of the learner (SPEC §6.2)."""
        row = await self._one(_NEXT_SEQ, (learner_id,))
        assert row is not None  # an aggregate always gives one row
        async with self.pool.connection() as conn:
            cur = conn.cursor(row_factory=class_row(OpenMistake))
            await cur.execute(_OPEN_MISTAKES, (learner_id,))
            return row[0], await cur.fetchall()

    async def answered_since(self, learner_id: UUID, start: datetime) -> int:
        """Answers and "I don't know" both save an answered turn."""
        row = await self._one(
            "select count(*) from turns where learner_id = %s and answered_at >= %s", (learner_id, start)
        )
        return row[0] if row else 0

    async def insert_turn(self, learner_id: UUID, draft: Draft, call_id: UUID | None = None) -> Turn:
        """Save a new open turn and link its question call to it, in one transaction (§4.5).

        If a different request made an open turn first, return that turn and save nothing (DESIGN-M3 §2.5).
        """
        q = draft.question
        async with self.pool.connection() as conn, conn.transaction():
            cur = conn.cursor(row_factory=class_row(Turn))
            # The lock makes requests of one learner wait here, so the check below sees the turn of the first one.
            await conn.execute("select 1 from learners where id = %s for update", (learner_id,))
            await cur.execute(f"select * from turns {_OPEN_TURN}", (learner_id,))  # noqa: S608 - a LiteralString constant
            if open_turn := await cur.fetchone():
                return open_turn
            await cur.execute(
                _INSERT_TURN,
                (
                    learner_id,
                    learner_id,
                    draft.source,
                    draft.origin_turn_id,
                    q.theme,
                    q.prompt,
                    q.meaning_en,
                    q.accepted_answers,
                ),
            )
            turn = await cur.fetchone()
            assert turn is not None  # insert ... returning always gives one row
            if call_id is not None:
                await conn.execute("update ai_calls set turn_id = %s where call_id = %s", (turn.id, call_id))
        return turn

    async def save_answer(self, turn_id: int, a: Answer) -> Turn | None:
        """Save the answer and the result together. None when the turn was not open."""
        return await self._turn_returning(
            "update turns set answer = %s, result = %s, checked_by = %s, correct_answer = %s,"
            " reason = %s, answered_at = now() where id = %s and answered_at is null returning *",
            (a.answer, a.result, a.checked_by, a.correct_answer, a.reason, turn_id),
        )

    # AI calls ----------------------------------------------------------

    async def insert_ai_call(self, record: AICallRecord) -> None:
        values = asdict(record)
        query = sql.SQL("insert into ai_calls ({}) values ({})").format(
            sql.SQL(", ").join(map(sql.Identifier, values)),
            sql.SQL(", ").join(map(sql.Placeholder, values)),
        )
        async with self.pool.connection() as conn:
            await conn.execute(query, values)

    async def ai_calls_for(self, learner_id: UUID) -> list[dict]:
        async with self.pool.connection() as conn:
            cur = conn.cursor(row_factory=dict_row)
            await cur.execute("select * from ai_calls where learner_id = %s order by id", (learner_id,))
            return await cur.fetchall()

    async def failed_question_calls(self, learner_id: UUID, start: datetime) -> int:
        """The question calls of the learner since start that gave no question (DESIGN-M4c §2.5)."""
        row = await self._one(
            "select count(*) from ai_calls where learner_id = %s and kind = 'question' and created_at >= %s"
            " and outcome <> 'ok'",
            (learner_id, start),
        )
        return row[0] if row else 0

    async def tokens_since(self, start: datetime, median_from: datetime) -> list[tuple[str, int, int]]:
        """The model, input tokens, and output tokens of the AI calls since start, for each model (_TOKENS_SINCE)."""
        async with self.pool.connection() as conn:
            cur = await conn.execute(_TOKENS_SINCE, {"start": start, "median_from": median_from})
            return await cur.fetchall()

    # Helpers -----------------------------------------------------------

    async def _turn(self, where: LiteralString, params: tuple) -> Turn | None:
        turns = await self._turns(where, params)
        return turns[0] if turns else None

    async def _turns(self, where: LiteralString, params: tuple) -> list[Turn]:
        async with self.pool.connection() as conn:
            cur = conn.cursor(row_factory=class_row(Turn))
            await cur.execute(f"select * from turns {where}", params)  # noqa: S608 - where is a LiteralString
            return await cur.fetchall()

    async def _turn_returning(self, query: LiteralString, params: tuple) -> Turn | None:
        async with self.pool.connection() as conn:
            cur = conn.cursor(row_factory=class_row(Turn))
            await cur.execute(query, params)
            return await cur.fetchone()

    async def _one(self, query: LiteralString, params: tuple):
        async with self.pool.connection() as conn:
            return await (await conn.execute(query, params)).fetchone()


async def _apply(conn: AsyncConnection, path: Path) -> None:
    async with conn.transaction():
        await conn.execute(path.read_bytes())  # bytes: psycopg accepts only constant str queries
        await conn.execute("insert into schema_migrations (name) values (%s)", (path.name,))


_OPEN_TURN = "where learner_id = %s and answered_at is null"  # at most one (turns_one_open)

_NEXT_SEQ = "select coalesce(max(seq), 0) + 1 from turns where learner_id = %s"

_INSERT_TURN = f"""
insert into turns (learner_id, seq, source, origin_turn_id, theme, prompt, meaning_en, accepted_answers)
values (%s, ({_NEXT_SEQ}), %s, %s, %s, %s, %s, %s)
returning *
"""  # noqa: S608 - _NEXT_SEQ is a LiteralString constant

# One row for each question whose most recent checked answer is wrong. An unchecked answer has no result,
# so it does not open or close a mistake question (SPEC §6.2).
_OPEN_MISTAKES = """
select question_id, last_seq, last_wrong_seq
from (
    select coalesce(origin_turn_id, id) as question_id,
           max(seq) as last_seq,
           max(seq) filter (where result = 'wrong') as last_wrong_seq,
           (array_agg(result order by seq desc) filter (where result is not null))[1] as last_result
    from turns
    where learner_id = %s
    group by coalesce(origin_turn_id, id)
) q
where last_result = 'wrong'
order by question_id
"""


# The token counts of each model since start. A row with incomplete counts (#87) uses the larger of its own counts
# and the median counts of the successful calls with the same kind and model.
_TOKENS_SINCE = """
with medians as (
    select kind, model,
           percentile_cont(0.5) within group (order by input_tokens) as input_tokens,
           percentile_cont(0.5) within group (order by output_tokens) as output_tokens
    from ai_calls
    where outcome in ('ok', 'ok_repeated_topic') and usage_complete and created_at >= %(median_from)s
    group by kind, model
)
select c.model,
       sum(case when c.usage_complete then c.input_tokens
                else greatest(c.input_tokens, coalesce(m.input_tokens, 0)) end)::bigint,
       sum(case when c.usage_complete then c.output_tokens
                else greatest(c.output_tokens, coalesce(m.output_tokens, 0)) end)::bigint
from ai_calls c left join medians m using (kind, model)
where c.created_at >= %(start)s
group by c.model
"""
