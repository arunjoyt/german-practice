"""The target function and the run (DESIGN-M2a §2): one learner for each scenario, played through `Practice`."""

import json
import os
from collections.abc import Sequence
from typing import Any, cast
from uuid import UUID

from langsmith import Client, aevaluate
from langsmith.evaluation import EvaluationResult, EvaluationResults
from langsmith.schemas import Example
from langsmith.schemas import Run as LangSmithRun
from psycopg.conninfo import conninfo_to_dict

from evals.cost import tutor_cost
from evals.dataset import DATASET, sync_dataset
from evals.learners import Persona, ScriptedLearner
from evals.metrics import answered_turns, invalid_questions, summary_metrics
from evals.results import RowResult, RunInfo
from evals.scenarios import SPLIT, Scenario, load_all
from german_practice.app import App
from german_practice.practice import TutorUnavailable

EVAL_DB = "postgresql://german:german@127.0.0.1:5433/german_practice_eval"
MAX_CONCURRENCY = 1  # more than 1 can go over the rate limit of the provider
TRIES = 5  # requests for one question: the first, and "Try again" after each one that gives no question
SUITES = ("scripted",)  # DESIGN-M4c §2.7
ROW_EVALUATORS = [answered_turns, invalid_questions, tutor_cost]


class ScenarioPlayer:
    """Plays one scenario for aevaluate. Each call makes a new learner, so the runs need no reset (§12)."""

    def __init__(self, app: App, personas: dict[str, Persona]):
        self.practice = app.practice
        self.records = app.records
        self.personas = personas

    async def play_scenario(self, inputs: dict) -> dict:
        """The target. aevaluate needs a coroutine function, not a callable object."""
        scenario = Scenario.model_validate(inputs)
        learner_id = await self.practice.create_learner()
        learner = ScriptedLearner(self.personas[scenario.persona])
        rules = [await self._play_turn(learner_id, learner, n) for n in range(1, scenario.turns + 1)]
        return await self._outputs(learner_id, rules)

    async def _play_turn(self, learner_id: UUID, learner: ScriptedLearner, turn_no: int) -> int | None:
        """Play one turn. Return the persona_rule of the answer."""
        card = await self._card(learner_id)
        turn = await self.records.turn(learner_id, card.turn_id)  # only the runner reads the accepted answers
        assert turn is not None
        action = learner.act(turn_no, turn)
        if action.answer is None:
            await self.practice.give_up(learner_id, card.turn_id)
        else:
            await self.practice.submit_answer(learner_id, card.turn_id, action.answer)
        return action.persona_rule

    async def _card(self, learner_id: UUID):
        """The learner taps "Try again" when the tutor gives no question (SPEC §7.1)."""
        for _ in range(TRIES - 1):
            try:
                return await self.practice.next_question(learner_id)
            except TutorUnavailable:
                pass
        return await self.practice.next_question(learner_id)

    async def _outputs(self, learner_id: UUID, rules: list[int | None]) -> dict:
        turns = sorted(await self.records.last_turns(learner_id, len(rules)), key=lambda t: t.seq)
        rows = [t.model_dump(mode="json") | {"persona_rule": r} for t, r in zip(turns, rules, strict=True)]
        return {
            "learner_id": str(learner_id),
            "turns": rows,
            "ai_calls": _plain(await self.records.ai_calls(learner_id)),
        }


class Run:
    """One `evals run`: copy the scenarios to LangSmith, play them, and collect the rows."""

    def __init__(self, app: App, client: Client, info: RunInfo, mark_baseline: bool = False):
        self.app = app
        self.client = client
        self.info = info
        self.mark_baseline = mark_baseline  # `evals run --baseline` (§8, item 1)

    async def play(self) -> list[RowResult]:
        personas, scenarios = load_all()
        sync_dataset(self.client, scenarios)
        examples = self.client.list_examples(dataset_name=DATASET, splits=[SPLIT])
        results = await aevaluate(
            ScenarioPlayer(self.app, personas).play_scenario,
            data=examples,
            evaluators=cast(list[Any], ROW_EVALUATORS),
            summary_evaluators=[run_summary],
            metadata=self.info.metadata(),
            experiment_prefix=f"{self.info.suite}-{self.info.commit[:7]}",
            max_concurrency=MAX_CONCURRENCY,
            client=self.client,
        )
        rows = [RowResult.from_langsmith(row) async for row in results]
        self.info.experiment_name = results.experiment_name
        self.info.experiment_url = results.url or ""
        self.info.experiment_id = str(results.experiment_id)
        self._finish_metadata(rows)
        return rows

    def _finish_metadata(self, rows: list[RowResult]) -> None:
        """The model IDs are known only after the calls (§6, item 4), so add them at the end. A baseline
        run becomes a baseline only at the end, and only when no scenario failed."""
        self.info.provider_models = sorted({c["provider_model"] for r in rows for c in r.ai_calls} - {""})
        if self.mark_baseline and not any(r.error for r in rows):
            self.info.baseline_commit = self.info.commit
        project = self.client.read_project(project_id=self.info.experiment_id)
        self.info.dataset_id = str(project.reference_dataset_id or "")
        # update_project replaces the metadata, so keep what aevaluate added (git info, dataset_version).
        metadata = {**(project.metadata or {}), **self.info.metadata()}
        self.client.update_project(self.info.experiment_id, metadata=metadata)


def run_summary(runs: Sequence[LangSmithRun], examples: Sequence[Example]) -> EvaluationResults:
    """The summary evaluator. The values read only the outputs of the runs."""
    return {"results": [EvaluationResult(**r) for r in summary_metrics([r.outputs for r in runs])]}


def eval_database_url() -> str:
    """The runner never uses the database of the CLI (§12)."""
    url = os.environ.get("EVAL_DATABASE_URL", EVAL_DB)
    name = str(conninfo_to_dict(url).get("dbname", ""))
    if not name.endswith("_eval"):
        raise SystemExit(f"EVAL_DATABASE_URL must name a database that ends in _eval, not {name!r}")
    return url


def _plain(rows: list[dict]) -> list[dict]:
    """UUIDs and times as strings, so the rows go to LangSmith and to the raw files unchanged."""
    return json.loads(json.dumps(rows, default=str))
