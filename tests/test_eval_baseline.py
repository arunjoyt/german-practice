"""The baseline choice, `evals post --baseline`, and the comparison in the report (DESIGN-M2a §14, tests 8 and 9).

No AI call and no LangSmith: the git repos are local, and a fake stands in for the LangSmith client.
"""

import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from evals.baseline import (
    Baseline,
    BaselineMark,
    check_main,
    choose_baseline,
    comparison_url,
    experiment_id_of,
    list_baselines,
    load_baseline,
)
from evals.ci import ResultsBranch, code_key
from evals.dataset import DATASET
from evals.report import report
from evals.results import RowResult, RunInfo, write_results
from german_practice.prices import Prices
from tests.test_eval_ci import FILES, commit, git, make_repo

PRICES = Prices("2026-12-04", {})


class FakeExperiments:
    """The LangSmith projects of a dataset, with their metadata."""

    def __init__(self, *projects: SimpleNamespace):
        self.projects = {str(p.id): p for p in projects}
        self.listed: list[dict] = []

    def list_projects(self, *, reference_dataset_name: str, metadata: dict):
        self.listed.append({"dataset": reference_dataset_name, "metadata": metadata})
        return list(self.projects.values())

    def read_project(self, *, project_id: str):
        return self.projects[project_id]

    def update_project(self, project_id: str, *, metadata: dict):
        self.projects[project_id].metadata = metadata


def project(id: str, metadata: dict, start: str = "2026-12-08T10:00:00") -> SimpleNamespace:
    return SimpleNamespace(id=id, name=f"exp-{id}", metadata=metadata, start_time=datetime.fromisoformat(start))


def baseline(name: str, commit: str, started: str = "2026-12-08T10:00:00") -> Baseline:
    return Baseline(name, "scripted", commit, f"exp-{name}", f"scripted-{name}", started)


def head(root: Path, ref: str = "HEAD") -> str:
    return git(root, "rev-parse", ref)


def change(root: Path, message: str, path: str = "README.md") -> str:
    (root / path).write_text(f"{message}\n")
    commit(root, message)
    return head(root)


@pytest.fixture
def repo(tmp_path) -> Path:
    root = make_repo(tmp_path / "repo")
    bare = tmp_path / "remote.git"
    git(tmp_path, "init", "--quiet", "--bare", str(bare))
    git(root, "remote", "add", "origin", str(bare))
    git(root, "push", "--quiet", "origin", "main")
    return root


def merge_branch(root: Path, name: str) -> tuple[str, str]:
    """Merge a pull request branch into main with a merge commit. Return (branch commit, merge commit)."""
    git(root, "switch", "--quiet", "-c", name)
    branch = change(root, name)
    git(root, "switch", "--quiet", "main")
    git(root, "merge", "--quiet", "--no-ff", "-m", f"Merge {name}", name)
    git(root, "push", "--quiet", "origin", "main")
    return branch, head(root)


def start_branch(root: Path, name: str) -> str:
    """A pull request branch from main with one commit. Return its commit."""
    git(root, "switch", "--quiet", "-c", name)
    return change(root, name)


# The baseline choice (§8.1)


def test_a_baseline_on_the_merge_base(repo):
    base = head(repo)
    run = start_branch(repo, "pr")
    assert choose_baseline([baseline("b", base)], run, repo) == baseline("b", base)


def test_an_older_ancestor_baseline_when_the_merge_base_has_none(repo):
    first = head(repo)
    change(repo, "second")
    git(repo, "push", "--quiet", "origin", "main")
    run = start_branch(repo, "pr")
    assert choose_baseline([baseline("b", first)], run, repo) == baseline("b", first)


def test_a_newer_baseline_that_is_not_an_ancestor_is_not_used(repo):
    base = head(repo)
    run = start_branch(repo, "pr")
    git(repo, "switch", "--quiet", "main")
    newer = change(repo, "newer on main")
    git(repo, "push", "--quiet", "origin", "main")
    chosen = choose_baseline([baseline("old", base), baseline("new", newer, "2026-12-09T10:00:00")], run, repo)
    assert chosen == baseline("old", base)


def test_a_baseline_on_a_merged_branch_commit_is_not_on_the_first_parent_history(repo):
    branch_commit, _ = merge_branch(repo, "merged")
    run = start_branch(repo, "pr")
    assert choose_baseline([baseline("b", branch_commit)], run, repo) is None


def test_no_baseline(repo):
    run = start_branch(repo, "pr")
    assert choose_baseline([], run, repo) is None


def test_the_first_parent_order_wins_over_the_run_time(repo):
    """A pull request run marked after its merge can be older than a baseline on an earlier commit."""
    first = head(repo)
    _, merged = merge_branch(repo, "merged")
    run = start_branch(repo, "pr")
    older_run = baseline("pr-run", merged, "2026-12-01T10:00:00")
    newer_run = baseline("weekly", first, "2026-12-08T10:00:00")
    assert choose_baseline([newer_run, older_run], run, repo) == older_run


def test_the_newest_baseline_on_one_commit_wins(repo):
    base = head(repo)
    run = start_branch(repo, "pr")
    older, newer = baseline("a", base, "2026-12-01T10:00:00"), baseline("b", base, "2026-12-02T10:00:00")
    assert choose_baseline([newer, older], run, repo) == newer


def test_a_local_main_older_than_origin_main_gives_the_new_baseline(repo):
    old = head(repo)
    new = change(repo, "new on main")
    git(repo, "push", "--quiet", "origin", "main")
    run = start_branch(repo, "pr")
    # The local main and the remote-tracking ref are old. The fetch must update the remote-tracking ref.
    git(repo, "branch", "--force", "main", old)
    git(repo, "update-ref", "refs/remotes/origin/main", old)
    assert choose_baseline([baseline("old", old), baseline("new", new)], run, repo) == baseline("new", new)


def test_a_failed_fetch_stops(repo):
    run = start_branch(repo, "pr")
    git(repo, "remote", "set-url", "origin", str(repo.parent / "missing.git"))
    with pytest.raises(SystemExit, match="Cannot fetch origin/main"):
        choose_baseline([baseline("b", run)], run, repo)


def test_list_baselines_keeps_the_baselines_of_the_suite():
    experiments = FakeExperiments(
        project("1", {"baseline": True, "suite": "scripted", "baseline_commit": "c1", "run_id": "r1"}),
        project("2", {"baseline": True, "suite": "ai", "baseline_commit": "c2", "run_id": "r2"}),
        project("3", {"suite": "scripted", "run_id": "r3"}),
    )
    found = list_baselines(experiments, "scripted")
    assert [(b.run_id, b.baseline_commit, b.experiment_id) for b in found] == [("r1", "c1", "1")]
    assert experiments.listed == [{"dataset": DATASET, "metadata": {"baseline": True}}]


# `evals run --baseline` and `evals post --baseline` (§8)


def test_a_baseline_needs_main_with_no_changes(repo):
    assert check_main(repo) is None
    (repo / "README.md").write_text("changed\n")
    assert check_main(repo) == "A baseline needs main with no uncommitted changes."
    git(repo, "switch", "--quiet", "-c", "other")
    assert check_main(repo) == "A baseline needs the branch main."


def test_a_baseline_run_has_the_baseline_metadata():
    info = RunInfo("r", "scripted", "abc", "main", "2026-12-08", {}, {})
    assert "baseline" not in info.metadata()
    info.baseline_commit = "abc"
    assert info.metadata()["baseline"] is True and info.metadata()["baseline_commit"] == "abc"


@pytest.fixture
def merged_run(tmp_path, repo) -> tuple[Path, FakeExperiments]:
    """The run of a pull request, then its merge. The merge does not change a watched path."""
    git(repo, "switch", "--quiet", "-c", "pr")
    (repo / FILES["prompts"]).write_text("new prompt\n")
    commit(repo, "prompt")
    run_commit, key = head(repo), code_key(repo)
    git(repo, "switch", "--quiet", "main")
    git(repo, "merge", "--quiet", "--no-ff", "-m", "Merge pr", "pr")
    folder = tmp_path / "results" / "run-1"
    folder.mkdir(parents=True)
    url = "https://smith.example/o/org/projects/p/exp-1"
    (folder / "run.json").write_text(json.dumps({"commit": run_commit, "code_key": key, "experiment_url": url}))
    return folder, FakeExperiments(project("exp-1", {"suite": "scripted", "run_id": "run-1"}))


def test_post_marks_the_run_of_a_merged_pull_request(repo, merged_run):
    folder, experiments = merged_run
    assert BaselineMark(folder, experiments, repo).mark() == head(repo)
    metadata = experiments.projects["exp-1"].metadata
    assert metadata == {"suite": "scripted", "run_id": "run-1", "baseline": True, "baseline_commit": head(repo)}
    assert json.loads((folder / "run.json").read_text())["baseline_commit"] == head(repo)


def test_post_baseline_needs_main(repo, merged_run):
    folder, experiments = merged_run
    git(repo, "switch", "--quiet", "pr")
    with pytest.raises(SystemExit, match="needs the branch main.*evals run --baseline"):
        BaselineMark(folder, experiments, repo).mark()


def test_post_baseline_needs_no_uncommitted_changes(repo, merged_run):
    folder, experiments = merged_run
    (repo / "README.md").write_text("changed\n")
    with pytest.raises(SystemExit, match="no uncommitted changes"):
        BaselineMark(folder, experiments, repo).mark()


def test_post_baseline_needs_the_code_key_of_head(repo, merged_run):
    folder, experiments = merged_run
    change(repo, "another prompt", FILES["prompts"])
    with pytest.raises(SystemExit, match="code key of the run is not the code key of HEAD"):
        BaselineMark(folder, experiments, repo).mark()
    assert "baseline" not in experiments.projects["exp-1"].metadata


def test_post_baseline_needs_a_run_commit_that_is_an_ancestor(repo, merged_run):
    folder, experiments = merged_run
    # A commit with the same watched trees as HEAD, but not in its history.
    git(repo, "switch", "--quiet", "-c", "side")
    side = change(repo, "side")
    git(repo, "switch", "--quiet", "main")
    run = json.loads((folder / "run.json").read_text()) | {"commit": side}
    (folder / "run.json").write_text(json.dumps(run))
    with pytest.raises(SystemExit, match="not an ancestor of HEAD"):
        BaselineMark(folder, experiments, repo).mark()


def test_post_baseline_does_not_mark_a_baseline_again(repo, merged_run):
    folder, experiments = merged_run
    experiments.projects["exp-1"].metadata |= {"baseline": True, "baseline_commit": "abc"}
    with pytest.raises(SystemExit, match="a baseline already"):
        BaselineMark(folder, experiments, repo).mark()


def test_the_experiment_id_of_an_old_run_comes_from_its_link():
    assert experiment_id_of({"experiment_url": "https://smith.example/o/org/projects/p/abc-123"}) == "abc-123"
    assert experiment_id_of({"experiment_id": "x", "experiment_url": ""}) == "x"
    assert experiment_id_of({}) == ""


# The comparison in the report (§7, §8.2, §8.3)


def turn(seq: int, topic: str = "t") -> dict:
    return {
        "id": f"turn-{seq}",
        "seq": seq,
        "seeded": False,
        "result": "correct",
        "difficulty": "A1",
        "topic": topic,
        "type": "fill_gap",
        "source": "tutor",
        "prompt": f"Satz {seq} mit ___ Lücke.",
        "accepted_answers": ["x"],
        "answered_at": f"2026-12-08T10:{seq:02d}:00+00:00",
    }


def rows(tool_turns: int, model: str = "claude-haiku-5-5") -> list[RowResult]:
    """One scenario with 10 turns, of which `tool_turns` have a tool call."""
    turns = [turn(i, f"topic {i}") for i in range(1, 11)]
    calls = [
        {
            "id": i,
            "turn_id": t["id"],
            "kind": "question",
            "outcome": "ok",
            "model": "fake",
            "provider_model": model,
            "tool_calls": [{}],
        }
        for i, t in enumerate(turns[:tool_turns])
    ]
    return [RowResult("s", "learner", turns, calls, [])]


def run_info(run_id: str, provider_models: list[str], **fields) -> RunInfo:
    return RunInfo(run_id, "scripted", "abc1234", "pr", "2026-12-08", {}, {}, provider_models=provider_models, **fields)


BASE = Baseline("base", "scripted", "def5678", "exp-base", "scripted-def5678", "2026-12-07")


def test_the_report_shows_the_baseline_and_the_difference():
    info = run_info(
        "run",
        ["claude-haiku-5-5"],
        experiment_url="https://smith.example/o/org/projects/p/exp-run",
        experiment_id="exp-run",
        dataset_id="ds",
        baseline=BASE.to_json(),
    )
    text = report(info, rows(3), PRICES, (run_info("base", ["claude-haiku-5-5"]), rows(1)))
    assert "| Turns with a tool call | 30% | no data | less than 20% | 10% | +20.0 points | 3/10 |" in text
    assert "| Different topics in 30 questions | 10.0 | no data | 8 or more | 10.0 | +0.0 |" in text
    assert "- ⚠ Turns with a tool call: margin 5 points" in text
    assert "Different topics in 30 questions: margin" not in text
    compare = "https://smith.example/o/org/datasets/ds/compare?selectedSessions=exp-base,exp-run"
    assert f"- Baseline: run `base` on `def5678`, experiment scripted-def5678, [comparison]({compare})" in text
    assert "Model changed" not in text


def test_a_better_value_gives_no_warning():
    info = run_info("run", [], baseline=BASE.to_json())
    text = report(info, rows(0), PRICES, (run_info("base", []), rows(3)))
    assert "| Turns with a tool call | 0% | no data | less than 20% | 30% | -30.0 points |" in text
    assert "⚠" not in text


def test_the_report_shows_a_changed_model():
    info = run_info("run", ["claude-haiku-5-5-20261201"], baseline=BASE.to_json())
    text = report(info, rows(1, "claude-haiku-5-5-20261201"), PRICES, (run_info("base", ["claude-haiku-5-5"]), rows(1)))
    assert "> **Model changed.** Baseline: claude-haiku-5-5. This run: claude-haiku-5-5-20261201." in text


def test_the_report_with_no_baseline():
    text = report(run_info("run", []), rows(1), PRICES)
    assert "- Baseline: no baseline" in text
    assert "| Turns with a tool call | 10% | no data | less than 20% | no data | no data | 1/10 |" in text


def test_the_report_when_the_baseline_results_are_not_found():
    text = report(run_info("run", [], baseline=BASE.to_json()), rows(1), PRICES, None)
    assert "The raw results of the baseline are not found." in text


def test_the_baseline_results_come_from_the_results_branch(tmp_path, repo):
    folder = tmp_path / "posted" / "base"
    write_results(folder, run_info("base", ["claude-haiku-5-5"]), rows(2))
    ResultsBranch(repo).push(folder)
    empty = tmp_path / "local"  # no local run folder
    loaded = load_baseline(BASE, repo, empty)
    assert loaded is not None
    info, found = loaded
    assert info.run_id == "base" and len(found[0].ai_calls) == 2
    assert load_baseline(Baseline("missing", "scripted", "c", "e", "n", "t"), repo, empty) is None


def test_the_local_run_folder_comes_first(tmp_path, repo):
    write_results(tmp_path / "base", run_info("base", []), rows(4))
    loaded = load_baseline(BASE, repo, tmp_path)
    assert loaded is not None and len(loaded[1][0].ai_calls) == 4


def test_no_comparison_link_without_a_baseline():
    assert comparison_url(run_info("run", [], experiment_id="e", dataset_id="d")) == ""
