"""Smoke test: 5 real turns with the configured model (design §15, item 6).

Runs only when ANTHROPIC_API_KEY is set. It makes real AI calls and costs a little.
"""

import os
from dataclasses import replace

import pytest

from german_practice.cli import open_practice
from german_practice.config import Settings
from tests.conftest import TEST_DB

pytestmark = pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="needs ANTHROPIC_API_KEY")

# Wrong on purpose and not an accepted answer, so that each turn runs the check call.
ANSWER = "Ich habe gestern zu Hause gegessen."


async def test_five_real_turns(db):
    settings = replace(Settings.from_env(), database_url=TEST_DB)
    async with open_practice(settings) as (practice, app_db):
        learner = await app_db.create_learner()
        card = await practice.open_app(learner)
        for _ in range(5):
            await practice.submit_answer(learner, card.turn_id, ANSWER)
            card = await practice.next_question(learner)
        rows = await app_db.ai_calls_for(learner)

    assert {r["kind"] for r in rows} >= {"check", "question"}
    ok = [r for r in rows if r["outcome"] in ("ok", "ok_repeated_topic")]
    assert ok, f"no successful AI call: {[r['outcome'] for r in rows]}"
    for row in ok:
        assert row["input_tokens"] > 0 and row["output_tokens"] > 0 and row["usage_complete"]
        assert row["provider_model"], f"{row['kind']} call has no provider_model"  # DESIGN-M2a §12
