"""`evals judge-check` (DESIGN-M2a §5.1, §6 item 2): score the labeled items of one split with a judge,
and compare the judge with the labels.

The labeled set goes to the LangSmith dataset `german-practice-judge-<judge>`, and each check is an
experiment on one split of it. The command also writes report.md and items.jsonl to a folder in
evals/results/.
"""

import asyncio
import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from langsmith import Client, aevaluate
from langsmith.evaluation import EvaluationResult
from langsmith.schemas import Example
from langsmith.schemas import Run as LangSmithRun
from pydantic import BaseModel, TypeAdapter, ValidationError

from evals.agreement import Agreement, item_agreement, pair_agreement, pairs
from evals.candidates import LABEL_FIELDS, SPLITS, LabelFile
from evals.dataset import sync_examples
from evals.judges import LABELS_DIR, SPECS, Judge
from evals.results import RESULTS_DIR
from german_practice.prices import Prices

MAX_CONCURRENCY = 4
# LangSmith can show a change to a dataset a short time after the change. Wait this long for it.
SYNC_WAITS = (1, 2, 4, 8)


class DatasetNotReady(Exception):
    """The split in LangSmith does not match the labeled set after the sync."""


def dataset_name(judge: str) -> str:
    return f"german-practice-judge-{judge}"


@dataclass
class Labeled:
    id: str
    split: str
    item: BaseModel
    label: dict[str, Any]


class LabeledSet:
    """The items of a label file that have all their labels and are not skipped. An entry that
    judge-check cannot use goes to `problems`, with its ID, and not to `items`."""

    def __init__(self, judge: str, labels_dir: Path = LABELS_DIR):
        self.judge = judge
        self.items: list[Labeled] = []
        self.problems: list[str] = []
        labels = LabelFile(judge, labels_dir)
        self.problems += labels.problems
        entries = labels.entries
        ids = Counter(e.get("id") for e in entries if e.get("id"))
        self.problems += [f"{i}: two or more entries have this id" for i, n in ids.items() if n > 1]
        for n, e in enumerate(entries, 1):
            label = e.get("label")
            if label is not None and not isinstance(label, dict):
                self.problems.append(f"{e.get('id') or f'entry {n}'}: label must be a mapping, not {label!r}")
            elif not e.get("skip") and _complete(label, LABEL_FIELDS[judge]):
                self._add(e, n)

    def _add(self, entry: dict, number: int) -> None:
        name = entry.get("id") or f"entry {number}"
        if not entry.get("id"):
            self.problems.append(f"{name}: no id")
            return
        if entry.get("split") not in SPLITS:
            self.problems.append(f"{name}: split must be one of {', '.join(SPLITS)}, not {entry.get('split')!r}")
            return
        try:
            item = SPECS[self.judge].item.model_validate(entry.get("item"))
        except ValidationError as e:
            self.problems.append(f"{name}: item does not match {SPECS[self.judge].item.__name__}: {e}")
            return
        if wrong := _label_type_problems(self.judge, entry["label"]):
            self.problems += [f"{name}: {p}" for p in wrong]
            return
        labeled = Labeled(entry["id"], entry["split"], item, entry["label"])
        self.problems += [f"{name}: {p}" for p in _label_problems(self.judge, labeled)]
        self.items.append(labeled)

    def split(self, split: str) -> list[Labeled]:
        return [i for i in self.items if i.split == split]

    def examples(self) -> dict[str, dict]:
        """The examples of the LangSmith dataset: the item as the inputs and the label as the outputs."""
        return {
            i.id: {"inputs": i.item.model_dump(mode="json", exclude_none=True), "outputs": i.label, "split": i.split}
            for i in self.items
        }


@dataclass
class Outcome:
    """The judge output on one labeled item."""

    id: str
    item: dict[str, Any]
    label: dict[str, Any]
    verdict: dict[str, Any] | None  # None: the judge call failed
    error: str | None = None
    call: dict[str, Any] | None = None  # the model and the token counts, for the cost

    @classmethod
    def from_langsmith(cls, run: LangSmithRun, example: Example) -> "Outcome":
        outputs = run.outputs or {}
        item_id = str((example.metadata or {}).get("item", example.id))
        # The example fields are untyped JSON.
        item, label = cast(dict[str, Any], example.inputs), cast(dict[str, Any], example.outputs or {})
        return cls(item_id, item, label, outputs.get("verdict"), run.error, outputs.get("call"))


@dataclass
class CheckResult:
    judge: str
    split: str
    key: str
    outcomes: list[Outcome]

    @property
    def agreement(self) -> Agreement:
        return agreement(self.judge, self.outcomes)

    @property
    def failed(self) -> list[Outcome]:
        return [o for o in self.outcomes if o.verdict is None]

    def disagreements(self) -> list[Outcome]:
        if self.judge == "duplicate_topics":
            return [o for o in self.outcomes if o.verdict is None or _judge_pairs(o) != pairs(o.label["groups"])]
        return [o for o in self.outcomes if not all(_field_agrees(self.judge, o).values())]

    def cost(self, prices: Prices) -> float | None:
        """None when a model has no price."""
        costs = [prices.cost(o.call) for o in self.outcomes if o.call]
        return None if None in costs else sum(c for c in costs if c is not None)

    def metadata(self) -> dict[str, Any]:
        a = self.agreement
        return {"agreement": a.value, "low": a.low, "high": a.high, "size": a.size, "state": self.state}

    @property
    def state(self) -> str:
        """Only the test split gives a state (§5.1). A failed judge call leaves an item unscored, so the
        result does not show the judge on the full split."""
        if self.split != "test" or self.failed:
            return "not tested"
        return self.agreement.state


def agreement(judge: str, outcomes: list[Outcome]) -> Agreement:
    """A failed call is a disagreement for an item judge. A failed topic list has no pairs to compare,
    and a list labeled `groups: []` would then agree, so the pair agreement leaves it out."""
    if judge == "duplicate_topics":
        scored = [o for o in outcomes if o.verdict is not None]
        return pair_agreement([(_judge_pairs(o), pairs(o.label["groups"])) for o in scored])
    return item_agreement([_field_agrees(judge, o) for o in outcomes])


class JudgeCheck:
    """One judge on one split, as a LangSmith experiment."""

    def __init__(
        self, judge: Judge, split: str, client: Client, labels_dir: Path = LABELS_DIR, baseline_commit: str = ""
    ):
        self.judge = judge
        self.split = split
        self.client = client
        self.labels_dir = labels_dir
        self.baseline_commit = baseline_commit  # `judge-check --baseline` (§9.3, item 2)

    async def run(self, labeled: LabeledSet) -> tuple[CheckResult, str]:
        """The result and the link to the experiment."""
        name = dataset_name(self.judge.name)
        description = f"The labeled set of evals/labels/{self.judge.name}.yaml. Edit it in git."
        sync_examples(self.client, name, description, "item", labeled.examples())
        examples = await self._examples(name, labeled)
        key = self.judge.key(self.labels_dir)
        results = await aevaluate(
            self._score,
            data=examples,
            summary_evaluators=[self._summary],
            metadata=self._metadata(key),
            experiment_prefix=f"judge-{self.judge.name}-{self.split}",
            max_concurrency=MAX_CONCURRENCY,
            client=self.client,
        )
        outcomes = [Outcome.from_langsmith(row["run"], row["example"]) async for row in results]
        result = CheckResult(self.judge.name, self.split, key, outcomes)
        # A check with a failed judge call is not tested, so it does not become a baseline.
        marked = self.baseline_commit and not result.failed
        mark = {"baseline": True, "baseline_commit": self.baseline_commit} if marked else {}
        # update_project replaces the metadata, so keep what aevaluate added (git info, dataset_version).
        existing = self.client.read_project(project_id=str(results.experiment_id)).metadata
        self.client.update_project(results.experiment_id, metadata={**existing, **result.metadata(), **mark})
        return result, results.url or ""

    async def _examples(self, name: str, labeled: LabeledSet) -> list[Example]:
        """The examples of the split, after LangSmith shows the sync. Stop before any AI call when the
        split does not match the labeled set, so the agreement is on the items that were labeled."""
        wanted = {i: ex for i, ex in labeled.examples().items() if ex["split"] == self.split}
        difference = None
        for wait in (*SYNC_WAITS, None):
            examples = list(self.client.list_examples(dataset_name=name, splits=[self.split]))
            if (difference := split_difference(examples, wanted)) is None:
                return examples
            if wait is not None:
                await asyncio.sleep(wait)
        raise DatasetNotReady(f"{name}, split {self.split}: {difference}. Run judge-check again.")

    async def _score(self, inputs: dict) -> dict:
        """The target. aevaluate needs a coroutine function, not a callable object."""
        result = await self.judge.score(self.judge.spec.item.model_validate(inputs))
        call = {k: v for k, v in asdict(result).items() if k != "verdict"}
        return {"verdict": result.verdict.model_dump(), "call": call}

    def _summary(self, runs: Sequence[LangSmithRun], examples: Sequence[Example]) -> EvaluationResult:
        outcomes = [Outcome.from_langsmith(r, e) for r, e in zip(runs, examples, strict=True)]
        return EvaluationResult(key="agreement", score=agreement(self.judge.name, outcomes).value)

    def _metadata(self, key: str) -> dict[str, Any]:
        config = self.judge.config
        return {
            "judge": self.judge.name,
            "split": self.split,
            "judge_key": key,
            "model": config.model,
            "params": config.params,
            "prompt_version": self.judge.prompt.version,
        }


def split_difference(examples: Sequence[Example], wanted: dict[str, dict]) -> str | None:
    """How the examples of a split differ from the labeled items of that split, or None when they match."""
    found = {str((e.metadata or {}).get("item")): e for e in examples}
    if len(found) != len(examples) or found.keys() != wanted.keys():
        return f"LangSmith has {len(examples)} examples, the labels have {len(wanted)} items"
    changed = [i for i, ex in wanted.items() if (found[i].inputs, found[i].outputs) != (ex["inputs"], ex["outputs"])]
    return f"LangSmith has old values for {', '.join(sorted(changed))}" if changed else None


def write_check(result: CheckResult, report: str, started: datetime) -> Path:
    folder = RESULTS_DIR / f"judge-{started:%Y%m%d-%H%M%S}-{result.judge}-{result.split}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "report.md").write_text(report)
    lines = [json.dumps(asdict(o), ensure_ascii=False, default=str) for o in result.outcomes]
    (folder / "items.jsonl").write_text("".join(line + "\n" for line in lines))
    return folder / "report.md"


def _label_problems(judge: str, labeled: Labeled) -> list[str]:
    """Only a duplicate topics label can be wrong in a way that the fields do not show."""
    if judge != "duplicate_topics":
        return []
    known = set(labeled.item.model_dump()["labels"])
    groups: list[list[str]] = labeled.label["groups"]
    bad = [g for g in groups if len(set(g)) < 2 or not set(g) <= known]
    found = [f"group {g} needs two or more labels from item.labels" for g in bad]
    seen = Counter(label for g in groups for label in set(g))
    found += [f"{label!r} is in more than one group" for label, n in seen.items() if n > 1]
    return found


def _label_type_problems(judge: str, label: dict[str, Any]) -> list[str]:
    """Each label field must have the type of the verdict field. Strict, so "false" is not a bool: the
    judge would never give it, and the item would count as a disagreement."""
    fields = SPECS[judge].verdict.model_fields
    found = []
    for f in LABEL_FIELDS[judge]:
        annotation = cast(Any, fields[f].annotation)  # a verdict field always has an annotation
        try:
            TypeAdapter(annotation).validate_python(label[f], strict=True)
        except ValidationError:
            found.append(f"label {f} must be {_type_name(annotation)}, not {label[f]!r}")
    return found


def _type_name(annotation: Any) -> str:
    return "true or false" if annotation is bool else "a list of lists of labels"


def _complete(label: dict | None, fields: tuple[str, ...]) -> bool:
    return isinstance(label, dict) and all(label.get(f) is not None for f in fields)


def _field_agrees(judge: str, o: Outcome) -> dict[str, bool]:
    return {f: o.verdict is not None and o.verdict.get(f) == o.label.get(f) for f in LABEL_FIELDS[judge]}


def _judge_pairs(o: Outcome) -> set[frozenset[str]]:
    return pairs(o.verdict["groups"]) if o.verdict else set()
