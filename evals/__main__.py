"""`python -m evals run | report | post | candidates` (DESIGN-M2a §2, §5.1, §7, §9.2, §13).

judge-check and compare come in later slices.
"""

import argparse
import asyncio
import os
import random
import secrets
import subprocess
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from langsmith import Client

from evals.candidates import add_candidates, fetch_question_calls
from evals.ci import Post, run_key
from evals.judges import SPECS
from evals.report import write_report
from evals.results import RESULTS_DIR, RunInfo, load_results, write_results
from evals.runner import SUITE_SPLITS, Run, eval_database_url
from german_practice.cli import open_practice
from german_practice.config import ROOT, Settings
from german_practice.prompts import Prompts

KINDS = ("check", "question", "why")


def main() -> None:
    parser = argparse.ArgumentParser(prog="evals", description="The eval harness of German Practice.")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="play a suite and record an experiment")
    run.add_argument("--suite", choices=sorted(SUITE_SPLITS), default="ci")
    remake = commands.add_parser("report", help="make report.md again from the raw results of a run, with no AI call")
    remake.add_argument("folder", type=Path, help="a run folder in evals/results/")
    post = commands.add_parser("post", help="post the report on the pull request and push the raw results")
    post.add_argument("folder", type=Path, help="a run folder in evals/results/")
    pick = commands.add_parser("candidates", help="add items from runs to a labeled set, with no AI call")
    pick.add_argument("judge", choices=sorted(SPECS))
    pick.add_argument("folders", type=Path, nargs="*", help="run folders; default: all in evals/results/")
    args = parser.parse_args()
    if args.command == "candidates":
        raise SystemExit(asyncio.run(add_labels(args.judge, args.folders)))
    if args.command == "report":
        raise SystemExit(remake_report(args.folder))
    if args.command == "post":
        Post(args.folder).post()
        return
    raise SystemExit(asyncio.run(run_suite(args.suite)))


async def run_suite(suite: str) -> int:
    """Return the exit code: 1 when a scenario failed. The files are written in both cases."""
    settings = replace(Settings.from_env(), database_url=eval_database_url())
    _check_keys(settings)
    client = _langsmith()
    info = _run_info(suite, settings)
    async with open_practice(settings) as (practice, _db):
        rows = await Run(suite, practice, client, info).play()
    folder = RESULTS_DIR / info.run_id
    write_results(folder, info, rows)
    path = write_report(folder, info, rows)
    failed = [r.scenario for r in rows if r.error]
    print(f"Report: {path}\nExperiment: {info.experiment_url}")
    if failed:
        print(f"Failed scenarios: {', '.join(failed)}")
    return 1 if failed else 0


def remake_report(folder: Path) -> int:
    """The metrics and the prices can change after a run. The raw results stay the same (§7.1)."""
    if not (folder / "run.json").is_file():
        print(f"No run.json in {folder}")
        return 1
    info, rows = load_results(folder)
    print(f"Report: {write_report(folder, info, rows)}")
    return 0


async def add_labels(judge: str, folders: list[Path]) -> int:
    folders = folders or sorted(p.parent for p in RESULTS_DIR.glob("*/run.json"))
    if not folders:
        print(f"No run folders in {RESULTS_DIR}")
        return 1
    added = await add_candidates(judge, folders, fetch_question_calls, random.Random())
    print(
        f"{judge}: {added.found} new candidates in {len(folders)} runs. "
        f"Added dev {added.added['dev']}, test {added.added['test']}. "
        f"Still missing: dev {added.missing['dev']}, test {added.missing['test']}."
    )
    return 0


def _check_keys(settings: Settings) -> None:
    missing = settings.missing_keys() + ([] if os.environ.get("LANGSMITH_API_KEY") else ["LANGSMITH_API_KEY"])
    if missing:
        raise SystemExit(f"Not set: {', '.join(missing)}. See .env.example.")


def _langsmith() -> Client:
    """A run needs LangSmith (§6). Stop before any AI call when it is not available."""
    client = Client()
    try:
        next(iter(client.list_datasets(limit=1)), None)
    except Exception as e:
        raise SystemExit(f"LangSmith is not available: {e!r}") from e
    return client


def _run_info(suite: str, settings: Settings) -> RunInfo:
    commit = _git("rev-parse", "HEAD")
    key = run_key()
    if key is None:
        print("A watched path has uncommitted changes, so the report has no code key and cannot pass the check.")
    started = datetime.now(UTC)
    prompts = Prompts.load(settings.prompts_dir)
    return RunInfo(
        # The random part keeps two runs that start in the same second from writing to the same folder.
        run_id=f"{started:%Y%m%d-%H%M%S}-{commit[:7]}-{secrets.token_hex(2)}",
        suite=suite,
        commit=commit,
        branch=_git("rev-parse", "--abbrev-ref", "HEAD"),
        started_at=started.isoformat(),
        models={k: getattr(settings, k).model for k in KINDS},
        prompt_versions={k: prompts[k].version for k in KINDS},
        code_key=key or "",
    )


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


if __name__ == "__main__":
    main()
