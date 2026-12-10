"""open_practice builds the app from its settings and closes the database at the end."""

from dataclasses import replace

from german_practice.app import open_practice
from german_practice.config import Settings
from tests.conftest import TEST_DB


async def test_open_practice_serves_a_first_card(db, monkeypatch):
    # No AI call happens: the first card of a new learner is a starter question.
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-used")
    settings = replace(Settings.from_env(), database_url=TEST_DB)
    async with open_practice(settings) as app:
        learner = await app.practice.create_learner()
        card = await app.practice.open_app(learner)
        assert card.seq == 1
        assert (await app.records.turn(learner, card.turn_id)).source == "starter"
        assert await app.records.ai_calls(learner) == []
    assert app.practice.db.pool.closed
