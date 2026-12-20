"""The quality run (DESIGN-M2b §2.1): the run calls the tutor directly, with no learner and no database."""

import json
import time
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import asdict
from typing import Any, cast
from uuid import UUID, uuid4

from langsmith import Client, aevaluate
from langsmith.evaluation import EvaluationResult, EvaluationResults
from langsmith.schemas import Example
from langsmith.schemas import Run as LangSmithRun

from evals.cost import total_cost, tutor_cost
from evals.dataset import DATASET, SPLIT, sync_dataset
from evals.metrics import question_check, summary_metrics
from evals.results import RowResult, RunInfo
from german_practice.checks import question_errors
from german_practice.domain import AICallRecord
from german_practice.llm import LLM, AICallFailed
from german_practice.prices import Prices
from german_practice.schemas import Question
from german_practice.tutor import Tutor

MAX_CONCURRENCY = 1  # more than 1 can go over the rate limit of the provider
SUITES = ("quality",)  # DESIGN-M2b §2.1: one suite
ROW_EVALUATORS = [question_check, tutor_cost]


class Run:
    """One `evals run`: copy the examples to LangSmith, ask the tutor, and collect the rows."""

    def __init__(self, llm: LLM, calls: "CallLog", client: Client, info: RunInfo, mark_baseline: bool = False):
        self.llm = llm
        self.calls = calls
        self.client = client
        self.info = info
        self.mark_baseline = mark_baseline  # `evals run --baseline` (DESIGN-M2a §8, item 1)

    async def play(self) -> list[RowResult]:
        sync_dataset(self.client)
        examples = list(self.client.list_examples(dataset_name=DATASET, splits=[SPLIT]))
        asker = QuestionAsker(self.llm, self.calls, Progress(len(examples), Prices.load()))
        results = await aevaluate(
            asker.ask,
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
        """The model IDs are known only after the calls, so add them at the end. A baseline run becomes a baseline
        only at the end, and only when no row failed."""
        self.info.provider_models = sorted({c["provider_model"] for r in rows for c in r.ai_calls} - {""})
        if self.mark_baseline and not any(r.error for r in rows):
            self.info.baseline_commit = self.info.commit
        project = self.client.read_project(project_id=self.info.experiment_id)
        self.info.dataset_id = str(project.reference_dataset_id or "")
        # update_project replaces the metadata, so keep what aevaluate added (git info, dataset_version).
        metadata = {**(project.metadata or {}), **self.info.metadata()}
        self.client.update_project(self.info.experiment_id, metadata=metadata)


class QuestionAsker:
    """The target: one question call for one theme, with the prompt, the model, and the question check of the app."""

    def __init__(self, llm: LLM, calls: "CallLog", progress: "Progress"):
        self.llm = llm
        self.calls = calls
        self.progress = progress

    async def ask(self, inputs: dict) -> dict:
        """aevaluate needs a coroutine function, not a callable object."""
        try:
            outputs = await self._ask(inputs["theme"])
        except Exception as e:
            self.progress.failed(inputs["id"], e)
            raise
        self.progress.row(inputs["id"], outputs)
        return outputs

    async def _ask(self, theme: str) -> dict:
        trace_id = uuid4()  # the call needs a learner ID for its trace; the run has no learner
        try:
            output = await Tutor(self.llm, pick=lambda themes: theme).question(trace_id)
            outputs = {"outcome": "ok", "question": output.question.model_dump(), "check_errors": [], "detail": ""}
        except AICallFailed as e:
            outputs = _failed_call(e)
        return outputs | {"ai_calls": self.calls.pop(trace_id)}


class CallLog:
    """Collects the ai_calls records of the run in place of the database. Each question has its own trace ID."""

    def __init__(self):
        self.calls: dict[UUID, list[dict]] = defaultdict(list)

    async def __call__(self, record: AICallRecord) -> None:
        # UUIDs as strings, so the rows go to LangSmith and to the raw files unchanged.
        self.calls[record.learner_id].append(json.loads(json.dumps(asdict(record), default=str)))

    def pop(self, trace_id: UUID) -> list[dict]:
        return self.calls.pop(trace_id, [])


class Progress:
    """One plain line after each row, so a run of some minutes shows that it moves (issue #67)."""

    def __init__(self, total: int, prices: Prices, clock: Callable[[], float] = time.monotonic, out=print):
        self.total = total
        self.prices = prices
        self.clock = clock
        self.out = out
        self.start = clock()
        self.done = 0
        self.cost = 0.0
        self.unpriced = False

    def row(self, row_id: str, outputs: dict) -> None:
        cost = total_cost(outputs["ai_calls"], self.prices)
        self.cost += cost or 0.0
        self.unpriced = self.unpriced or cost is None
        if outputs["outcome"] != "ok":
            self.out(f"{row_id}: {outputs['outcome']} {outputs['detail']}".rstrip())
        self._line()

    def failed(self, row_id: str, error: Exception) -> None:
        self.out(f"{row_id}: failed: {error!r}")
        self._line()

    def _line(self) -> None:
        self.done += 1
        note = " and calls with no price" if self.unpriced else ""
        self.out(f"{self.done}/{self.total} rows, {self.clock() - self.start:.0f} s, ${self.cost:.3f}{note}")


def run_summary(runs: Sequence[LangSmithRun], examples: Sequence[Example]) -> EvaluationResults:
    """The summary evaluator. The values read only the outputs of the runs."""
    return {"results": [EvaluationResult(**r) for r in summary_metrics([r.outputs for r in runs])]}


def _failed_call(e: AICallFailed) -> dict:
    """A late or failed call, or a question that fails the question check. A question that fails the check is kept
    for the report, but it is not scored (DESIGN-M2b §2.1)."""
    question = e.raw if isinstance(e.raw, Question) else None
    return {
        "outcome": e.outcome,
        "question": question.model_dump() if question else None,
        "check_errors": question_errors(question) if question else [],
        "detail": e.detail,
    }
