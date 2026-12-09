"""The judges in an eval run (DESIGN-M2b §2): the row evaluator of the duplicate topics judge, and the
state of the judge from its newest `test` check."""

from dataclasses import asdict
from typing import Any, Protocol

from langsmith.utils import LangSmithNotFoundError

from evals.duplicates import DUPLICATE_TOPICS, JUDGE, topic_labels
from evals.judge_check import dataset_name
from evals.judges import Judge, TopicList
from evals.metrics import Transcript


class Experiments(Protocol):
    def list_projects(self, *, reference_dataset_name: str, metadata: dict[str, Any]) -> Any: ...


class RunJudges:
    """Scores each row with the duplicate topics judge, and keeps each call for the raw results."""

    def __init__(self, judge: Judge, key: str):
        self.judge = judge
        self.key = key
        self.calls: dict[str, dict] = {}  # learner_id -> the judge call (§4)

    async def duplicate_topics(self, inputs: dict, outputs: dict | None) -> dict:
        """The row evaluator. aevaluate needs a coroutine function, not a callable object."""
        if not outputs:
            return {"key": JUDGE, "score": None, "comment": "the scenario failed"}
        call = await self._call(TopicList(labels=topic_labels(outputs["turns"])))
        self.calls[outputs["learner_id"]] = call
        if call["verdict"] is None:
            return {"key": JUDGE, "score": None, "comment": "the judge call failed"}
        return DUPLICATE_TOPICS.result(Transcript(outputs["turns"], [], [call]))

    def failed(self) -> list[dict]:
        return [c for c in self.calls.values() if c["verdict"] is None]

    async def _call(self, item: TopicList) -> dict:
        call: dict[str, Any] = {"judge": JUDGE, "judge_key": self.key, "input": item.model_dump()}
        try:
            result = await self.judge.score(item)
        except Exception as e:  # a failed call gives "no data", not a failed scenario (§2.4)
            return call | {"verdict": None, "error": repr(e)}
        usage = {k: v for k, v in asdict(result).items() if k != "verdict"}
        return call | {"verdict": result.verdict.model_dump(), "error": None} | usage


def judge_state(client: Experiments, key: str) -> dict:
    """The state of the newest `test` check with the same judge key (§2.5). Not tested when there is none."""
    wanted = {"split": "test", "judge_key": key}
    try:
        projects = list(client.list_projects(reference_dataset_name=dataset_name(JUDGE), metadata=wanted))
    except LangSmithNotFoundError:
        projects = []  # no judge-check has made the dataset yet
    checks = [p for p in projects if _is_check(p.metadata or {}, key)]
    if not checks:
        return {"judge_key": key, "state": "not tested", "experiment": None}
    newest = max(checks, key=lambda p: p.start_time)
    md = newest.metadata
    return {
        "judge_key": key,
        "state": md["state"],
        "agreement": md.get("agreement"),
        "low": md.get("low"),
        "high": md.get("high"),
        "experiment": newest.name,
    }


def _is_check(md: dict, key: str) -> bool:
    return md.get("split") == "test" and md.get("judge_key") == key and bool(md.get("state"))
