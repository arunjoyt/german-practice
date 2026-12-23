"""The module interface (design §13). The web server, the CLI, and the evals use only these methods."""

from typing import Protocol
from uuid import UUID

from german_practice.db import Answer, Database
from german_practice.limits import Limits, NoLimits
from german_practice.llm import AICallFailed, QuestionOutput
from german_practice.match import clean_input, find_match, spelling_reason
from german_practice.mistakes import next_mistake
from german_practice.schemas import CheckResult, Feedback, HistoryTurn, QuestionCard
from german_practice.turns import Draft, Turn

MAX_ANSWER = 300
MAX_HISTORY = 50
HISTORY_PAGE = 20  # answered turns on the chat page at start, and in each older page
RECENT_TURNS = 20  # the turns whose sentences the question call gets (SPEC §7.1)


class NotFound(LookupError):
    """No such learner or turn, or the turn belongs to a different learner."""


class LearnerNotFound(NotFound):
    """No such learner."""


class Rejected(ValueError):
    """The request is not allowed, for example an empty answer."""


class TutorUnavailable(RuntimeError):
    """The tutor gave no question: the call was late, failed, or gave a question that is not valid.

    Nothing is saved, so the learner can tap "Try again" (SPEC §7.1). The app does not ask again by itself.
    """


class TutorProtocol(Protocol):
    """The AI calls that Practice uses. Each method raises AICallFailed when its call fails.

    tutor.Tutor is the real tutor. Tests can give a plain stub.
    """

    async def check(self, turn: Turn, answer: str) -> CheckResult: ...

    async def question(self, learner_id: UUID, recent: list[str]) -> QuestionOutput: ...


class Practice:
    def __init__(
        self,
        db: Database,
        tutor: TutorProtocol,
        limits: Limits | NoLimits = NoLimits(),  # noqa: B008 - NoLimits has no state
    ):
        self.db = db
        self.tutor = tutor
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
        """The open card, a mistake question that is due, or a new question from the tutor (DESIGN-M4c §2.2).

        At a daily limit, raise LimitReached: also for an open turn, which the learner cannot answer then.
        When the tutor gives no question, raise TutorUnavailable. "Try again" calls this method again.
        """
        await self.limits.check(learner_id)
        if turn := await self.db.open_turn(learner_id):
            return _card(turn)
        draft, call_id = await self._new_question(learner_id)
        return _card(await self.db.insert_turn(learner_id, draft, call_id))

    async def submit_answer(self, learner_id: UUID, turn_id: int, answer: str) -> Feedback:
        turn = await self._turn(learner_id, turn_id)
        if turn.is_open:
            await self.limits.check(learner_id)
            answer = _valid_answer(clean_input(answer))
            await self.db.save_answer(turn.id, await self._judge(turn, answer))
        # A repeated send, or a send that a different request saved first, gets the saved feedback.
        return await self._feedback(turn)

    async def give_up(self, learner_id: UUID, turn_id: int) -> Feedback:
        turn = await self._turn(learner_id, turn_id)
        if turn.is_open:
            await self.limits.check(learner_id)
            await self.db.save_answer(turn.id, Answer(None, "wrong", "gave_up", turn.accepted_answers[0], None))
        return await self._feedback(turn)

    async def get_history(
        self, learner_id: UUID, before_seq: int | None = None, limit: int = HISTORY_PAGE
    ) -> list[HistoryTurn]:
        """The answered turns before before_seq, oldest first (SPEC §8). No AI call.

        Without before_seq, the newest answered turns. Never the open turn: open_app returns it.
        """
        rows = await self.db.answered_turns(learner_id, before_seq, max(1, min(limit, MAX_HISTORY)))
        return [_history_turn(t) for t in reversed(rows)]

    async def _feedback(self, turn: Turn) -> Feedback:
        """The saved feedback of an answered turn."""
        answered = await self.db.answered_turn(turn.learner_id, turn.seq)
        assert answered is not None, "feedback needs an answered turn"
        return feedback(answered)

    async def _new_question(self, learner_id: UUID) -> tuple[Draft, UUID | None]:
        next_seq, mistakes = await self.db.open_mistakes(learner_id)
        if next_seq == 1 and not await self.db.learner_exists(learner_id):
            raise LearnerNotFound("learner")
        if (question_id := next_mistake(mistakes, next_seq)) is not None:
            first = await self.db.get_turn(learner_id, question_id)
            assert first is not None, "a mistake question has its first turn"
            return Draft.mistake(first), None  # no AI call (SPEC §6.2)
        recent = [t.sentence for t in await self.db.last_turns(learner_id, RECENT_TURNS)]
        try:
            out = await self.tutor.question(learner_id, recent)
        except AICallFailed as e:
            raise TutorUnavailable("the tutor gave no question") from e
        return Draft(question=out.question, source="tutor"), out.call_id

    async def _judge(self, turn: Turn, answer: str) -> Answer:
        result, accepted = find_match(answer, turn.accepted_answers)
        if result == "exact":
            return Answer(answer, "correct", "exact", accepted, None)
        if result == "spelling" and accepted is not None:  # wrong, with no tutor check (SPEC §6.4)
            return Answer(answer, "wrong", "spelling", accepted, spelling_reason(answer, accepted))
        try:
            check = await self.tutor.check(turn, answer)
        except AICallFailed:
            return Answer(answer, None, "none", turn.accepted_answers[0], None)
        if check.correct:  # the learner's text is the correct answer: the tutor does not write it back
            return Answer(answer, "correct", "tutor", answer, None)
        return Answer(answer, "wrong", "tutor", check.correct_answer, check.reason)

    async def _turn(self, learner_id: UUID, turn_id: int) -> Turn:
        turn = await self.db.get_turn(learner_id, turn_id)
        if turn is None:
            raise NotFound("turn")
        return turn


def feedback(turn: Turn) -> Feedback:
    """The feedback of an answered turn. The same for a new answer, a repeated send, and the history."""
    assert turn.checked_by is not None, "feedback needs an answered turn"
    return Feedback(
        answer=turn.answer,
        result=turn.result,
        checked_by=turn.checked_by,
        correct_answer=_shown_answer(turn),
        reason=turn.reason or None,
    )


def _history_turn(turn: Turn) -> HistoryTurn:
    return HistoryTurn(question=_card(turn), answer=turn.answer, feedback=feedback(turn))


def _shown_answer(turn: Turn) -> str | None:
    if turn.result != "correct":
        return turn.correct_answer
    if turn.checked_by == "exact_spelling":  # an old turn: it shows the spelling it was given
        return turn.correct_answer
    return None


def _valid_answer(answer: str) -> str:
    if not answer.strip():
        raise Rejected("the answer is empty")
    if len(answer) > MAX_ANSWER:
        raise Rejected(f"the answer is longer than {MAX_ANSWER} characters")
    return answer


def _card(turn: Turn) -> QuestionCard:
    return QuestionCard(turn_id=turn.id, seq=turn.seq, prompt=turn.prompt, meaning_en=turn.meaning_en)
