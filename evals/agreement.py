"""The agreement of a judge with the labels, its 95% interval, and its state (DESIGN-M2a §5.1). No AI call."""

import math
import random
from dataclasses import dataclass, field
from itertools import combinations

TARGET = 0.9  # SPEC §11, evaluation 13
Z = 1.96  # 95%
BOOTSTRAP_SAMPLES = 1000

Pair = frozenset[str]


@dataclass
class Agreement:
    value: float | None  # None: nothing to compare
    low: float | None
    high: float | None
    size: int  # items, or topic lists for the duplicate topics judge
    parts: dict[str, float | None] = field(default_factory=dict)  # each value, or precision and recall

    @property
    def state(self) -> str:
        if self.value is None or self.value < TARGET:
            return "not tested"
        if self.low is not None and self.low >= TARGET:
            return "tested"
        return "tested, small set"


def item_agreement(results: list[dict[str, bool]]) -> Agreement:
    """For the lesson and tool call judges: one entry per item, with True for each label field where the
    judge gives the label value. An item agrees when all its fields agree."""
    agreed = sum(all(r.values()) for r in results)
    low, high = wilson(agreed, len(results))
    fields = list(results[0]) if results else []
    parts: dict[str, float | None] = {}
    if len(fields) > 1:
        parts = {f: sum(r[f] for r in results) / len(results) for f in fields}
    return Agreement(agreed / len(results) if results else None, low, high, len(results), parts)


def pair_agreement(lists: list[tuple[set[Pair], set[Pair]]], rng: random.Random | None = None) -> Agreement:
    """For the duplicate topics judge: one (judge pairs, label pairs) entry per topic list. The pairs of
    all lists are added up. The interval is a bootstrap over whole lists, because the pairs of one list
    are not independent."""
    both, judge, label = _pair_counts(lists)
    precision = both / judge if judge else None
    recall = both / label if label else None
    low, high = _bootstrap(lists, rng or random.Random(0))
    value = _jaccard(lists)
    return Agreement(value, low, high, len(lists), {"precision": precision, "recall": recall})


def pairs(groups: list[list[str]]) -> set[Pair]:
    """A pair of labels is a duplicate pair if a group contains both labels."""
    return {frozenset(p) for g in groups for p in combinations(sorted(set(g)), 2)}


def wilson(successes: int, n: int) -> tuple[float | None, float | None]:
    if n == 0:
        return None, None
    p = successes / n
    center = (p + Z**2 / (2 * n)) / (1 + Z**2 / n)
    half = Z * math.sqrt(p * (1 - p) / n + Z**2 / (4 * n**2)) / (1 + Z**2 / n)
    return max(0.0, center - half), min(1.0, center + half)


def _jaccard(lists: list[tuple[set[Pair], set[Pair]]]) -> float | None:
    """Pairs of both, divided by pairs of either. None when neither has a pair."""
    both, judge, label = _pair_counts(lists)
    either = judge + label - both
    return both / either if either else None


def _pair_counts(lists: list[tuple[set[Pair], set[Pair]]]) -> tuple[int, int, int]:
    return (
        sum(len(j & lab) for j, lab in lists),
        sum(len(j) for j, _ in lists),
        sum(len(lab) for _, lab in lists),
    )


def _bootstrap(lists: list[tuple[set[Pair], set[Pair]]], rng: random.Random) -> tuple[float | None, float | None]:
    if not lists:
        return None, None
    values = [_jaccard(rng.choices(lists, k=len(lists))) for _ in range(BOOTSTRAP_SAMPLES)]
    values = sorted(v for v in values if v is not None)
    if not values:
        return None, None
    return values[int(0.025 * (len(values) - 1))], values[int(0.975 * (len(values) - 1))]
