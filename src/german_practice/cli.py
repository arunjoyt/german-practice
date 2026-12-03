"""Play turns in the terminal and see the speed of each AI call (design §1, §16)."""

import argparse
import asyncio
import logging
import statistics
import sys
import time
from contextlib import asynccontextmanager
from uuid import UUID

from german_practice.config import Settings
from german_practice.db import Database
from german_practice.llm import LLM, AICallFailed
from german_practice.practice import Practice, Rejected
from german_practice.prompts import Prompts
from german_practice.schemas import Feedback, QuestionCard
from german_practice.starter import StarterBank
from german_practice.tutor import Tutor

HELP = "Type your answer. Commands: ?  = I don't know,  why = longer reason,  q = quit"
ERROR_WIDTH = 200


@asynccontextmanager
async def open_practice(settings: Settings):
    """Load and check everything at start. A bad starter file or prompt stops the app."""
    starters = StarterBank.load(settings.starter_path)
    prompts = Prompts.load(settings.prompts_dir)
    db = Database(settings.database_url)
    await db.open()
    try:
        await db.migrate(settings.migrations_dir)
        llm = LLM.from_settings(settings, prompts, db.insert_ai_call)
        yield Practice(db, starters, Tutor(db, llm)), db
    finally:
        await db.close()


class Session:
    def __init__(self, practice: Practice, db: Database, learner_id: UUID):
        self.practice = practice
        self.db = db
        self.learner_id = learner_id
        self.seen_calls = 0
        self.latency: dict[str, list[int]] = {"check": [], "question": [], "why": []}
        self.to_next_card: list[float] = []

    async def run(self) -> None:
        print(HELP)
        card = await self._timed_card(self.practice.open_app)
        while True:
            line = (await asyncio.to_thread(input, "> ")).strip()
            if line == "q":
                break
            start = time.monotonic()
            if (fb := await self._answer(card, line)) is None:
                continue
            answer_time = time.monotonic() - start
            _show_feedback(fb)
            await self._why_prompt(fb)
            card = await self._timed_card(self.practice.next_question, answer_time)
        self._summary()

    async def _answer(self, card: QuestionCard, line: str) -> Feedback | None:
        try:
            if line == "?":
                return await self.practice.give_up(self.learner_id, card.turn_id)
            return await self.practice.submit_answer(self.learner_id, card.turn_id, line)
        except Rejected as e:
            print(f"  ({e})")
            return None
        finally:
            await self._show_calls()

    async def _why_prompt(self, fb: Feedback) -> None:
        if not fb.can_ask_why:
            return
        line = (await asyncio.to_thread(input, "  [why? type 'why', or press Enter] ")).strip()
        if line != "why":
            return
        try:
            why = await self.practice.ask_why(self.learner_id, fb.turn_id)
            print(f"  {why.reason}\n  Example: {why.example}")
        except AICallFailed:
            print("  (The tutor could not answer now. Try again later.)")
        await self._show_calls()

    async def _timed_card(self, get_card, answer_time: float | None = None) -> QuestionCard:
        """answer_time: the time of the answer step. The time at the "why?" prompt is not counted."""
        start = time.monotonic()
        card = await get_card(self.learner_id)
        await self._show_calls()
        if answer_time is not None:
            self.to_next_card.append(answer_time + time.monotonic() - start)
            print(f"  [answer to next card: {self.to_next_card[-1]:.2f}s]")
        _show_card(card)
        return card

    async def _show_calls(self) -> None:
        rows = await self.db.ai_calls_for(self.learner_id)
        for row in rows[self.seen_calls :]:
            self.latency[row["kind"]].append(row["latency_ms"])
            print(
                f"  [{row['kind']}: {row['latency_ms']} ms, {row['outcome']}, "
                f"tokens {row['input_tokens']}/{row['output_tokens']}, tools {row['tool_calls']}]"
            )
        self.seen_calls = len(rows)

    def _summary(self) -> None:
        print("\nMedians:")
        for kind, values in self.latency.items():
            if values:
                print(f"  {kind}: {statistics.median(values):.0f} ms ({len(values)} calls)")
        if self.to_next_card:
            print(f"  answer to next card: {statistics.median(self.to_next_card):.2f}s")


def _show_card(card: QuestionCard) -> None:
    label = card.type.replace("_", " ")
    print(f"\n#{card.seq} [{label} · {card.difficulty}]\n  {card.prompt}")
    if card.meaning_en:
        print(f"  ({card.meaning_en})")


def _show_feedback(fb: Feedback) -> None:
    if fb.result == "correct":
        print("  ✅ Correct!" + (f" Spelling: {fb.correct_answer}" if fb.correct_answer else ""))
    elif fb.result == "wrong":
        print(f"  ❌ Correct answer: {fb.correct_answer}" if fb.correct_answer else "  ❌")
    else:
        print("  The tutor could not check your answer.")
        if fb.correct_answer:
            print(f"  One correct answer: {fb.correct_answer}")
    if fb.reason:
        print(f"  {fb.reason}")


async def main(settings: Settings, learner: UUID | None) -> None:
    async with open_practice(settings) as (practice, db):
        if learner is None:
            learner = await db.create_learner()
            print(f"New learner: {learner}  (use --learner {learner} to continue later)")
        elif not await db.learner_exists(learner):
            await db.create_learner(learner)
        await Session(practice, db, learner).run()


def run() -> None:
    parser = argparse.ArgumentParser(description="Practice German in the terminal.")
    parser.add_argument("--learner", type=UUID, help="continue with this learner ID")
    args = parser.parse_args()
    settings = Settings.from_env()
    if missing := settings.missing_keys():
        # Without a key, every AI call fails and the app only shows safe questions.
        raise SystemExit(f"Not set: {', '.join(missing)}. See .env.example.")
    _show_failed_calls()
    try:
        asyncio.run(main(settings, args.learner))
    except (KeyboardInterrupt, EOFError):
        print()


def _show_failed_calls() -> None:
    """Print the cause of each failed AI call, from the warning that llm.py logs."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_ShortFormatter("  [%(message)s]"))
    logger = logging.getLogger("german_practice.llm")
    logger.addHandler(handler)
    logger.propagate = False


class _ShortFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        return text if len(text) <= ERROR_WIDTH else text[: ERROR_WIDTH - 2] + "…]"


if __name__ == "__main__":
    run()
