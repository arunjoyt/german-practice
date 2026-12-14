"""The prices of the models (DESIGN-M2a §7). The evals and the daily cost limit (DESIGN-M4b §2.3) use them."""

import tomllib
from pathlib import Path

PRICES_FILE = Path(__file__).resolve().parents[2] / "config" / "prices.toml"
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
        return _cost(call, price)

    def highest_cost(self, call: dict) -> float:
        """The cost at the highest input and output prices of the file, for a model that has no price."""
        price = {side: max((p[side] for p in self.models.values()), default=0.0) for side in ("input", "output")}
        return _cost(call, price)

    def missing(self, models: list[str]) -> list[str]:
        """The models that have no price."""
        return sorted({m for m in models if m not in self.models})


def _cost(call: dict, price: dict[str, float]) -> float:
    tokens_in, tokens_out = call.get("input_tokens") or 0, call.get("output_tokens") or 0
    return (tokens_in * price["input"] + tokens_out * price["output"]) / MILLION
