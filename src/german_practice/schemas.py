"""Pydantic schemas: AI call outputs (design §10) and the module interface (§13)."""

from typing import Literal

from pydantic import BaseModel, Field

QuestionType = Literal["fill_gap", "translate", "free_write"]
Level = Literal["A1", "A2", "B1", "B2"]
Result = Literal["correct", "wrong"]
CheckedBy = Literal["exact", "exact_spelling", "tutor", "code", "none", "gave_up"]
MatchResult = Literal["exact", "exact_spelling", "no_match"]


class Question(BaseModel):
    type: QuestionType
    difficulty: Level
    topic: str = Field(description="Short label. Reuse an existing topic when it fits.")
    theme: str = Field(description="Real-life setting, for example 'work'.")
    prompt: str = Field(description="German sentence with ___, English sentence, or task.")
    meaning_en: str | None = Field(description="English meaning, A1 and A2 only. Null when it gives away the answer.")
    accepted_answers: list[str] = Field(description="Short and strict. Empty for free_write.")


class CheckResult(BaseModel):
    correct: bool
    correct_answer: str = Field(
        description=(
            "When correct: the learner's text with spelling fixes only. "
            "When wrong: the correct answer; for free_write, the learner's text with the "
            "fewest corrections, or a short example answer if the task was not done."
        )
    )
    reason: str = Field(description="Simple English, max two sentences. Empty when correct.")


class WhyResult(BaseModel):
    reason: str = Field(description="Max three sentences, about this answer only.")
    example: str = Field(description="One German example sentence.")


class QuestionCard(BaseModel):
    """An open question card. Never contains the accepted answers."""

    turn_id: int
    seq: int
    type: QuestionType
    difficulty: Level
    prompt: str
    meaning_en: str | None


class Feedback(BaseModel):
    turn_id: int
    answer: str | None  # the saved answer; None after "I don't know"
    result: Result | None  # None: not checked (§4.4)
    checked_by: CheckedBy
    correct_answer: str | None
    reason: str | None
    can_ask_why: bool
    milestone: tuple[int, int] | None  # (correct, 10) after every 10 answers (DESIGN-M1 §18.2)


class HistoryTurn(BaseModel):
    """One answered turn in the chat history. Never the open turn, so never its accepted answers."""

    question: QuestionCard
    answer: str | None  # None after "I don't know"
    feedback: Feedback
    why: WhyResult | None  # set when the learner tapped "why?"
