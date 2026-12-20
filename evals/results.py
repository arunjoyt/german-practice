"""The raw results of a run (DESIGN-M2a §7.1, DESIGN-M2b §4): written after the run, and read again to remake the
report."""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from evals import EVALS_DIR

RESULTS_DIR = EVALS_DIR / "results"  # not in git
RUN_FILES = ("run.json", "rows.jsonl")


class OldRun(Exception):
    """The run folder is from the `scripted` suite, before M2b. Its files have no rows.jsonl."""


@dataclass
class RunInfo:
    run_id: str
    suite: str
    commit: str
    branch: str
    started_at: str
    models: dict[str, str]  # call kind -> provider:model
    prompt_versions: dict[str, str]  # call kind -> version
    code_key: str = ""  # empty when a watched path had uncommitted changes (DESIGN-M2a §9.1)
    provider_models: list[str] = field(default_factory=list)  # model IDs from the provider responses
    experiment_name: str = ""
    experiment_url: str = ""
    experiment_id: str = ""
    dataset_id: str = ""
    baseline_commit: str = ""  # set when this run is a baseline (DESIGN-M2a §8)
    baseline: dict | None = None  # the baseline that the report compares with (evals.baseline.Baseline)

    def metadata(self) -> dict:
        """The experiment metadata. LangSmith adds the commit and the branch itself."""
        marked = {"baseline": True, "baseline_commit": self.baseline_commit} if self.baseline_commit else {}
        return {
            "run_id": self.run_id,
            "suite": self.suite,
            "code_key": self.code_key,
            "models": self.models,
            "prompt_versions": self.prompt_versions,
            "provider_models": self.provider_models,
        } | marked


@dataclass
class RowResult:
    """One example of one run, in plain data, so the files do not depend on the LangSmith types.

    `outputs` is empty when the row failed. For a question it has the outcome of the question call, the question,
    the failed question-check rules, and the AI calls.
    """

    id: str
    inputs: dict
    outputs: dict
    scores: list[dict]  # {"key", "score", "comment"}
    error: str | None = None

    @classmethod
    def from_langsmith(cls, row: Any) -> "RowResult":
        run, example = row["run"], row["example"]
        scores = [{"key": r.key, "score": r.score, "comment": r.comment} for r in row["evaluation_results"]["results"]]
        return cls(example.inputs["id"], dict(example.inputs), run.outputs or {}, scores, run.error)

    @property
    def outcome(self) -> str | None:
        """The outcome of the tutor call. None when the row failed before the call ended."""
        return self.outputs.get("outcome")

    @property
    def ai_calls(self) -> list[dict]:
        return self.outputs.get("ai_calls", [])

    def score(self, key: str) -> float | None:
        return next((s["score"] for s in self.scores if s["key"] == key), None)


def write_results(folder: Path, info: RunInfo, rows: list[RowResult]) -> None:
    """run.json, and rows.jsonl with one line for each row."""
    folder.mkdir(parents=True, exist_ok=True)
    errors = [{"id": r.id, "error": r.error} for r in rows if r.error]
    (folder / "run.json").write_text(json.dumps(asdict(info) | {"errors": errors}, indent=2) + "\n")
    lines = [json.dumps(asdict(r), ensure_ascii=False) + "\n" for r in rows]
    (folder / "rows.jsonl").write_text("".join(lines))


def load_results(folder: Path) -> tuple[RunInfo, list[RowResult]]:
    """Read the files of write_results. Raise OldRun for a run of the `scripted` suite."""
    if not (folder / "rows.jsonl").is_file():
        raise OldRun(f"{folder} has no rows.jsonl. It is a run of the scripted suite, from before M2b.")
    run = json.loads((folder / "run.json").read_text())
    del run["errors"]  # the rows have their errors
    rows = [RowResult(**json.loads(line)) for line in (folder / "rows.jsonl").read_text().splitlines() if line]
    return RunInfo(**run), sorted(rows, key=lambda r: r.id)
