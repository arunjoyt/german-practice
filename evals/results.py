"""The raw results of a run (DESIGN-M2a §7.1): written after the run, and read again to remake the report."""

import json
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from evals import EVALS_DIR
from evals.metrics import Transcript

RESULTS_DIR = EVALS_DIR / "results"  # not in git


@dataclass
class RunInfo:
    run_id: str
    suite: str
    commit: str
    branch: str
    started_at: str
    models: dict[str, str]  # call kind -> provider:model
    prompt_versions: dict[str, str]  # call kind -> version
    code_key: str = ""  # empty when a watched path had uncommitted changes (§9.1)
    profile: str = "anthropic"  # the model profiles come in slice 7 (§10)
    provider_models: list[str] = field(default_factory=list)  # model IDs from the provider responses
    experiment_name: str = ""
    experiment_url: str = ""

    def metadata(self) -> dict:
        """The experiment metadata (§6, item 4). LangSmith adds the commit and the branch itself."""
        return {
            "run_id": self.run_id,
            "suite": self.suite,
            "profile": self.profile,
            "code_key": self.code_key,
            "models": self.models,
            "prompt_versions": self.prompt_versions,
            "provider_models": self.provider_models,
        }


@dataclass
class RowResult:
    """One scenario of one run, in plain data, so the files do not depend on the LangSmith types."""

    scenario: str
    learner_id: str | None
    turns: list[dict]
    ai_calls: list[dict]
    scores: list[dict]  # {"key", "score", "comment"}
    error: str | None = None

    @classmethod
    def from_langsmith(cls, row: Any) -> "RowResult":
        run, example = row["run"], row["example"]
        outputs = run.outputs or {}
        scores = [{"key": r.key, "score": r.score, "comment": r.comment} for r in row["evaluation_results"]["results"]]
        return cls(
            scenario=example.inputs["id"],
            learner_id=outputs.get("learner_id"),
            turns=outputs.get("turns", []),
            ai_calls=outputs.get("ai_calls", []),
            scores=scores,
            error=run.error,
        )

    def transcript(self) -> Transcript:
        return Transcript(self.turns, self.ai_calls)

    def score(self, key: str) -> float | None:
        return next((s["score"] for s in self.scores if s["key"] == key), None)


def write_results(folder: Path, info: RunInfo, rows: list[RowResult]) -> None:
    """run.json, turns.jsonl, ai_calls.jsonl, and scores.jsonl. Simulated learners only."""
    folder.mkdir(parents=True, exist_ok=True)
    errors = {r.scenario: r.error for r in rows if r.error}
    (folder / "run.json").write_text(json.dumps(asdict(info) | {"errors": errors}, indent=2) + "\n")
    _jsonl(folder / "turns.jsonl", [_tagged(r, t) for r in rows for t in r.turns])
    _jsonl(folder / "ai_calls.jsonl", [_tagged(r, c) for r in rows for c in r.ai_calls])
    _jsonl(folder / "scores.jsonl", [_tagged(r, s) for r in rows for s in r.scores])


def load_results(folder: Path) -> tuple[RunInfo, list[RowResult]]:
    """Read the files of write_results. Each scenario has scores, also a scenario that failed."""
    run = json.loads((folder / "run.json").read_text())
    errors: dict[str, str] = run.pop("errors", {})
    parts: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    learners: dict[str, str | None] = {}
    for name in ("turns", "ai_calls", "scores"):
        for item in _read_jsonl(folder / f"{name}.jsonl"):
            scenario = item.pop("scenario")
            learners[scenario] = item["learner_id"]
            if name == "scores":
                del item["learner_id"]  # the turns and the AI calls have their own learner_id
            parts[scenario][name].append(item)
    for scenario in errors:
        learners.setdefault(scenario, None)
    rows = [
        RowResult(s, learners[s], parts[s]["turns"], parts[s]["ai_calls"], parts[s]["scores"], errors.get(s))
        for s in sorted(learners)
    ]
    _mark_seeded(rows)
    return RunInfo(**run), rows


def _mark_seeded(rows: list[RowResult]) -> None:
    """Runs before slice 3 have no `seeded` field. Their seeded turns are the turns with no persona_rule."""
    for r in rows:
        for t in r.turns:
            t.setdefault("seeded", "persona_rule" not in t)


def _tagged(r: RowResult, item: dict) -> dict:
    return {"scenario": r.scenario, "learner_id": r.learner_id} | item


def _jsonl(path: Path, items: list[dict]) -> None:
    path.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items))


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]
