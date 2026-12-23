"""Pydantic schemas: AI call outputs (design §10) and the module interface (§13)."""

from typing import Literal

from pydantic import BaseModel, Field

Result = Literal["correct", "wrong"]
# exact_spelling: only old turns, from before spelling counted (SPEC v1.32 §6.4).
CheckedBy = Literal["exact", "spelling", "exact_spelling", "tutor", "none", "gave_up"]
MatchResult = Literal["exact", "spelling", "no_match"]


class Question(BaseModel):
    """An A1 German sentence with one gap (SPEC §6.4)."""

    prompt: str = Field(description="One A1 German sentence with one gap, written as ___.")
    meaning_en: str = Field(description="The English meaning of the full sentence.")
    accepted_answers: list[str] = Field(description="1 to 5 answers for the gap. Short and strict.")


class QuestionDraft(BaseModel):
    """The output of the question call. The model writes the fields in this order: first the full sentence, then its
    meaning, then the gap. The code makes the question from it (checks.to_question)."""

    sentence: str = Field(description="One full A1 German sentence, with no gap.")
    meaning_en: str = Field(description="The English meaning of the sentence.")
    gap: str = Field(description="The one word that the learner must write, exactly as in the sentence.")


class CheckResult(BaseModel):
    correct: bool
    correct_answer: str = Field(description="Empty when correct. When wrong: the correct answer.")
    reason: str = Field(
        description="One short sentence for each mistake, max three. Simple English. Empty when correct."
    )


class QuestionCard(BaseModel):
    """An open question card. Never contains the accepted answers."""

    turn_id: int
    seq: int
    prompt: str
    meaning_en: str


class Feedback(BaseModel):
    answer: str | None  # the saved answer; None after "I don't know"
    result: Result | None  # None: not checked (§4.4)
    checked_by: CheckedBy
    correct_answer: str | None
    reason: str | None


class HistoryTurn(BaseModel):
    """One answered turn in the chat history. Never the open turn, so never its accepted answers."""

    question: QuestionCard
    answer: str | None  # None after "I don't know"
    feedback: Feedback
