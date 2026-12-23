"""Baselines (DESIGN-M2a §8, §9.3): mark a run as a baseline, and find the baseline of a run.

A baseline is a LangSmith experiment with the metadata `baseline=true` and `baseline_commit`. The
runner finds the baseline of a run in git, by the first-parent history of `origin/main` (§8.1). The
report reads the raw results of the baseline from the local run folder or from the `eval-results`
branch, so it can compare the same metrics for an old run.
"""

import json
import subprocess
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol

from evals.ci import RESULTS_BRANCH, ROOT, run_key
from evals.dataset import DATASET
from evals.results import RESULTS_DIR, RUN_FILES, RowResult, RunInfo, load_results
from evals.sheet import SHEET

MAIN = "main"
REMOTE = "origin"
USE_RUN = "Run the evals on main, and label the run."


class Experiments(Protocol):
    """The part of the LangSmith client that the baselines use. The tests give a fake."""

    def has_dataset(self, *, dataset_name: str) -> bool: ...
    def list_projects(self, *, reference_dataset_name: str, metadata: dict[str, Any]) -> Any: ...
    def read_project(self, *, project_id: str) -> Any: ...
    def update_project(self, project_id: str, *, metadata: dict) -> Any: ...


@dataclass(frozen=True)
class Baseline:
    """The baseline that a run compares with. It goes to run.json as `baseline`."""

    run_id: str
    suite: str
    baseline_commit: str
    experiment_id: str
    experiment_name: str
    started_at: str

    def to_json(self) -> dict:
        return asdict(self)


def check_main(root: Path = ROOT) -> str | None:
    """The problem that stops a baseline, or None. A baseline needs `main` with no uncommitted changes."""
    if _git(root, "rev-parse", "--abbrev-ref", "HEAD") != MAIN:
        return "A baseline needs the branch main."
    if _git(root, "status", "--porcelain"):
        return "A baseline needs main with no uncommitted changes."
    return None


def list_baselines(client: Experiments, suite: str) -> list[Baseline]:
    """All baseline experiments of the suite on the dataset of the quality run. The first run makes the dataset, so
    before it there is no baseline: list_projects raises when the dataset does not exist."""
    if not client.has_dataset(dataset_name=DATASET):
        return []
    projects = client.list_projects(reference_dataset_name=DATASET, metadata={"baseline": True})
    found = []
    for p in projects:
        md = p.metadata or {}
        if md.get("baseline") is not True or md.get("suite") != suite or not md.get("baseline_commit"):
            continue
        started = p.start_time.isoformat() if p.start_time else ""
        found.append(Baseline(md.get("run_id", ""), suite, md["baseline_commit"], str(p.id), p.name, started))
    return found


def choose_baseline(baselines: list[Baseline], run_commit: str, root: Path = ROOT) -> Baseline | None:
    """The baseline of a run (§8.1). Start at the merge base of the run commit and `origin/main`, and go
    back along the first-parent history. The first commit that is the `baseline_commit` of a baseline
    wins. On that commit, the newest baseline wins. The order of the commits, not the time of the runs,
    selects the baseline."""
    fetch_main(root)
    base = _git(root, "merge-base", run_commit, f"{REMOTE}/{MAIN}", check=False)
    if not base or not baselines:
        return None
    by_commit: dict[str, list[Baseline]] = {}
    for b in baselines:
        by_commit.setdefault(b.baseline_commit, []).append(b)
    for commit in _git(root, "rev-list", "--first-parent", base).splitlines():
        if commit in by_commit:
            return max(by_commit[commit], key=lambda b: b.started_at)
    return None


def fetch_main(root: Path = ROOT) -> None:
    """An old local `main` must not give an old baseline. If the fetch fails, stop and show the cause."""
    result = _run(root, "fetch", "--quiet", REMOTE, f"+refs/heads/{MAIN}:refs/remotes/{REMOTE}/{MAIN}")
    if result.returncode != 0:
        raise SystemExit(f"Cannot fetch {REMOTE}/{MAIN} to find the baseline: {result.stderr.strip()}")


class BaselineMark:
    """`evals post <run folder> --baseline` (§8, item 2): mark the run of a merged pull request as a
    baseline, with no new run. Each of the four conditions must be true."""

    def __init__(self, folder: Path, client: Experiments, root: Path = ROOT):
        self.folder = folder
        self.client = client
        self.root = root
        if not (folder / "run.json").is_file():
            raise SystemExit(f"No run.json in {folder}")
        self.run = json.loads((folder / "run.json").read_text())

    def mark(self) -> str:
        """Mark the experiment and run.json. Return the baseline commit."""
        experiment_id = self._check()
        head = _git(self.root, "rev-parse", "HEAD")
        existing = self.client.read_project(project_id=experiment_id).metadata or {}
        self.client.update_project(experiment_id, metadata={**existing, "baseline": True, "baseline_commit": head})
        self.run["baseline_commit"] = head
        (self.folder / "run.json").write_text(json.dumps(self.run, indent=2) + "\n")
        return head

    def _check(self) -> str:
        """Return the experiment ID. Stop at the first condition that is false."""
        if problem := check_main(self.root):
            raise SystemExit(f"{problem} {USE_RUN}")
        key = self.run.get("code_key")
        if not key or key != run_key(self.root):
            raise SystemExit(f"The code key of the run is not the code key of HEAD. {USE_RUN}")
        if _run(self.root, "merge-base", "--is-ancestor", self.run["commit"], "HEAD").returncode != 0:
            raise SystemExit(f"The run commit is not an ancestor of HEAD. {USE_RUN}")
        experiment_id = experiment_id_of(self.run)
        if not experiment_id:
            raise SystemExit(f"The run has no experiment. {USE_RUN}")
        metadata = self.client.read_project(project_id=experiment_id).metadata or {}
        if metadata.get("baseline") is True:
            raise SystemExit(f"The experiment of the run is a baseline already, on {metadata.get('baseline_commit')}.")
        return experiment_id


def experiment_id_of(run: dict) -> str:
    """Runs before slice 5 have only the experiment link, which ends with the experiment ID."""
    if run.get("experiment_id"):
        return run["experiment_id"]
    url = run.get("experiment_url") or ""
    return url.rstrip("/").rsplit("/", 1)[-1] if "/projects/" in url else ""


def load_baseline(
    baseline: Baseline, root: Path = ROOT, results_dir: Path = RESULTS_DIR
) -> tuple[RunInfo, list[RowResult]] | None:
    """The raw results of the baseline: the local run folder, or else the `eval-results` branch.
    None when neither has them."""
    local = results_dir / baseline.run_id
    if baseline.run_id and (local / "run.json").is_file():
        return load_results(local)
    return _load_from_branch(baseline.run_id, root) if baseline.run_id else None


def comparison_url(info: RunInfo) -> str:
    """The LangSmith page that compares the run with its baseline, example by example."""
    if not (info.baseline and info.dataset_id and info.experiment_id and "/projects/" in info.experiment_url):
        return ""
    host = info.experiment_url.split("/projects/")[0]
    sessions = f"{info.baseline['experiment_id']},{info.experiment_id}"
    return f"{host}/datasets/{info.dataset_id}/compare?selectedSessions={sessions}"


def _load_from_branch(run_id: str, root: Path) -> tuple[RunInfo, list[RowResult]] | None:
    ref = f"{REMOTE}/{RESULTS_BRANCH}"
    _run(root, "fetch", "--quiet", REMOTE, f"+refs/heads/{RESULTS_BRANCH}:refs/remotes/{ref}")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name in (*RUN_FILES, SHEET):
            data = _file_on(root, ref, f"results/{run_id}/{name}")
            if data is not None:
                (folder / name).write_bytes(data)
            elif name != SHEET:  # a run from before the sheet has none
                return None
        return load_results(folder)


def _file_on(root: Path, ref: str, path: str) -> bytes | None:
    """Bytes, not text: a spreadsheet program can save the sheet in a different encoding."""
    result = subprocess.run(["git", "show", f"{ref}:{path}"], cwd=root, capture_output=True)
    return result.stdout if result.returncode == 0 else None


def _git(root: Path, *args: str, check: bool = True) -> str:
    result = _run(root, *args)
    if check and result.returncode != 0:
        raise SystemExit(f"git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout.strip() if result.returncode == 0 else ""


def _run(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
