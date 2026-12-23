"""The two AI calls with their inputs (design §4, SPEC §7.1). Raises AICallFailed when a call fails."""

import json
from uuid import UUID

from german_practice.checks import draft_errors
from german_practice.llm import LLM, QuestionOutput
from german_practice.schemas import CheckResult
from german_practice.turns import Turn


class Tutor:
    def __init__(self, llm: LLM):
        self.llm = llm

    async def check(self, turn: Turn, answer: str) -> CheckResult:
        # One JSON line: the learner's text is only ever a string value (SPEC §7.2, rule 7).
        values = {
            "prompt": turn.prompt,
            "meaning_en": turn.meaning_en,
            "accepted_answers": turn.accepted_answers,
            "learner_answer": answer,
        }
        data = json.dumps(values, ensure_ascii=False)
        return await self.llm.check(turn.learner_id, turn.id, data)

    async def question(self, learner_id: UUID, recent: list[str]) -> QuestionOutput:
        """Write a new question that is not a repeat of a recent sentence (SPEC §7.1). It gets no learner answers.

        The app does not ask again when the call fails (SPEC §7.1).
        """
        return await self.llm.question(learner_id, question_input(recent), draft_errors)


def question_input(recent: list[str]) -> str:
    """One JSON line with the recent full sentences, newest first. A mistake question that came back shows once."""
    return json.dumps({"recent_questions": list(dict.fromkeys(recent))}, ensure_ascii=False)
