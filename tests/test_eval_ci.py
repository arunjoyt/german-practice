"""The code key, the report comment check, and the results branch (DESIGN-M2a §14, tests 11 and 12)."""

import re
import subprocess
from pathlib import Path

import pytest

from evals.ci import RESULTS_BRANCH, ROOT, WATCHED_PATHS, ResultsBranch, check_report, code_key, marker, run_key

FILES = {
    "prompts": "prompts/question.md",
    "config": "config/models.toml",
    "src/german_practice": "src/german_practice/tutor.py",
    "evals": "evals/runner.py",
    "data": "data/starter_questions.yaml",
    "migrations": "migrations/001_init.sql",
    "uv.lock": "uv.lock",
}


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout.strip()


def make_repo(root: Path) -> Path:
    root.mkdir()
    git(root, "init", "--quiet", "--initial-branch=main")
    # The CI runner has no git identity, and ResultsBranch makes its commits with the identity of the repo.
    git(root, "config", "user.name", "test")
    git(root, "config", "user.email", "test@example.com")
    for path in [*FILES.values(), "README.md"]:
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(f"{path}\n")
    commit(root, "first")
    return root


def commit(root: Path, message: str) -> None:
    git(root, "add", "--all")
    git(root, "commit", "--quiet", "-m", message)


@pytest.fixture
def repo(tmp_path) -> Path:
    return make_repo(tmp_path / "repo")


def test_the_watched_paths_are_the_paths_of_evals_yml():
    workflow = (ROOT / ".github/workflows/evals.yml").read_text()
    paths = [p.removesuffix("/**") for p in re.findall(r'^\s+- "(.+)"$', workflow, re.MULTILINE)]
    assert tuple(paths) == WATCHED_PATHS
    assert set(FILES) == set(WATCHED_PATHS)


def test_the_same_trees_give_the_same_key(repo, tmp_path):
    other = make_repo(tmp_path / "other")
    assert code_key(repo) == code_key(other)
    assert run_key(repo) == code_key(repo)


def test_a_change_outside_the_watched_paths_keeps_the_key(repo):
    before = code_key(repo)
    (repo / "README.md").write_text("changed\n")
    commit(repo, "readme")
    assert code_key(repo) == before


@pytest.mark.parametrize("path", WATCHED_PATHS)
def test_a_change_in_each_watched_path_gives_a_new_key(repo, path):
    before = code_key(repo)
    (repo / FILES[path]).write_text("changed\n")
    commit(repo, "change")
    assert code_key(repo) != before
    assert code_key(repo, "HEAD~1") == before


def test_uncommitted_changes_give_no_key(repo):
    (repo / FILES["prompts"]).write_text("changed\n")
    assert run_key(repo) is None


def test_an_untracked_file_in_a_watched_path_gives_no_key(repo):
    (repo / "evals/new.py").write_text("x = 1\n")
    assert run_key(repo) is None


def test_uncommitted_changes_outside_the_watched_paths_keep_the_key(repo):
    (repo / "README.md").write_text("changed\n")
    assert run_key(repo) == code_key(repo)


KEY = "a" * 64
OLD = "b" * 64


def comment(key: str, author: str = "OWNER", n: int = 1, suite: str = "scripted") -> dict:
    body = f"{marker(key, suite, 'anthropic')}\n# Eval run"
    return {"body": body, "author_association": author, "html_url": f"https://github.com/c/{n}"}


def test_a_report_with_the_key_passes():
    result = check_report([comment(KEY)], KEY)
    assert result.passed
    assert result.url == "https://github.com/c/1"


def test_no_report_fails():
    other = {"body": "Looks good", "author_association": "OWNER", "html_url": "x"}
    assert not check_report([other], KEY).passed
    assert not check_report([], KEY).passed


def test_the_newest_report_wins():
    assert check_report([comment(OLD, n=1), comment(KEY, n=2)], KEY).passed
    result = check_report([comment(KEY, n=1), comment(OLD, n=2)], KEY)
    assert not result.passed
    assert result.url == "https://github.com/c/2"


def test_only_a_scripted_report_counts():
    assert not check_report([comment(KEY, suite="ai")], KEY).passed
    # A newer ai report does not hide the scripted report.
    assert check_report([comment(KEY), comment(OLD, suite="ai", n=2)], KEY).passed


def test_a_collaborator_report_counts():
    assert check_report([comment(KEY, author="COLLABORATOR")], KEY).passed


@pytest.mark.parametrize("author", ["CONTRIBUTOR", "NONE", "FIRST_TIME_CONTRIBUTOR"])
def test_a_report_from_another_author_fails(author):
    assert not check_report([comment(KEY, author=author)], KEY).passed
    # It also does not hide an older report from the owner.
    assert check_report([comment(KEY), comment(OLD, author=author, n=2)], KEY).passed


@pytest.fixture
def remote(tmp_path, repo) -> Path:
    bare = tmp_path / "remote.git"
    git(tmp_path, "init", "--quiet", "--bare", str(bare))
    git(repo, "remote", "add", "origin", str(bare))
    return bare


def run_folder(tmp_path: Path, run_id: str) -> Path:
    folder = tmp_path / "results" / run_id
    folder.mkdir(parents=True)
    (folder / "run.json").write_text("{}\n")
    (folder / "report.md").write_text(f"# Eval run {run_id}\n")
    return folder


def test_the_results_branch_is_an_orphan_branch_with_each_run(tmp_path, repo, remote):
    branch = ResultsBranch(repo)
    assert branch.push(run_folder(tmp_path, "run-1"))
    assert branch.push(run_folder(tmp_path, "run-2"))
    files = git(remote, "ls-tree", "-r", "--name-only", RESULTS_BRANCH).splitlines()
    assert files == [
        "results/run-1/report.md",
        "results/run-1/run.json",
        "results/run-2/report.md",
        "results/run-2/run.json",
    ]
    assert git(remote, "rev-list", "--count", RESULTS_BRANCH) == "2"
    assert git(repo, "status", "--porcelain") == ""


def test_a_second_push_of_the_same_run_makes_no_commit(tmp_path, repo, remote):
    branch = ResultsBranch(repo)
    folder = run_folder(tmp_path, "run-1")
    assert branch.push(folder)
    assert not branch.push(folder)
    assert git(remote, "rev-list", "--count", RESULTS_BRANCH) == "1"
