"""Read access to the saved turns and AI calls, for tools that inspect a run (the CLI, the evals, the tests).

This is not part of the learner interface (`Practice`): a turn here includes its accepted answers.
"""

from uuid import UUID

from german_practice.db import Database
from german_practice.turns import Turn


class Records:
    def __init__(self, db: Database):
        self._db = db

    async def turn(self, learner_id: UUID, turn_id: int) -> Turn | None:
        """The turn only when it belongs to the learner."""
        return await self._db.get_turn(learner_id, turn_id)

    async def last_turns(self, learner_id: UUID, limit: int) -> list[Turn]:
        """Newest first, open or answered."""
        return await self._db.last_turns(learner_id, limit)

    async def ai_calls(self, learner_id: UUID) -> list[dict]:
        """The AI calls of the learner, oldest first."""
        return await self._db.ai_calls_for(learner_id)
