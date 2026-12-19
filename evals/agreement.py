"""The agreement of a judge with the labels, its 95% interval, and its state (DESIGN-M2a §5.1). No AI call."""

import math
from dataclasses import dataclass, field

TARGET = 0.9  # SPEC §11: the AI judge agrees with the teacher's labels
Z = 1.96  # 95%


@dataclass
class Agreement:
    value: float | None  # None: nothing to compare
    low: float | None
    high: float | None
    size: int  # labeled items
    parts: dict[str, float | None] = field(default_factory=dict)  # the agreement of each label field

    @property
    def state(self) -> str:
        if self.value is None or self.value < TARGET:
            return "not tested"
        if self.low is not None and self.low >= TARGET:
            return "tested"
        return "tested, small set"


def item_agreement(results: list[dict[str, bool]]) -> Agreement:
    """One entry per item, with True for each label field where the judge gives the label value. An item agrees
    when all its fields agree."""
    agreed = sum(all(r.values()) for r in results)
    low, high = wilson(agreed, len(results))
    fields = list(results[0]) if results else []
    parts: dict[str, float | None] = {}
    if len(fields) > 1:
        parts = {f: sum(r[f] for r in results) / len(results) for f in fields}
    return Agreement(agreed / len(results) if results else None, low, high, len(results), parts)


def wilson(successes: int, n: int) -> tuple[float | None, float | None]:
    if n == 0:
        return None, None
    p = successes / n
    center = (p + Z**2 / (2 * n)) / (1 + Z**2 / n)
    half = Z * math.sqrt(p * (1 - p) / n + Z**2 / (4 * n**2)) / (1 + Z**2 / n)
    return max(0.0, center - half), min(1.0, center + half)
