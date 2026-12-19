"""`python -m evals run | report | post | judge-check` (DESIGN-M2a §2, §5.1, §7, §8, §9.2, DESIGN-M4c §2.7)."""

import argparse
import asyncio
import os
import secrets
import subprocess
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from langsmith import Client

from evals.baseline import Baseline, BaselineMark, check_main, choose_baseline, list_baselines, load_baseline
from evals.ci import Post, run_key
from evals.judge_check import DatasetNotReady, JudgeCheck, LabeledSet, write_check
from evals.judge_report import JudgeReport
from evals.judges import SPECS, JudgeConfig, load_judges
from evals.labels import SPLITS
from evals.report import write_report
from evals.results import RESULTS_DIR, RunInfo, load_results, write_results
from evals.runner import SUITES, Run, eval_database_url
from german_practice.app import open_practice
from german_practice.config import PROVIDER_KEYS, ROOT, Settings
from german_practice.prices import Prices
from german_practice.prompts import Prompts

KINDS = ("check", "question")


def main() -> None:
    parser = argparse.ArgumentParser(prog="evals", description="The eval harness of German Practice.")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="play a suite and record an experiment")
    run.add_argument("--suite", choices=SUITES, default="scripted")
    run.add_argument("--baseline", action="store_true", help="make the run a baseline; only on main")
    remake = commands.add_parser("report", help="make report.md again from the raw results of a run, with no AI call")
    remake.add_argument("folder", type=Path, help="a run folder in evals/results/")
    post = commands.add_parser("post", help="post the report on the pull request and push the raw results")
    post.add_argument("folder", type=Path, help="a run folder in evals/results/")
    post.add_argument("--baseline", action="store_true", help="mark the run of a merged pull request as a baseline")
    check = commands.add_parser("judge-check", help="compare the judges with the labels of one split")
    check.add_argument("judges", choices=sorted(SPECS), nargs="*", help="default: all judges")
    check.add_argument("--split", choices=SPLITS, default="dev", help="use test only for a finished prompt")
    check.add_argument("--baseline", action="store_true", help="make each check a baseline; only test, on main")
    args = parser.parse_args()
    if args.command == "judge-check":
        names = list(dict.fromkeys(args.judges or sorted(SPECS)))  # a name given twice runs once
        raise SystemExit(asyncio.run(check_judges(names, args.split, args.baseline)))
    if args.command == "report":
        raise SystemExit(remake_report(args.folder))
    if args.command == "post":
        if args.baseline:
            mark_baseline(args.folder)
        Post(args.folder).post()
        return
    raise SystemExit(asyncio.run(run_suite(args.suite, args.baseline)))


async def run_suite(suite: str, baseline: bool = False) -> int:
    """Return the exit code: 1 when a scenario failed. The files are written in both cases."""
    if baseline and (problem := check_main()):
        raise SystemExit(problem)
    settings = replace(Settings.from_env(), database_url=eval_database_url())
    _check_keys(settings)
    client = _langsmith()
    info = _run_info(suite, settings)
    # Find the baseline before any AI call: a failed fetch of origin/main stops the run (§8.1).
    chosen = choose_baseline(list_baselines(client, suite), info.commit)
    info.baseline = chosen.to_json() if chosen else None
    async with open_practice(settings) as app:
        rows = await Run(app, client, info, baseline).play()
    folder = RESULTS_DIR / info.run_id
    write_results(folder, info, rows)
    path = write_report(folder, info, rows, baseline=load_baseline(chosen) if chosen else None)
    failed = [r.scenario for r in rows if r.error]
    print(f"Report: {path}\nExperiment: {info.experiment_url}")
    if failed:
        print(f"Failed scenarios: {', '.join(failed)}")
    if baseline:
        print(f"Baseline: {'not made, because a scenario failed' if failed else info.commit}")
    return 1 if failed else 0


def remake_report(folder: Path) -> int:
    """The metrics and the prices can change after a run. The raw results stay the same (§7.1)."""
    if not (folder / "run.json").is_file():
        print(f"No run.json in {folder}")
        return 1
    info, rows = load_results(folder)
    print(f"Report: {write_report(folder, info, rows, baseline=_baseline_results(info))}")
    return 0


def mark_baseline(folder: Path) -> None:
    """`evals post <run folder> --baseline` (§8, item 2). Then post pushes the run folder."""
    commit = BaselineMark(folder, _langsmith()).mark()
    info, rows = load_results(folder)
    write_report(folder, info, rows, baseline=_baseline_results(info))
    print(f"Baseline: {commit}")


def _baseline_results(info: RunInfo):
    return load_baseline(Baseline(**info.baseline)) if info.baseline else None


async def check_judges(names: list[str], split: str, baseline: bool = False) -> int:
    """Return the exit code: 1 when a label is wrong or a judge call failed."""
    if baseline and split != "test":
        raise SystemExit("A judge baseline needs --split test (§9.3).")
    if baseline and (problem := check_main()):
        raise SystemExit(problem)
    baseline_commit = _git("rev-parse", "HEAD") if baseline else ""
    if not names:
        print("No judges. M2b adds the question judges (DESIGN-M4c §2.7).")
        return 0
    _check_model_keys("judge", JudgeConfig.load().model)
    sets = {name: LabeledSet(name) for name in names}
    if problems := [p for s in sets.values() for p in s.problems]:
        print("Fix these labels first:\n" + "\n".join(problems))
        return 1
    for name, labeled in sets.items():
        print(f"{name}: {len(labeled.split(split))} labeled {split} items")
    names = [n for n in names if sets[n].split(split)]
    if not names:
        print("No labeled items to check. Fill in the labels in evals/labels/.")
        return 0
    judges = load_judges()
    client, prices, failed = _langsmith(), Prices.load(), False
    for name in names:
        started = datetime.now(UTC)
        try:
            result, url = await JudgeCheck(judges[name], split, client, baseline_commit=baseline_commit).run(sets[name])
        except DatasetNotReady as e:
            print(f"The dataset does not match the labels: {e}")
            return 1
        judge = judges[name]
        report = JudgeReport(result, judge.config.model, judge.prompt.version, url, result.cost(prices)).text()
        print(f"\n{report}Report: {write_check(result, report, started)}")
        if baseline_commit:
            print(f"Baseline: {'not made, because a judge call failed' if result.failed else baseline_commit}")
        failed = failed or bool(result.failed)
    return 1 if failed else 0


def _check_model_keys(role: str, model: str) -> None:
    """Stop before any AI call when the judge model has no known provider or its key is missing.
    The model must be "provider:model", with a provider from PROVIDER_KEYS. No provider is guessed."""
    provider, sep, _ = model.partition(":")
    if not sep:
        raise SystemExit(f"The {role} model {model!r} has no provider. Write it as provider:model.")
    if provider not in PROVIDER_KEYS:
        raise SystemExit(f"Unknown provider {provider!r} in the {role} model. Use one of: {', '.join(PROVIDER_KEYS)}.")
    if missing := [k for k in (PROVIDER_KEYS[provider], "LANGSMITH_API_KEY") if not os.environ.get(k)]:
        raise SystemExit(f"Not set: {', '.join(missing)}. See .env.example.")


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
