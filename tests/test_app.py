"""open_practice builds the app from its settings and closes the database at the end."""

from dataclasses import replace

from german_practice.app import open_practice
from german_practice.config import Settings
from tests.conftest import TEST_DB, add_open_turn


async def test_open_practice_serves_the_open_card(db, monkeypatch):
    # No AI call happens: the learner has an open card.
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-used")
    settings = replace(Settings.from_env(), database_url=TEST_DB)
    async with open_practice(settings) as app:
        learner = await app.practice.create_learner()
        turn = await add_open_turn(app.practice.db, learner)
        card = await app.practice.open_app(learner)
        assert (card.turn_id, card.seq) == (turn.id, 2)
        assert (await app.records.turn(learner, card.turn_id)).accepted_answers == ["bin"]
        assert await app.records.ai_calls(learner) == []
    assert app.practice.db.pool.closed
