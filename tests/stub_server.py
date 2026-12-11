"""The chat page with a stub tutor and the test database: check the page in a browser with no AI calls.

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
from german_practice.llm import QuestionOutput
from german_practice.schemas import CheckResult, WhyResult
from german_practice.starter import StarterBank
from german_practice.web.server import HOST, build_app
from tests.conftest import TEST_DB, question
from tests.fakes import stub_practice

# A short wait, so that the page shows its "waiting" state as with a real AI call.
DELAY = 0.5
QUESTIONS = [
    {"prompt": "Wir ___ nach Köln geflogen.", "accepted_answers": ["sind"], "meaning_en": "We flew to Cologne."},
    {"prompt": "Er ___ nach Hause.", "accepted_answers": ["fährt"], "meaning_en": "He drives home."},
    {"prompt": "Ich ___ müde.", "accepted_answers": ["bin"], "meaning_en": "I am tired."},
]


class LoopTutor:
    """A tutor that never runs out: the questions repeat, and each answer that is not exact is wrong."""

    def __init__(self):
        self._questions = itertools.cycle(QUESTIONS)

    async def check(self, turn, answer: str) -> CheckResult:
        await asyncio.sleep(DELAY)
        return CheckResult(correct=False, correct_answer=turn.accepted_answers[0], reason="Stub reason.")

    async def why(self, turn) -> WhyResult:
        await asyncio.sleep(DELAY)
        return WhyResult(reason="Stub explanation.", example="Ich bin hier.")

    async def question(self, learner_id: UUID) -> QuestionOutput:
        await asyncio.sleep(DELAY)
        return QuestionOutput(question=question(**next(self._questions)), call_id=uuid4())


def stub_lifespan(tutor, learner_id: UUID | None = None):
    """The test database and a Practice with the given tutor. Without learner_id, a new learner at each start."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = Database(TEST_DB)
        await db.open()
        try:
            await db.migrate(Settings.migrations_dir)
            app.state.practice = stub_practice(db, StarterBank.load(Settings.starter_path), tutor)
            app.state.learner_id = learner_id or await db.create_learner()
            yield
        finally:
            await db.close()

    return lifespan


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the chat page with a stub tutor.")
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()
    uvicorn.run(build_app(stub_lifespan(LoopTutor())), host=HOST, port=args.port)


if __name__ == "__main__":
    main()
