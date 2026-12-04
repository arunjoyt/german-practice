"""Scenarios (DESIGN-M2a §3.4): a persona, an optional seeded history, and a number of turns."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

from evals import EVALS_DIR
from evals.learners import Persona, load_personas
from evals.seed import History

HISTORIES_DIR = EVALS_DIR / "histories"


class Scenario(BaseModel):
    id: str
    persona: str
    kind: Literal["scripted"]  # AI learners come in slice 7 (§3.2)
    history: str | None = None  # a file name in evals/histories/, without .yaml
    turns: int = Field(default=30, gt=0)
    evaluations: list[int]  # the main evaluations of SPEC §13; for reading only

    def history_path(self) -> Path | None:
        return HISTORIES_DIR / f"{self.history}.yaml" if self.history else None


def load_scenarios(path: Path, personas: dict[str, Persona]) -> list[Scenario]:
    """Raises a ValueError when a scenario names a missing persona or history."""
    scenarios = [Scenario.model_validate(item) for item in yaml.safe_load(path.read_text())]
    if len({s.id for s in scenarios}) != len(scenarios):
        raise ValueError("scenario ids must be unique")
    for s in scenarios:
        if s.persona not in personas:
            raise ValueError(f"scenario {s.id!r}: no persona {s.persona!r}")
        if (history := s.history_path()) is not None:
            History.load(history)  # loading validates the file
    return scenarios


def load_all() -> tuple[dict[str, Persona], list[Scenario]]:
    personas = load_personas(EVALS_DIR / "personas.yaml")
    return personas, load_scenarios(EVALS_DIR / "scenarios.yaml", personas)
