"""The cost of the tutor calls (DESIGN-M2a §14, test 3)."""

import pytest

from evals.cost import kind_stats, total_cost, tutor_cost
from german_practice.prices import Prices

PRICES = Prices("2026-12-04", {"anthropic:claude-haiku-5-5": {"input": 0.10, "output": 0.50}})


def call(kind="question", model="anthropic:claude-haiku-5-5", tokens_in=1_000_000, tokens_out=100_000, latency=1000):
    return {"kind": kind, "model": model, "input_tokens": tokens_in, "output_tokens": tokens_out, "latency_ms": latency}


def test_model_with_a_price():
    assert PRICES.cost(call()) == pytest.approx(0.15)
    calls = [call(), call(kind="check", tokens_in=None, tokens_out=None)]  # a failed call has no usage
    assert total_cost(calls, PRICES) == pytest.approx(0.15)


def test_model_with_no_price():
    calls = [call(), call(model="openai:gpt-x")]
    assert PRICES.cost(calls[1]) is None
    assert total_cost(calls, PRICES) is None
    (stats,) = kind_stats(calls, PRICES)
    assert stats.cost is None and stats.unpriced == ["openai:gpt-x"]
    assert (stats.calls, stats.input_tokens, stats.output_tokens) == (2, 2_000_000, 200_000)


def test_latency():
    calls = [call(latency=ms) for ms in range(100, 1100, 100)] + [call(latency=None)]
    (stats,) = kind_stats(calls, PRICES)
    assert (stats.latency_median, stats.latency_p90) == (550, 900)


def test_prices_file():
    prices = Prices.load()
    assert prices.date and "anthropic:claude-haiku-5-5" in prices.models


def test_tutor_cost_score():
    assert tutor_cost({}, {"ai_calls": [call()]})["score"] == pytest.approx(0.15)
    assert tutor_cost({}, None)["score"] is None
