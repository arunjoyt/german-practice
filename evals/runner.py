"""The target function and the run (DESIGN-M2a §2): one learner for each scenario, played through `Practice`."""

import json
import os
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, cast
from uuid import UUID

from langsmith import Client, aevaluate
from langsmith.evaluation import EvaluationResult, EvaluationResults
from langsmith.schemas import Example
from langsmith.schemas import Run as LangSmithRun
from psycopg.conninfo import conninfo_to_dict

from evals.ai_learner import AiLearner, LearnerFactory
from evals.cost import learner_calls, tutor_cost
from evals.dataset import DATASET, sync_dataset
from evals.learners import AiPersona, AnyPersona, ScriptedLearner
from evals.metrics import answered_turns, code_metrics, summary_metrics
from evals.results import RowResult, RunInfo
from evals.run_judges import RunJudges
from evals.scenarios import Scenario, load_all
from evals.seed import History, seed_history
from german_practice.app import App

EVAL_DB = "postgresql://german:german@127.0.0.1:5433/german_practice_eval"
MAX_CONCURRENCY = 1  # §2 allows 4; more than 1 goes over the Haiku rate limit of 500k input tokens a minute


@dataclass(frozen=True)
class Suite:
    splits: list[str]
    repetitions: int

    @property
    def needs_learner_model(self) -> bool:
        return "ai" in self.splits


SUITES = {"ci": Suite(["scripted"], 1), "full": Suite(["scripted", "ai"], 3)}  # §3.4
ROW_EVALUATORS = [answered_turns, code_metrics, tutor_cost]


class ScenarioPlayer:
    """Plays one scenario for aevaluate. Each call makes a new learner, so the runs need no reset (§12)."""

    def __init__(self, app: App, personas: dict[str, AnyPersona], learners: LearnerFactory | None = None):
        self.practice = app.practice
        self.records = app.records
        self.personas = personas
        self.learners = learners  # None when the suite has no AI scenario

    async def play_scenario(self, inputs: dict) -> dict:
        """The target. aevaluate needs a coroutine function, not a callable object."""
        scenario = Scenario.model_validate(inputs)
        learner_id = await self.practice.create_learner()
        seeded = await self._seed(learner_id, scenario)
        learner = self._learner(self.personas[scenario.persona])
        extras = [await self._play_turn(learner_id, learner, n) for n in range(1, scenario.turns + 1)]
        return await self._outputs(learner_id, seeded, extras)

    def _learner(self, persona: AnyPersona) -> ScriptedLearner | AiLearner:
        if isinstance(persona, AiPersona):
            if self.learners is None:
                raise RuntimeError(f"persona {persona.id!r} needs a learner model")
            return self.learners.learner(persona)
        return ScriptedLearner(persona)

    async def _seed(self, learner_id: UUID, scenario: Scenario) -> int:
        path = scenario.history_path()
        if path is None:
            return 0
        history = History.load(path)
        # The seeding still writes to the database directly (issue #69, item 11).
        await seed_history(self.practice.db, learner_id, history)
        return len(history.turns)

    async def _play_turn(self, learner_id: UUID, learner: ScriptedLearner | AiLearner, turn_no: int) -> dict:
        """Play one turn. Return the fields that the runner adds to its turn row: the persona_rule of a
        scripted learner, or the learner_call of an AI learner."""
        card = await self.practice.next_question(learner_id)
        if isinstance(learner, AiLearner):
            action, call = await learner.act(card)  # the AI learner sees only the card (§3.2)
            extra: dict = {"learner_call": call}
        else:
            turn = await self.records.turn(learner_id, card.turn_id)  # only the runner reads the accepted answers
            assert turn is not None
            action = learner.act(turn_no, turn)
            extra = {"persona_rule": action.persona_rule}
        if action.answer is None:
            await self.practice.give_up(learner_id, card.turn_id)
        else:
            await self.practice.submit_answer(learner_id, card.turn_id, action.answer)
        return extra

    async def _outputs(self, learner_id: UUID, seeded: int, extras: list[dict]) -> dict:
        turns = sorted(await self.records.last_turns(learner_id, seeded + len(extras)), key=lambda t: t.seq)
        rows = [t.model_dump(mode="json") | {"seeded": i < seeded} for i, t in enumerate(turns)]
        for row, extra in zip(rows[seeded:], extras, strict=True):
            row.update(extra)
        return {
            "learner_id": str(learner_id),
            "seeded_turns": seeded,
            "turns": rows,
            "ai_calls": _plain(await self.records.ai_calls(learner_id)),
        }


class Run:
    """One `evals run`: copy the scenarios to LangSmith, play them, and collect the rows."""

    def __init__(
        self,
        suite: str,
        app: App,
        client: Client,
        info: RunInfo,
        judges: RunJudges,
        learners: LearnerFactory | None = None,
        mark_baseline: bool = False,
    ):
        self.suite = suite
        self.app = app
        self.client = client
        self.info = info
        self.judges = judges
        self.learners = learners
        self.mark_baseline = mark_baseline  # `evals run --baseline` (§8, item 1)

    async def play(self) -> list[RowResult]:
        personas, scenarios = load_all()
        sync_dataset(self.client, scenarios)
        suite = SUITES[self.suite]
        examples = self.client.list_examples(dataset_name=DATASET, splits=suite.splits)
        # The aevaluate type of an async evaluator allows only (run, example), but it also takes (inputs, outputs).
        evaluators = cast(list[Any], [*ROW_EVALUATORS, self.judges.duplicate_topics])
        results = await aevaluate(
            ScenarioPlayer(self.app, personas, self.learners).play_scenario,
            data=examples,
            evaluators=evaluators,
            summary_evaluators=[run_summary],
            metadata=self.info.metadata(),
            experiment_prefix=f"{self.suite}-{self.info.commit[:7]}",
            max_concurrency=MAX_CONCURRENCY,
            num_repetitions=suite.repetitions,
            client=self.client,
        )
        rows = [RowResult.from_langsmith(row) async for row in results]
        for r in rows:
            if r.learner_id in self.judges.calls:
                r.judge_calls = [self.judges.calls[r.learner_id]]
        self.info.experiment_name = results.experiment_name
        self.info.experiment_url = results.url or ""
        self.info.experiment_id = str(results.experiment_id)
        self._finish_metadata(rows)
        return rows

    def _finish_metadata(self, rows: list[RowResult]) -> None:
        """The model IDs are known only after the calls (§6, item 4), so add them at the end. A baseline
        run becomes a baseline only at the end, and only when no scenario and no judge call failed
        (DESIGN-M2b §2.4)."""
        calls = [c for r in rows for c in [*r.ai_calls, *learner_calls(r.turns)]]
        self.info.provider_models = sorted({c["provider_model"] for c in calls} - {""})
        if self.mark_baseline and not any(r.error for r in rows) and not self.judges.failed():
            self.info.baseline_commit = self.info.commit
        project = self.client.read_project(project_id=self.info.experiment_id)
        self.info.dataset_id = str(project.reference_dataset_id or "")
        # update_project replaces the metadata, so keep what aevaluate added (git info, dataset_version).
        metadata = {**(project.metadata or {}), **self.info.metadata()}
        self.client.update_project(self.info.experiment_id, metadata=metadata)


def run_summary(runs: Sequence[LangSmithRun], examples: Sequence[Example]) -> EvaluationResults:
    """The summary evaluator. The metrics read only the outputs of the runs."""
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
