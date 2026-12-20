"""The two AI calls with their inputs (design §4, DESIGN-M4c §2.3). Raises AICallFailed when a call fails."""

import json
import random
from uuid import UUID

from german_practice.checks import question_errors
from german_practice.llm import LLM, QuestionOutput
from german_practice.schemas import CheckResult
from german_practice.turns import Turn

# The real-life themes of SPEC §7.2. The question call gets no history, so a random theme gives variety.
THEMES = ("daily life", "work", "shopping", "travel", "health", "housing", "family", "food", "free time")


class Tutor:
    def __init__(self, llm: LLM, pick=random.choice):
        self.llm = llm
        self.pick = pick  # tests give a fixed choice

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

    async def question(self, learner_id: UUID) -> QuestionOutput:
        """Write a new question. The call gets no turns of the learner, so no learner answers (DESIGN-M4c §2.3).

        The app does not ask again when the call fails (SPEC §7.1).
        """
        return await self.llm.question(learner_id, f"theme: {self.pick(THEMES)}", question_errors)
