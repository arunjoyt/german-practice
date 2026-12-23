"""The chat page with a stub tutor, a stub Google, and the test database: check the page with no AI calls.

"Continue with Google" signs in at once, with no call to Google.

Start it with `uv run python -m tests.stub_server`. See docs/RUNBOOK.md.
"""

import argparse
import asyncio
import itertools
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import uvicorn
from fastapi import FastAPI

from german_practice.config import Settings
from german_practice.db import Database
from german_practice.limits import Limits
from german_practice.llm import AICallFailed, QuestionOutput
from german_practice.prices import Prices
from german_practice.schemas import CheckResult
from german_practice.web.server import HOST, build_app
from tests.conftest import RETENTION_DAYS, SESSION_KEY, TEST_DB, question
from tests.fake_google import FakeGoogle
from tests.fakes import stub_practice

# A short wait, so that the page shows its "waiting" state as with a real AI call.
DELAY = 0.5
QUESTIONS = [
    {"prompt": "Wir ___ nach Köln geflogen.", "accepted_answers": ["sind"], "meaning_en": "We flew to Cologne."},
    {"prompt": "Er ___ nach Hause.", "accepted_answers": ["fährt"], "meaning_en": "He drives home."},
    {"prompt": "Ich ___ müde.", "accepted_answers": ["bin"], "meaning_en": "I am tired."},
]


class LoopTutor:
    """A tutor that never runs out: the questions repeat, and each answer that is not exact is wrong.

    With fail_every, each n-th question call fails, so the page shows "Try again" (DESIGN-M4c §2.4).
    """

    def __init__(self, fail_every: int | None = None):
        self._questions = itertools.cycle(QUESTIONS)
        self._calls = itertools.count(1)
        self.fail_every = fail_every

    async def check(self, turn, answer: str) -> CheckResult:
        await asyncio.sleep(DELAY)
        return CheckResult(correct=False, correct_answer=turn.accepted_answers[0], reason="Stub reason.")

    async def question(self, learner_id: UUID, recent: list[str]) -> QuestionOutput:
        await asyncio.sleep(DELAY)
        if self.fail_every and next(self._calls) % self.fail_every == 0:
            raise AICallFailed("timeout", "stub failure")
        return QuestionOutput(question=question(**next(self._questions)), call_id=uuid4())


def stub_app(tutor, base_url: str, account: str | None = None, limits: tuple[int, float] | None = None) -> FastAPI:
    """The app with the test database, the given tutor, and a fake Google whose Google page is on this server.

    Without an account, each start has a new account, so the first sign-in after a start makes a new learner.
    With limits (questions, US dollars), Practice checks the daily limits (DESIGN-M4b §2.3).
    """
    google = FakeGoogle(account or f"stub-{uuid4()}", authorize_url=f"{base_url}/fake-google/authorize")
    app = build_app(SESSION_KEY, stub_lifespan(tutor, google, limits), trace_retention_days=RETENTION_DAYS)
    app.add_api_route("/fake-google/authorize", google.authorize_page)
    return app


def stub_lifespan(tutor, google: FakeGoogle, limits: tuple[int, float] | None = None):
    """The test database, a Practice with the given tutor, and the fake Google."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = Database(TEST_DB)
        await db.open()
        try:
            await db.migrate(Settings.migrations_dir)
            daily = Limits(db, *limits, Prices.load()) if limits else None
            app.state.practice = stub_practice(db, tutor, daily)
            app.state.google = google.client()
            yield
        finally:
            await db.close()

    return lifespan


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the chat page with a stub tutor.")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--question-limit", type=int, help="the daily question limit of each learner")
    parser.add_argument("--cost-limit", type=float, default=1.0, help="the daily cost limit in US dollars")
    parser.add_argument("--fail-every", type=int, help="each n-th question call fails, to show 'Try again'")
    args = parser.parse_args()
    limits = (args.question_limit, args.cost_limit) if args.question_limit else None
    tutor = LoopTutor(args.fail_every)
    uvicorn.run(stub_app(tutor, f"http://{HOST}:{args.port}", limits=limits), host=HOST, port=args.port)


if __name__ == "__main__":
    main()
