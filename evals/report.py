"""The raw results (DESIGN-M2a §7.1) and a short report.md. Slice 3 adds the full report of §7."""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from evals import EVALS_DIR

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
    provider_models: list[str] = field(default_factory=list)  # model IDs from the provider responses
    experiment_name: str = ""
    experiment_url: str = ""

    def metadata(self) -> dict:
        """The experiment metadata (§6, item 4). LangSmith adds the commit and the branch itself."""
        return {
            "run_id": self.run_id,
            "suite": self.suite,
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


def write_results(folder: Path, info: RunInfo, rows: list[RowResult]) -> None:
    """run.json, turns.jsonl, ai_calls.jsonl, scores.jsonl, and report.md. Simulated learners only."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "run.json").write_text(json.dumps(asdict(info), indent=2) + "\n")
    _jsonl(folder / "turns.jsonl", [_tagged(r, t) for r in rows for t in r.turns])
    _jsonl(folder / "ai_calls.jsonl", [_tagged(r, c) for r in rows for c in r.ai_calls])
    _jsonl(folder / "scores.jsonl", [_tagged(r, s) for r in rows for s in r.scores])
    (folder / "report.md").write_text(report(info, rows))


def report(info: RunInfo, rows: list[RowResult]) -> str:
    lines = [
        f"# Eval run {info.run_id}",
        "",
        f"- Commit: `{info.commit}` ({info.branch})",
        f"- Suite: `{info.suite}`",
        f"- Models: {_pairs(info.models)}",
        f"- Provider model IDs: {', '.join(info.provider_models) or 'none'}",
        f"- Prompt versions: {_pairs(info.prompt_versions)}",
        f"- Experiment: [{info.experiment_name}]({info.experiment_url})",
        "",
        "| Scenario | Answered turns | AI calls | Error |",
        "|---|---|---|---|",
    ]
    lines += [_row_line(r) for r in sorted(rows, key=lambda r: r.scenario)]
    return "\n".join(lines) + "\n"


def _row_line(r: RowResult) -> str:
    score = next((s["score"] for s in r.scores if s["key"] == "answered_turns"), None)
    shown = "no data" if score is None else f"{score:.0%}"
    error = r.error.splitlines()[0][:80].replace("|", "\\|") if r.error else ""
    return f"| {r.scenario} | {shown} | {len(r.ai_calls)} | {error} |"


def _pairs(values: dict[str, str]) -> str:
    return ", ".join(f"{k} `{v}`" for k, v in values.items())


def _tagged(r: RowResult, item: dict) -> dict:
    return {"scenario": r.scenario, "learner_id": r.learner_id} | item


def _jsonl(path: Path, items: list[dict]) -> None:
    path.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items))
