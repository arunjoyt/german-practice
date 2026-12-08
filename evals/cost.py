"""The cost and the latency of the tutor calls (DESIGN-M2a §7), from the `ai_calls` rows of a run."""

import math
import statistics
import tomllib
from dataclasses import dataclass
from pathlib import Path

from german_practice.config import ROOT

PRICES_FILE = ROOT / "config" / "prices.toml"
MILLION = 1_000_000


class Prices:
    """US dollars for one million input and output tokens, for each model string."""

    def __init__(self, date: str, models: dict[str, dict[str, float]]):
        self.date = date
        self.models = models

    @classmethod
    def load(cls, path: Path = PRICES_FILE) -> "Prices":
        data = tomllib.loads(path.read_text())
        return cls(data.pop("date"), data)

    def cost(self, call: dict) -> float | None:
        """None when the model has no price."""
        price = self.models.get(call["model"])
        if price is None:
            return None
        tokens_in, tokens_out = call.get("input_tokens") or 0, call.get("output_tokens") or 0
        return (tokens_in * price["input"] + tokens_out * price["output"]) / MILLION


@dataclass
class KindStats:
    """The calls of one call kind."""

    kind: str
    calls: int
    input_tokens: int
    output_tokens: int
    cost: float | None  # None when one of the models has no price
    unpriced: list[str]
    latency_median: float | None
    latency_p90: float | None

    @classmethod
    def of(cls, kind: str, calls: list[dict], prices: Prices) -> "KindStats":
        costs = [prices.cost(c) for c in calls]
        latencies = sorted(c["latency_ms"] for c in calls if c.get("latency_ms") is not None)
        return cls(
            kind=kind,
            calls=len(calls),
            input_tokens=sum(c.get("input_tokens") or 0 for c in calls),
            output_tokens=sum(c.get("output_tokens") or 0 for c in calls),
            cost=None if None in costs else sum(c for c in costs if c is not None),
            unpriced=sorted({c["model"] for c, cost in zip(calls, costs, strict=True) if cost is None}),
            latency_median=statistics.median(latencies) if latencies else None,
            latency_p90=_p90(latencies),
        )


def kind_stats(calls: list[dict], prices: Prices) -> list[KindStats]:
    kinds = sorted({c["kind"] for c in calls})
    return [KindStats.of(k, [c for c in calls if c["kind"] == k], prices) for k in kinds]


def learner_calls(turns: list[dict]) -> list[dict]:
    """The AI learner calls, from the turn rows: they write no ai_calls rows (§3.2)."""
    return [t["learner_call"] for t in turns if t.get("learner_call")]


def total_cost(calls: list[dict], prices: Prices) -> float | None:
    costs = [prices.cost(c) for c in calls]
    return None if None in costs else sum(c for c in costs if c is not None)


def tutor_cost(inputs: dict, outputs: dict | None) -> dict:
    """The cost of the tutor calls of one scenario. The runner records its own cost as a score, because
    the LangSmith cost stats will also include the judges and the AI learners (§7)."""
    if not outputs:
        return {"key": "tutor_cost_usd", "score": None, "comment": "the scenario failed"}
    cost = total_cost(outputs["ai_calls"], Prices.load())
    return {"key": "tutor_cost_usd", "score": cost, "comment": None if cost is not None else "no price"}


def _p90(values: list[float]) -> float | None:
    """The nearest-rank 90th percentile of sorted values."""
    return values[math.ceil(0.9 * len(values)) - 1] if values else None
