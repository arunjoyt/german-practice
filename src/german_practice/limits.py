"""The daily question limit and the daily cost limit (SPEC §9, DESIGN-M4b §2.3).

A day starts at 00:00 UTC for both limits. Two requests at the same time can go a little over a limit:
the spending limit of the AI provider account is the hard stop (DESIGN-M4b §5).
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from german_practice.config import Settings
from german_practice.db import Database
from german_practice.prices import Prices

WHY_ATTEMPTS = 3  # "why?" calls of one turn, so that a failed call cannot repeat with no end
MEDIAN_DAYS = 7  # the days of AI calls that give the median token counts for an incomplete row


class LimitReached(Exception):
    """Practice stops until `until`: the learner answered `questions` questions today, or the cost limit is reached."""

    def __init__(self, kind: Literal["questions", "cost"], until: datetime, questions: int = 0):
        super().__init__(f"daily {kind} limit reached")
        self.kind = kind
        self.until = until
        self.questions = questions


class WhyLimitReached(Exception):
    """The turn had WHY_ATTEMPTS "why?" calls."""


class Limits:
    def __init__(
        self,
        db: Database,
        questions: int,
        cost_usd: float,
        prices: Prices,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self.db = db
        self.questions = questions
        self.cost_usd = cost_usd
        self.prices = prices
        self.clock = clock

    @classmethod
    def from_settings(cls, settings: Settings, db: Database) -> "Limits":
        """Stop the app if a limit is not set, or if a model in use has no price."""
        prices = settings.require_limits()
        assert settings.daily_question_limit and settings.daily_cost_limit_usd  # require_limits checked them
        return cls(db, settings.daily_question_limit, settings.daily_cost_limit_usd, prices)

    async def check(self, learner_id: UUID) -> None:
        """Before an answer, "I don't know", and the next question."""
        await self.check_questions(learner_id)
        await self.check_cost()

    async def check_why(self, turn_id: int) -> None:
        """Before a "why?" call. No question limit: "why?" is part of a question that the learner has."""
        await self.check_cost()
        if await self.db.why_calls(turn_id) >= WHY_ATTEMPTS:
            raise WhyLimitReached

    async def check_questions(self, learner_id: UUID) -> None:
        start = self._day_start()
        if await self.db.answered_since(learner_id, start) >= self.questions:
            raise LimitReached("questions", start + timedelta(days=1), self.questions)

    async def check_cost(self) -> None:
        start = self._day_start()
        if await self.cost_since(start) >= self.cost_usd:
            raise LimitReached("cost", start + timedelta(days=1))

    async def cost_since(self, start: datetime) -> float:
        """The AI cost of all learners since start. A model with no price costs the highest price of the file."""
        rows = await self.db.tokens_since(start, start - timedelta(days=MEDIAN_DAYS))
        total = 0.0
        for model, input_tokens, output_tokens in rows:
            call = {"model": model, "input_tokens": input_tokens, "output_tokens": output_tokens}
            cost = self.prices.cost(call)
            total += self.prices.highest_cost(call) if cost is None else cost
        return total

    def _day_start(self) -> datetime:
        return self.clock().astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


class NoLimits:
    """No daily limits, for the CLI and the evals. Only the web server uses Limits (DESIGN-M4b §2.3)."""

    async def check(self, learner_id: UUID) -> None:
        pass

    async def check_why(self, turn_id: int) -> None:
        pass
