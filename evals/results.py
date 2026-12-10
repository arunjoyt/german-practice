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
    learner_model: str = ""  # the AI learner model; empty when the suite has no AI scenario
    provider_models: list[str] = field(default_factory=list)  # model IDs from the provider responses
    experiment_name: str = ""
    experiment_url: str = ""
    experiment_id: str = ""
    dataset_id: str = ""
    baseline_commit: str = ""  # set when this run is a baseline (§8)
    baseline: dict | None = None  # the baseline that the report compares with (evals.baseline.Baseline)
    judges: dict[str, dict] = field(default_factory=dict)  # judge -> its test state (DESIGN-M2b §2.5)

    def metadata(self) -> dict:
        """The experiment metadata (§6, item 4). LangSmith adds the commit and the branch itself."""
        marked = {"baseline": True, "baseline_commit": self.baseline_commit} if self.baseline_commit else {}
        return {
            "run_id": self.run_id,
            "suite": self.suite,
            "learner_model": self.learner_model,
            "code_key": self.code_key,
            "models": self.models,
            "prompt_versions": self.prompt_versions,
            "provider_models": self.provider_models,
        } | marked


@dataclass
class RowResult:
    """One scenario of one run, in plain data, so the files do not depend on the LangSmith types."""

    scenario: str
    learner_id: str | None
    turns: list[dict]
    ai_calls: list[dict]
    scores: list[dict]  # {"key", "score", "comment"}
    error: str | None = None
    judge_calls: list[dict] = field(default_factory=list)  # DESIGN-M2b §4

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
        return Transcript(self.turns, self.ai_calls, self.judge_calls)

    def score(self, key: str) -> float | None:
        return next((s["score"] for s in self.scores if s["key"] == key), None)


def write_results(folder: Path, info: RunInfo, rows: list[RowResult]) -> None:
    """run.json, turns.jsonl, ai_calls.jsonl, scores.jsonl, and judges.jsonl. Simulated learners only.
    A scenario of the `ai` suite has a row for each repetition, so the learner ID tells the rows apart."""
    folder.mkdir(parents=True, exist_ok=True)
    errors = [{"scenario": r.scenario, "learner_id": r.learner_id, "error": r.error} for r in rows if r.error]
    (folder / "run.json").write_text(json.dumps(asdict(info) | {"errors": errors}, indent=2) + "\n")
    _jsonl(folder / "turns.jsonl", [_tagged(r, t) for r in rows for t in r.turns])
    _jsonl(folder / "ai_calls.jsonl", [_tagged(r, c) for r in rows for c in r.ai_calls])
    _jsonl(folder / "scores.jsonl", [_tagged(r, s) for r in rows for s in r.scores])
    _jsonl(folder / "judges.jsonl", [_tagged(r, c) for r in rows for c in r.judge_calls])


def load_results(folder: Path) -> tuple[RunInfo, list[RowResult]]:
    """Read the files of write_results. Each row has scores, also a row that failed."""
    run = json.loads((folder / "run.json").read_text())
    errors = _errors(run.pop("errors", []))
    run.pop("profile", None)  # runs before slice 7 have a model profile
    parts: dict[tuple[str, str | None], dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for name in ("turns", "ai_calls", "scores", "judges"):
        for item in _read_jsonl(folder / f"{name}.jsonl"):
            key = (item.pop("scenario"), item["learner_id"])
            if name in ("scores", "judges"):
                del item["learner_id"]  # the turns and the AI calls have their own learner_id
            parts[key][name].append(item)
    error_of = {(e["scenario"], e["learner_id"]): e["error"] for e in errors if e["learner_id"]}
    rows = [
        RowResult(s, lid, p["turns"], p["ai_calls"], p["scores"], error_of.get((s, lid)), p["judges"])
        for (s, lid), p in parts.items()
        if lid is not None
    ]
    rows += _rows_with_no_learner([e for e in errors if not e["learner_id"]], parts)
    rows.sort(key=lambda r: (r.scenario, r.learner_id or ""))
    _mark_seeded(rows)
    return RunInfo(**run), rows


def _rows_with_no_learner(errors: list[dict], parts: dict) -> list[RowResult]:
    """Rows that failed before the learner existed. They have only scores, and the repetitions of one
    scenario wrote their scores one after the other, so each row gets an equal part."""
    rows = []
    for scenario in dict.fromkeys(e["scenario"] for e in errors):
        failed = [e for e in errors if e["scenario"] == scenario]
        scores = parts.get((scenario, None), {}).get("scores", [])
        size = len(scores) // len(failed)
        for i, e in enumerate(failed):
            rows.append(RowResult(scenario, None, [], [], scores[i * size : (i + 1) * size], e["error"]))
    return rows


def _errors(saved: list[dict] | dict[str, str]) -> list[dict]:
    """Runs before slice 7 keep the errors as a map from the scenario to the error, with one row each."""
    if isinstance(saved, dict):
        return [{"scenario": s, "learner_id": None, "error": e} for s, e in saved.items()]
    return saved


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
    """Runs before DESIGN-M2b have no judges.jsonl."""
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line]
