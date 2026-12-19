"""Scenarios (DESIGN-M2a §3.4): a persona and a number of turns."""

from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from evals import EVALS_DIR
from evals.learners import Persona, load_personas

SPLIT = "scripted"  # the dataset split of all scenarios


class Scenario(BaseModel):
    id: str
    persona: str
    turns: int = Field(default=30, gt=0)


def load_scenarios(path: Path, personas: dict[str, Persona]) -> list[Scenario]:
    """Raises a ValueError when a scenario names a missing persona."""
    scenarios = [Scenario.model_validate(item) for item in yaml.safe_load(path.read_text())]
    if len({s.id for s in scenarios}) != len(scenarios):
        raise ValueError("scenario ids must be unique")
    for s in scenarios:
        if s.persona not in personas:
            raise ValueError(f"scenario {s.id!r}: no persona {s.persona!r}")
    return scenarios


def load_all() -> tuple[dict[str, Persona], list[Scenario]]:
    personas = load_personas(EVALS_DIR / "personas.yaml")
    return personas, load_scenarios(EVALS_DIR / "scenarios.yaml", personas)
