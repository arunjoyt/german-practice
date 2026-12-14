"""Smoke tests: 5 real turns with the configured model (design §15, item 6), and one call of each judge
(DESIGN-M2a §5).

Run only when ANTHROPIC_API_KEY is set. They make real AI calls and cost a little.
"""

import os
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from evals.judges import SPECS, load_judges
from german_practice.app import open_practice
from german_practice.config import Settings
from german_practice.prices import Prices
from tests.conftest import TEST_DB

pytestmark = pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="needs ANTHROPIC_API_KEY")

# Wrong on purpose and not an accepted answer, so that each turn runs the check call.
ANSWER = "Ich habe gestern zu Hause gegessen."
JUDGE_ITEMS = Path(__file__).parent / "judge_items.yaml"


async def test_five_real_turns(db):
    settings = replace(Settings.from_env(), database_url=TEST_DB)
    async with open_practice(settings) as app:
        learner = await app.practice.create_learner()
        card = await app.practice.open_app(learner)
        for _ in range(5):
            await app.practice.submit_answer(learner, card.turn_id, ANSWER)
            card = await app.practice.next_question(learner)
        rows = await app.records.ai_calls(learner)

    assert {r["kind"] for r in rows} >= {"check", "question"}
    ok = [r for r in rows if r["outcome"] in ("ok", "ok_repeated_topic")]
    assert ok, f"no successful AI call: {[r['outcome'] for r in rows]}"
    for row in ok:
        assert row["input_tokens"] > 0 and row["output_tokens"] > 0 and row["usage_complete"]
        assert row["provider_model"], f"{row['kind']} call has no provider_model"  # DESIGN-M2a §12


@pytest.mark.parametrize("name", sorted(SPECS))
async def test_one_judge_call(name):
    item = SPECS[name].item.model_validate(yaml.safe_load(JUDGE_ITEMS.read_text())[name])
    result = await load_judges()[name].score(item)

    assert isinstance(result.verdict, SPECS[name].verdict)
    assert result.input_tokens > 0 and result.output_tokens > 0
    cost = Prices.load().cost(vars(result))
    # Shown with pytest -s: the measured tokens for Appendix A of DESIGN-M2a.
    print(
        f"\n{name}: {result.provider_model}, in {result.input_tokens}, out {result.output_tokens} "
        f"(thinking {result.thinking_tokens}), {result.latency_ms} ms, ${cost or 0:.4f}\n{result.verdict!r}"
    )
