"""The module interface (design §13). M3 and M2 use only these methods."""

from typing import Protocol
from uuid import UUID

from german_practice.db import Answer, AnsweredTurn, Database
from german_practice.limits import Limits, NoLimits
from german_practice.llm import AICallFailed, QuestionOutput
from german_practice.match import clean_input, find_match, match
from german_practice.safe import SafePicker, starter_draft
from german_practice.schemas import CheckResult, Feedback, HistoryTurn, QuestionCard, WhyResult
from german_practice.starter import StarterBank
from german_practice.turns import Draft, Turn

MAX_ANSWER = 300
MAX_FREE_WRITE = 1000
MAX_HISTORY = 50
HISTORY_PAGE = 20  # answered turns on the chat page at start, and in each older page
MILESTONE_EVERY = 10


class NotFound(LookupError):
    """No such learner or turn, or the turn belongs to a different learner."""


class LearnerNotFound(NotFound):
    """No such learner."""


class Rejected(ValueError):
    """The request is not allowed, for example "why?" after a correct answer."""


class TutorUnavailable(RuntimeError):
    """The tutor could not answer now. Nothing is saved, so the learner can ask again."""


class TutorProtocol(Protocol):
    """The AI calls that Practice uses. Each method raises AICallFailed when its call fails.

    tutor.Tutor is the real tutor. Tests can give a plain stub.
    """

    async def check(self, turn: Turn, answer: str) -> CheckResult: ...

    async def why(self, turn: Turn) -> WhyResult: ...

    async def question(self, learner_id: UUID) -> QuestionOutput: ...


class Practice:
    def __init__(
        self,
        db: Database,
        starters: StarterBank,
        tutor: TutorProtocol,
        safe: SafePicker,
        limits: Limits | NoLimits = NoLimits(),  # noqa: B008 - NoLimits has no state
    ):
        self.db = db
        self.starters = starters
        self.tutor = tutor
        self.safe = safe
        self.limits = limits  # NoLimits for the CLI and the evals (DESIGN-M4b §2.3)

    async def create_learner(self, learner_id: UUID | None = None) -> UUID:
        """Make a learner. With a learner_id that exists already, nothing changes."""
        return await self.db.create_learner(learner_id)

    async def google_learner(self, google_sub: str) -> UUID:
        """The learner of a Google account. The first sign-in makes the learner (DESIGN-M4 §2.2)."""
        return await self.db.google_learner(google_sub)

    async def learner_exists(self, learner_id: UUID) -> bool:
        return await self.db.learner_exists(learner_id)

    async def database_ok(self) -> bool:
        """True if the database answers. The health check route uses it (DESIGN-M4b §2.1)."""
        return await self.db.ping()

    async def open_app(self, learner_id: UUID) -> QuestionCard:
        return await self.next_question(learner_id)

    async def next_question(self, learner_id: UUID) -> QuestionCard:
        """At a daily limit, raise LimitReached: also for an open turn, which the learner cannot answer then."""
        await self.limits.check(learner_id)
        if turn := await self.db.open_turn(learner_id):
            return _card(turn)
        draft, call_ids = await self._new_question(learner_id)
        return _card(await self.db.insert_turn(learner_id, draft, call_ids))

    async def submit_answer(self, learner_id: UUID, turn_id: int, answer: str) -> Feedback:
        turn = await self._turn(learner_id, turn_id)
        if turn.is_open:
            await self.limits.check(learner_id)
            answer = _valid_answer(clean_input(answer), turn)
            await self.db.save_answer(turn.id, await self._judge(turn, answer))
        # A repeated send, or a send that a different request saved first, gets the saved feedback.
        return await self._feedback(turn)

    async def give_up(self, learner_id: UUID, turn_id: int) -> Feedback:
        turn = await self._turn(learner_id, turn_id)
        if turn.is_open:
            await self.limits.check(learner_id)
            await self.db.save_answer(turn.id, Answer(None, "wrong", "gave_up", _first_accepted(turn), None))
        return await self._feedback(turn)

    async def ask_why(self, learner_id: UUID, turn_id: int) -> WhyResult:
        turn = await self._turn(learner_id, turn_id)
        if not _can_ask_why(turn):
            raise Rejected("why? is only for a wrong answer with a correct answer")
        if saved := _saved_why(turn):
            return saved
        await self.limits.check_why(turn.id)
        try:
            why = await self.tutor.why(turn)
        except AICallFailed as e:
            raise TutorUnavailable("the tutor could not answer why") from e
        await self.db.save_why(turn.id, why.reason, why.example)
        return why

    async def get_history(
        self, learner_id: UUID, before_seq: int | None = None, limit: int = HISTORY_PAGE
    ) -> list[HistoryTurn]:
        """The answered turns before before_seq, oldest first (SPEC §8). No AI call.

        Without before_seq, the newest answered turns. Never the open turn: open_app returns it.
        """
        rows = await self.db.answered_turns(learner_id, before_seq, max(1, min(limit, MAX_HISTORY)))
        return [_history_turn(a) for a in reversed(rows)]

    async def _feedback(self, turn: Turn) -> Feedback:
        """The saved feedback of an answered turn, with its milestone."""
        answered = await self.db.answered_turn(turn.learner_id, turn.seq)
        assert answered is not None, "feedback needs an answered turn"
        return feedback(answered)

    async def _new_question(self, learner_id: UUID) -> tuple[Draft, list[UUID]]:
        if not await self.db.has_turns(learner_id):
            if not await self.db.learner_exists(learner_id):
                raise LearnerNotFound("learner")
            return starter_draft(self.starters.random_first()), []
        try:
            out = await self.tutor.question(learner_id)
            return Draft(question=out.question, source="tutor"), out.call_ids
        except AICallFailed as e:
            return await self.safe.pick(learner_id), e.call_ids

    async def _judge(self, turn: Turn, answer: str) -> Answer:
        if turn.type != "free_write":
            result, accepted = find_match(answer, turn.accepted_answers, turn.type)
            if result != "no_match":
                return Answer(answer, "correct", result, accepted, None)
        try:
            check = await self.tutor.check(turn, answer)
        except AICallFailed:
            return Answer(answer, None, "none", _first_accepted(turn), None)
        result = "correct" if check.correct else "wrong"
        return Answer(answer, result, "tutor", check.correct_answer, None if check.correct else check.reason)

    async def _turn(self, learner_id: UUID, turn_id: int) -> Turn:
        turn = await self.db.get_turn(learner_id, turn_id)
        if turn is None:
            raise NotFound("turn")
        return turn


def feedback(answered: AnsweredTurn) -> Feedback:
    """The feedback of an answered turn. The same for a new answer, a repeated send, and the history."""
    turn = answered.turn
    assert turn.checked_by is not None, "feedback needs an answered turn"
    return Feedback(
        turn_id=turn.id,
        answer=turn.answer,
        result=turn.result,
        checked_by=turn.checked_by,
        correct_answer=_shown_answer(turn),
        reason=turn.reason or None,
        can_ask_why=_can_ask_why(turn),
        milestone=_milestone(answered),
    )


def _milestone(answered: AnsweredTurn) -> tuple[int, int] | None:
    """(correct, 10) after every 10 answers (SPEC §6.2, item 7). An unchecked answer is not correct."""
    if answered.number % MILESTONE_EVERY:
        return None
    return (answered.correct_in_last_10, MILESTONE_EVERY)


def _history_turn(answered: AnsweredTurn) -> HistoryTurn:
    turn = answered.turn
    return HistoryTurn(question=_card(turn), answer=turn.answer, feedback=feedback(answered), why=_saved_why(turn))


def _saved_why(turn: Turn) -> WhyResult | None:
    if turn.why_text is None:
        return None
    return WhyResult(reason=turn.why_text, example=turn.why_example or "")


def _shown_answer(turn: Turn) -> str | None:
    if turn.result != "correct":
        return turn.correct_answer
    if turn.checked_by == "exact_spelling":
        return turn.correct_answer
    if turn.checked_by == "tutor" and turn.answer and turn.correct_answer:
        # The code, not the tutor, decides if a spelling shows (§4.1.1).
        if match(turn.answer, [turn.correct_answer], turn.type) == "exact_spelling":
            return turn.correct_answer
    return None


def _can_ask_why(turn: Turn) -> bool:
    return turn.result == "wrong" and turn.checked_by in ("tutor", "gave_up") and bool(turn.correct_answer)


def _valid_answer(answer: str, turn: Turn) -> str:
    limit = MAX_FREE_WRITE if turn.type == "free_write" else MAX_ANSWER
    if not answer.strip():
        raise Rejected("the answer is empty")
    if len(answer) > limit:
        raise Rejected(f"the answer is longer than {limit} characters")
    return answer


def _first_accepted(turn: Turn) -> str | None:
    return turn.accepted_answers[0] if turn.accepted_answers else None


def _card(turn: Turn) -> QuestionCard:
    return QuestionCard(
        turn_id=turn.id,
        seq=turn.seq,
        type=turn.type,
        difficulty=turn.difficulty,
        prompt=turn.prompt,
        meaning_en=turn.meaning_en,
    )
