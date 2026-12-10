"""The code key, the report comment check, and `evals post` (DESIGN-M2a §9).

Standard library only: `evals.yml` runs `python -m evals.ci check` with no install step and no secrets.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# The paths that evals.yml watches, in the order of the §9 table. Keep the two lists the same.
WATCHED_PATHS = ("prompts", "config", "src/german_practice", "evals", "data", "migrations", "uv.lock")
RESULTS_BRANCH = "eval-results"
WORKFLOW = "evals.yml"
TRUSTED_AUTHORS = {"OWNER", "COLLABORATOR"}  # GitHub author_association values (§9.2)
PR_SUITE = "scripted"  # the suite whose report a pull request needs (DESIGN-M2b §2.9)
MARKER = re.compile(r"<!-- evals-report code-key=(?P<key>\S+) suite=(?P<suite>\S+) profile=(?P<profile>\S+) -->")


def code_key(root: Path = ROOT, commit: str = "HEAD") -> str:
    """The SHA-256 of the git object IDs of the watched paths (§9.1). A missing path counts as empty."""
    ids = [_git(root, "rev-parse", "--verify", "--quiet", f"{commit}:{p}", check=False) for p in WATCHED_PATHS]
    return hashlib.sha256("\n".join(ids).encode()).hexdigest()


def run_key(root: Path = ROOT) -> str | None:
    """The code key of a run, or None when a watched path has uncommitted or untracked changes."""
    if _git(root, "status", "--porcelain", "--untracked-files=all", "--", *WATCHED_PATHS):
        return None
    return code_key(root)


def marker(key: str, suite: str, profile: str) -> str:
    return f"<!-- evals-report code-key={key} suite={suite} profile={profile} -->"


@dataclass
class CheckResult:
    passed: bool
    message: str
    url: str = ""

    def summary(self) -> str:
        """The text for the job summary of evals.yml."""
        link = f"\n\n[The report comment]({self.url})" if self.url else ""
        return f"## Eval report\n\n{'Passed' if self.passed else 'Failed'}: {self.message}{link}\n"


def check_report(comments: list[dict], key: str) -> CheckResult:
    """The newest `scripted` report comment from a trusted author must have the code key of the head commit (§9)."""
    report = newest_report(comments)
    if report is None:
        return CheckResult(False, f"the pull request has no `{PR_SUITE}` eval report. Run the evals and `evals post`.")
    found = MARKER.search(report["body"])
    assert found is not None
    if found["key"] != key:
        found_key = found["key"][:12]
        message = f"the newest `{PR_SUITE}` eval report is for code key `{found_key}`, not `{key[:12]}`. Run the evals."
        return CheckResult(False, message, report["html_url"])
    return CheckResult(True, f"the newest `{PR_SUITE}` eval report has the code key `{key[:12]}`.", report["html_url"])


def newest_report(comments: list[dict]) -> dict | None:
    """GitHub lists the comments from old to new. A comment from any other author or suite does not count."""
    trusted = [c for c in comments if c["author_association"] in TRUSTED_AUTHORS]
    reports = [c for c in trusted if _suite(c["body"] or "") == PR_SUITE]
    return reports[-1] if reports else None


def _suite(body: str) -> str | None:
    found = MARKER.search(body)
    return found["suite"] if found else None


class ResultsBranch:
    """Adds a run folder to `results/<run-id>/` on the orphan branch `eval-results` (§9.4).

    It builds the commit with a temporary index, so the working tree and the current branch do not change.
    """

    def __init__(self, root: Path = ROOT, remote: str = "origin"):
        self.root = root
        self.remote = remote

    def push(self, folder: Path) -> bool:
        """Return False when the branch already has the same files for this run."""
        parent = self._fetch()
        tree = self._tree(parent, folder)
        if parent and tree == _git(self.root, "rev-parse", f"{parent}^{{tree}}"):
            return False
        parents = ["-p", parent] if parent else []
        message = f"Add the eval results of run {folder.name}"
        commit = _git(self.root, "commit-tree", tree, *parents, "-m", message)
        _git(self.root, "push", "--quiet", self.remote, f"{commit}:refs/heads/{RESULTS_BRANCH}")
        return True

    def _fetch(self) -> str | None:
        """The newest commit of the branch on the remote, or None before the first post."""
        if not _git(self.root, "ls-remote", "--heads", self.remote, RESULTS_BRANCH):
            return None
        _git(self.root, "fetch", "--quiet", self.remote, f"refs/heads/{RESULTS_BRANCH}")
        return _git(self.root, "rev-parse", "FETCH_HEAD")

    def _tree(self, parent: str | None, folder: Path) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            env = os.environ | {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
            _git(self.root, "read-tree", *([parent] if parent else ["--empty"]), env=env)
            for path in sorted(p for p in folder.iterdir() if p.is_file()):
                blob = _git(self.root, "hash-object", "-w", str(path))
                entry = f"100644,{blob},results/{folder.name}/{path.name}"
                _git(self.root, "update-index", "--add", "--cacheinfo", entry, env=env)
            return _git(self.root, "write-tree", env=env)


class Post:
    """`evals post <run folder>` (§9.2): comment on the pull request, push the results, check again."""

    def __init__(self, folder: Path, root: Path = ROOT):
        self.folder = folder
        self.root = root
        if not (folder / "run.json").is_file():
            raise SystemExit(f"No run.json in {folder}")
        self.run = json.loads((folder / "run.json").read_text())

    def post(self) -> None:
        self._check_key()
        branch = _git(self.root, "rev-parse", "--abbrev-ref", "HEAD")
        on_main = branch == "main"
        number = None if on_main else self._pull_request()
        if number is not None:
            self._comment(number)
        pushed = ResultsBranch(self.root).push(self.folder)
        print(f"Results: {'pushed to' if pushed else 'already on'} {RESULTS_BRANCH}")
        if number is not None:
            self._rerun_check(branch)

    def _check_key(self) -> None:
        key = self.run.get("code_key")
        if not key:
            raise SystemExit("The run has no code key: a watched path had uncommitted changes. Commit, then run again.")
        if key != run_key(self.root):
            raise SystemExit("The code changed after the run, so its report cannot pass the check. Run again.")

    def _pull_request(self) -> int:
        number = _gh(self.root, "pr", "view", "--json", "number", "--jq", ".number", check=False)
        if not number:
            raise SystemExit("The branch has no pull request. Open one, then post again.")
        return int(number)

    def _comment(self, number: int) -> None:
        head = marker(self.run["code_key"], self.run["suite"], self.run.get("profile", "anthropic"))
        body = f"{head}\n{(self.folder / 'report.md').read_text()}"
        print(f"Comment: {_gh(self.root, 'pr', 'comment', str(number), '--body-file', '-', input=body)}")

    def _rerun_check(self, branch: str) -> None:
        """A rerun reads the comments again. A run that is in progress reads them when it starts."""
        query = [
            "--workflow",
            WORKFLOW,
            "--branch",
            branch,
            "--limit",
            "1",
            "--json",
            "databaseId",
            "--jq",
            ".[].databaseId",
        ]
        run_id = _gh(self.root, "run", "list", *query, check=False)
        if not run_id:
            print(f"No {WORKFLOW} run on {branch} yet. The next push starts one.")
            return
        result = subprocess.run(["gh", "run", "rerun", run_id], cwd=self.root, capture_output=True, text=True)
        print(f"Check: started {WORKFLOW} again" if result.returncode == 0 else f"Check: {result.stderr.strip()}")


def main() -> None:
    """`python -m evals.ci check --pr <n> --repo <owner/name>`: the step of evals.yml."""
    parser = argparse.ArgumentParser(prog="evals.ci")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="check that the pull request has a report for its head commit")
    check.add_argument("--pr", type=int, required=True)
    check.add_argument("--repo", required=True)
    args = parser.parse_args()
    result = check_report(_comments(args.repo, args.pr), code_key())
    print(result.summary())
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a") as f:
            f.write(result.summary())
    raise SystemExit(0 if result.passed else 1)


def _comments(repo: str, number: int) -> list[dict]:
    lines = _gh(ROOT, "api", "--paginate", f"repos/{repo}/issues/{number}/comments", "--jq", ".[]")
    return [json.loads(line) for line in lines.splitlines() if line]


def _gh(root: Path, *args: str, check: bool = True, input: str | None = None) -> str:
    return _run(root, ["gh", *args], check=check, input=input)


def _git(root: Path, *args: str, check: bool = True, env: dict | None = None) -> str:
    return _run(root, ["git", *args], check=check, env=env)


def _run(root: Path, command: list[str], check: bool, input: str | None = None, env: dict | None = None) -> str:
    result = subprocess.run(command, cwd=root, capture_output=True, text=True, input=input, env=env)
    if check and result.returncode != 0:
        raise SystemExit(f"{' '.join(command[:3])} failed: {result.stderr.strip()}")
    return result.stdout.strip() if result.returncode == 0 else ""


if __name__ == "__main__":
    main()
