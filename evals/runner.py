"""The question run (DESIGN-M2b §2.1): learners that ask the tutor for questions, one after the other. No database."""

import json
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import asdict
from typing import Any, cast
from uuid import UUID, uuid4

from langsmith import Client, aevaluate
from langsmith.evaluation import EvaluationResult, EvaluationResults
from langsmith.schemas import Example
from langsmith.schemas import Run as LangSmithRun

from evals.cost import total_cost, tutor_cost
from evals.dataset import RunSize, run_examples
from evals.metrics import question_check, summary_metrics
from evals.results import RowResult, RunInfo
from german_practice.checks import GAP, draft_errors, to_question
from german_practice.domain import AICallRecord
from german_practice.llm import LLM, AICallFailed
from german_practice.practice import RECENT_TURNS
from german_practice.prices import Prices
from german_practice.schemas import Question, QuestionDraft
from german_practice.tutor import Tutor

MAX_CONCURRENCY = 0  # one row after the other: a question call needs the earlier questions of its learner
SUITE = "quality"
ROW_EVALUATORS = [question_check, tutor_cost]


class Run:
    """One `evals run`: copy the examples to LangSmith, ask the tutor, and collect the rows."""

    def __init__(self, llm: LLM, calls: "CallLog", client: Client, info: RunInfo):
        self.llm = llm
        self.calls = calls
        self.client = client
        self.info = info

    async def play(self) -> list[RowResult]:
        examples = run_examples(self.client, RunSize(self.info.learners, self.info.questions))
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
        """The model IDs are known only after the calls, so add them at the end."""
        self.info.provider_models = sorted({c["provider_model"] for r in rows for c in r.ai_calls} - {""})
        project = self.client.read_project(project_id=self.info.experiment_id)
        self.info.dataset_id = str(project.reference_dataset_id or "")
        # update_project replaces the metadata, so keep what aevaluate added (git info, dataset_version).
        metadata = {**(project.metadata or {}), **self.info.metadata()}
        self.client.update_project(self.info.experiment_id, metadata=metadata)


class Learners:
    """The learners of a run. A learner is only the list of its sentences (DESIGN-M2b §2.1)."""

    def __init__(self):
        self.asked: Counter[int] = Counter()
        self.sentences: dict[int, list[str]] = defaultdict(list)

    def recent(self, learner: int, question: int) -> list[str]:
        """The input of the next question call: the newest sentences first, as in the app. Each question number must
        come in its order, or the call gets the wrong sentences."""
        self.asked[learner] += 1
        if self.asked[learner] != question:
            raise RuntimeError(f"question {question} of learner {learner} came as number {self.asked[learner]}")
        return self.sentences[learner][-RECENT_TURNS:][::-1]

    def add(self, learner: int, question: Question) -> None:
        self.sentences[learner].append(question.prompt.replace(GAP, question.accepted_answers[0], 1))


class QuestionAsker:
    """The target: one question call, with the prompt, the model, and the question check of the app."""

    def __init__(self, llm: LLM, calls: "CallLog", progress: "Progress"):
        self.llm = llm
        self.calls = calls
        self.progress = progress
        self.learners = Learners()

    async def ask(self, inputs: dict) -> dict:
        """aevaluate needs a coroutine function, not a callable object."""
        try:
            outputs = await self._ask(inputs["learner"], inputs["question"])
        except Exception as e:
            self.progress.failed(inputs["id"], e)
            raise
        self.progress.row(inputs["id"], outputs)
        return outputs

    async def _ask(self, learner: int, question: int) -> dict:
        recent = self.learners.recent(learner, question)
        trace_id = uuid4()  # the call needs a learner ID for its trace; the learners of a run have none
        try:
            output = await Tutor(self.llm).question(trace_id, recent)
            self.learners.add(learner, output.question)
            outputs = {"outcome": "ok", "question": output.question.model_dump(), "check_errors": [], "detail": ""}
        except AICallFailed as e:
            outputs = _failed_call(e)
        return outputs | {"recent": recent, "ai_calls": self.calls.pop(trace_id)}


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
    for the report, but it is not labeled (DESIGN-M2b §2.1)."""
    draft = e.raw if isinstance(e.raw, QuestionDraft) else None
    return {
        "outcome": e.outcome,
        "question": to_question(draft).model_dump() if draft else None,
        "check_errors": draft_errors(draft) if draft else [],
        "detail": e.detail,
    }
