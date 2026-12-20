"""The cost of the tutor calls (DESIGN-M2b §2.5), from the `ai_calls` records of a run. The cost is information,
not a metric."""

from dataclasses import dataclass

from german_practice.prices import Prices


@dataclass
class KindStats:
    """The calls of one call kind."""

    kind: str
    calls: int
    input_tokens: int
    output_tokens: int
    cost: float | None  # None when one of the models has no price
    unpriced: list[str]

    @classmethod
    def of(cls, kind: str, calls: list[dict], prices: Prices) -> "KindStats":
        costs = [prices.cost(c) for c in calls]
        return cls(
            kind=kind,
            calls=len(calls),
            input_tokens=sum(c.get("input_tokens") or 0 for c in calls),
            output_tokens=sum(c.get("output_tokens") or 0 for c in calls),
            cost=None if None in costs else sum(c for c in costs if c is not None),
            unpriced=sorted({c["model"] for c, cost in zip(calls, costs, strict=True) if cost is None}),
        )


def kind_stats(calls: list[dict], prices: Prices) -> list[KindStats]:
    kinds = sorted({c["kind"] for c in calls})
    return [KindStats.of(k, [c for c in calls if c["kind"] == k], prices) for k in kinds]


def total_cost(calls: list[dict], prices: Prices) -> float | None:
    costs = [prices.cost(c) for c in calls]
    return None if None in costs else sum(c for c in costs if c is not None)


def tutor_cost(inputs: dict, outputs: dict | None) -> dict:
    """The cost of the tutor calls of one row, as a score in LangSmith."""
    if not outputs:
        return {"key": "tutor_cost_usd", "score": None, "comment": "the row failed"}
    cost = total_cost(outputs["ai_calls"], Prices.load())
    return {"key": "tutor_cost_usd", "score": cost, "comment": None if cost is not None else "no price"}
