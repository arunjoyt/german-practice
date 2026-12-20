"""report.md (DESIGN-M2b §2.5). The report reads only the raw results, so it can be made again for an old run.

Until the judges come, it shows the question check results and the AI cost, with no target and no block.
"""

from pathlib import Path

from evals.baseline import comparison_url
from evals.cost import kind_stats, total_cost
from evals.dataset import QUESTIONS_PER_THEME
from evals.metrics import QuestionCounts
from evals.results import RowResult, RunInfo
from german_practice.prices import Prices

# The raw results of the baseline, from evals.baseline.load_baseline. None when they are not found.
BaselineResults = tuple[RunInfo, list[RowResult]] | None


def write_report(
    folder: Path,
    info: RunInfo,
    rows: list[RowResult],
    prices: Prices | None = None,
    baseline: BaselineResults = None,
) -> Path:
    path = folder / "report.md"
    path.write_text(report(info, rows, prices or Prices.load(), baseline))
    return path


def report(info: RunInfo, rows: list[RowResult], prices: Prices, baseline: BaselineResults = None) -> str:
    rows = sorted(rows, key=lambda r: r.id)
    sections = [
        _header(info, prices, baseline),
        _questions(rows, baseline),
        _not_scored(rows),
        _failed_rows(rows),
        _cost(rows, prices),
    ]
    return "\n\n".join("\n".join(s) for s in sections if s) + "\n"


def _header(info: RunInfo, prices: Prices, baseline: BaselineResults) -> list[str]:
    return [
        f"# Eval run {info.run_id}",
        "",
        *_model_changed(info, baseline),
        f"- Commit: `{info.commit}` ({info.branch})",
        f"- Code key: `{info.code_key}`" if info.code_key else "- Code key: none (uncommitted changes)",
        f"- Suite: `{info.suite}`",
        f"- Models: {_pairs(info.models)}",
        f"- Provider model IDs: {', '.join(info.provider_models) or 'none'}",
        f"- Prompt versions: {_pairs(info.prompt_versions)}",
        f"- Experiment: [{info.experiment_name}]({info.experiment_url})",
        *([f"- This run is a baseline on `{info.baseline_commit[:7]}`"] if info.baseline_commit else []),
        _baseline_line(info, baseline),
        f"- Prices of {prices.date}",
    ]


def _model_changed(info: RunInfo, baseline: BaselineResults) -> list[str]:
    """A provider can change the model behind a model name (DESIGN-M2a §8.2)."""
    if not baseline or not info.provider_models or not baseline[0].provider_models:
        return []
    if set(info.provider_models) == set(baseline[0].provider_models):
        return []
    was, now = ", ".join(baseline[0].provider_models), ", ".join(info.provider_models)
    return [f"> **Model changed.** Baseline: {was}. This run: {now}.", ""]


def _baseline_line(info: RunInfo, baseline: BaselineResults) -> str:
    if not info.baseline:
        return "- Baseline: no baseline"
    b = info.baseline
    line = f"- Baseline: run `{b['run_id']}` on `{b['baseline_commit'][:7]}`, experiment {b['experiment_name']}"
    if url := comparison_url(info):
        line += f", [comparison]({url})"
    return line if baseline else line + ". The raw results of the baseline are not found."


def _questions(rows: list[RowResult], baseline: BaselineResults) -> list[str]:
    now = _counts(rows)
    was = _counts(baseline[1]) if baseline else None
    lines = [
        "## Questions",
        "",
        f"The run asks the tutor for {QUESTIONS_PER_THEME} questions for each theme. Each question goes through the",
        "question check of the app. Only a question that passes the check is scored.",
        "",
        "| Questions | This run | Baseline |",
        "|---|---|---|",
    ]
    for label, value in COUNTS:
        lines.append(
            f"| {label} | {_part(value(now), now.asked)} | {_part(value(was), was.asked) if was else 'no data'} |"
        )
    return lines


def _not_scored(rows: list[RowResult]) -> list[str]:
    """The questions that failed the question check, with the rules that they failed."""
    failed = [r for r in rows if r.outcome == "invalid_question"]
    if not failed:
        return []
    lines = ["## Questions that failed the question check", "", "| Row | Sentence | Answers | Failed rules |"]
    lines.append("|---|---|---|---|")
    for r in failed:
        q = r.outputs["question"] or {}
        answers = ", ".join(q.get("accepted_answers", []))
        rules = "; ".join(r.outputs["check_errors"]) or r.outputs["detail"]
        lines.append(_table_row([r.id, _cell(q.get("prompt", "")), _cell(answers), _cell(rules)]))
    return lines


def _failed_rows(rows: list[RowResult]) -> list[str]:
    """Late and failed calls, and rows that failed in the harness."""
    failed = [r for r in rows if r.outcome not in ("ok", "invalid_question")]
    if not failed:
        return []
    lines = ["## Calls with no question", "", "| Row | Outcome | Detail |", "|---|---|---|"]
    for r in failed:
        detail = r.error or r.outputs.get("detail", "")
        lines.append(
            _table_row([r.id, r.outcome or "row failed", _cell(detail.splitlines()[0][:120] if detail else "")])
        )
    return lines


def _cost(rows: list[RowResult], prices: Prices) -> list[str]:
    calls = [c for r in rows for c in r.ai_calls]
    total = total_cost(calls, prices)
    lines = [
        "## Cost of the tutor calls",
        "",
        "The cost is information, not a metric.",
        "",
        "| Call kind | Calls | Input tokens | Output tokens | Cost |",
        "|---|---|---|---|---|",
    ]
    stats = kind_stats(calls, prices)
    for s in stats:
        lines.append(f"| {s.kind} | {s.calls} | {s.input_tokens:,} | {s.output_tokens:,} | {_money(s.cost)} |")
    tokens_in = sum(c.get("input_tokens") or 0 for c in calls)
    tokens_out = sum(c.get("output_tokens") or 0 for c in calls)
    lines.append(f"| Total | {len(calls)} | {tokens_in:,} | {tokens_out:,} | {_money(total)} |")
    if unpriced := sorted({m for s in stats for m in s.unpriced}):
        lines += ["", f"No price in `config/prices.toml`: {', '.join(unpriced)}"]
    return lines


def _counts(rows: list[RowResult]) -> QuestionCounts:
    return QuestionCounts.of([r.outcome for r in rows if r.inputs.get("kind") == "question"])


def _part(n: int, of: int) -> str:
    return f"{n} of {of} ({n / of:.0%})" if of else f"{n} of 0"


def _money(value: float | None) -> str:
    return "no price" if value is None else f"${value:.3f}"


def _pairs(values: dict[str, str]) -> str:
    return ", ".join(f"{k} `{v}`" for k, v in values.items())


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _table_row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


COUNTS = [
    ("Pass the question check", lambda q: q.valid),
    ("Fail the question check", lambda q: q.invalid),
    ("Late calls", lambda q: q.timeout),
    ("Failed calls", lambda q: q.error),
]
