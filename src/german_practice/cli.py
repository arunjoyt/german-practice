"""Play turns in the terminal and see the speed of each AI call (design §1, §16)."""

import argparse
import asyncio
import logging
import statistics
import sys
import time
from uuid import UUID

from german_practice.app import open_practice
from german_practice.config import Settings
from german_practice.practice import Practice, Rejected, TutorUnavailable
from german_practice.records import Records
from german_practice.schemas import Feedback, QuestionCard

HELP = "Type your answer. Commands: ?  = I don't know,  q = quit"
ERROR_WIDTH = 200


class Session:
    def __init__(self, practice: Practice, records: Records, learner_id: UUID):
        self.practice = practice
        self.records = records
        self.learner_id = learner_id
        self.seen_calls = 0
        self.latency: dict[str, list[int]] = {"check": [], "question": []}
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

    async def _timed_card(self, get_card, answer_time: float | None = None) -> QuestionCard:
        """answer_time: the time of the answer step. The time at the "Try again" prompt is not counted."""
        start = time.monotonic()
        while True:
            try:
                card = await get_card(self.learner_id)
                break
            except TutorUnavailable:
                await self._show_calls()
                await asyncio.to_thread(input, "  The tutor could not write a question. Press Enter to try again. ")
                start = time.monotonic()
        await self._show_calls()
        if answer_time is not None:
            self.to_next_card.append(answer_time + time.monotonic() - start)
            print(f"  [answer to next card: {self.to_next_card[-1]:.2f}s]")
        _show_card(card)
        return card

    async def _show_calls(self) -> None:
        rows = await self.records.ai_calls(self.learner_id)
        for row in rows[self.seen_calls :]:
            self.latency.setdefault(row["kind"], []).append(row["latency_ms"])
            print(
                f"  [{row['kind']}: {row['latency_ms']} ms, {row['outcome']}, "
                f"tokens {row['input_tokens']}/{row['output_tokens']}]"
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
    print(f"\n#{card.seq}\n  {card.prompt}\n  ({card.meaning_en})")


def _show_feedback(fb: Feedback) -> None:
    """The same words as the chat page (SPEC §6.5, issue #81)."""
    if fb.result == "correct":
        print("  ✅ Correct!" + (f" Spelling: {fb.correct_answer}" if fb.correct_answer else ""))
    elif fb.checked_by == "gave_up":
        print(f"  Correct answer: {fb.correct_answer}")
    elif fb.result == "wrong":
        print(f"  ❌ Correct answer: {fb.correct_answer}" if fb.correct_answer else "  ❌")
    else:
        print("  The tutor could not check your answer. It does not count as correct or wrong.")
        if fb.correct_answer:
            print(f"  Correct answer: {fb.correct_answer}")
    if fb.reason:
        print(f"  {fb.reason}")


async def main(settings: Settings, learner: UUID | None) -> None:
    async with open_practice(settings) as app:
        if learner is None:
            learner = await app.practice.create_learner()
            print(f"New learner: {learner}  (use --learner {learner} to continue later)")
        else:
            await app.practice.create_learner(learner)
        await Session(app.practice, app.records, learner).run()


def run() -> None:
    parser = argparse.ArgumentParser(description="Practice German in the terminal.")
    parser.add_argument("--learner", type=UUID, help="continue with this learner ID")
    args = parser.parse_args()
    settings = Settings.from_env()
    settings.require_keys()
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
