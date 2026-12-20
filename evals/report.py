"""report.md (DESIGN-M2a §7, DESIGN-M4c §2.7). The report reads only the raw results, so it can be made again for an
old run. It shows the share of questions that are not valid, the AI cost, and the latency, with no target and no block.
"""

from pathlib import Path

from evals.baseline import comparison_url
from evals.cost import kind_stats, total_cost
from evals.metrics import QuestionCalls, Transcript, mistake_turns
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
    rows = sorted(rows, key=lambda r: r.scenario)
    transcripts = [r.transcript() for r in rows]
    sections = [
        _header(info, prices, baseline),
        _values(rows, transcripts, prices, baseline),
        _scenarios(rows, transcripts, prices),
        _cost(rows, transcripts, prices),
        _latency(rows, prices),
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
    """A provider can change the model behind a model name (§8.2)."""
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


def _values(rows: list[RowResult], transcripts: list[Transcript], prices: Prices, base: BaselineResults) -> list[str]:
    """The three values of DESIGN-M4c §2.7, and the baseline values when the raw results of the baseline are found."""
    now = _run_values(rows, transcripts, prices)
    was = _run_values(base[1], [r.transcript() for r in base[1]], prices) if base else None
    q = QuestionCalls.of(transcripts)
    lines = [
        "## Values",
        "",
        "No target and no block (DESIGN-M4c §2.7). The app does not ask the tutor again, so each question call is one",
        "request for a question. A mistake question that comes back makes no call.",
        "",
        "| Value | This run | Baseline |",
        "|---|---|---|",
    ]
    for key, label, fmt in VALUES:
        lines.append(f"| {label} | {fmt(now[key])} | {fmt(was[key]) if was else 'no data'} |")
    return lines + [
        "",
        f"- Question calls: {q.calls}. Valid {q.ok}, not valid {q.invalid}, late {q.timeout}, failed {q.error}.",
        f"- Mistake questions that came back: {sum(mistake_turns(t) for t in transcripts)}",
    ]


def _run_values(rows: list[RowResult], transcripts: list[Transcript], prices: Prices) -> dict[str, float | None]:
    q = QuestionCalls.of(transcripts)
    calls = [c for r in rows for c in r.ai_calls]
    question_latency = next((s.latency_median for s in kind_stats(calls, prices) if s.kind == "question"), None)
    total = total_cost(calls, prices)
    turns = sum(len(t.turns) for t in transcripts)
    return {
        "invalid": q.invalid_share,
        "failed": q.failed_share,
        "cost": total / turns if total is not None and turns else None,
        "latency": question_latency,
    }


def _scenarios(rows: list[RowResult], transcripts: list[Transcript], prices: Prices) -> list[str]:
    heads = ["Scenario", "Answered", "Mistake questions", "Question calls", "Not valid", "AI calls", "Cost", "Error"]
    lines = ["## Scenarios", "", _table_row(heads), _table_row(["---"] * len(heads))]
    for r, t in zip(rows, transcripts, strict=True):
        q = QuestionCalls.of([t])
        error = r.error.splitlines()[0][:80].replace("|", "\\|") if r.error else ""
        cost = _money(total_cost(r.ai_calls, prices))
        answered = _fmt(r.score("answered_turns"), True)
        cells = [r.scenario, answered, str(mistake_turns(t)), str(q.calls), _part(q.invalid, q.calls)]
        lines.append(_table_row([*cells, str(len(r.ai_calls)), cost, error]))
    return lines


def _cost(rows: list[RowResult], transcripts: list[Transcript], prices: Prices) -> list[str]:
    calls = [c for r in rows for c in r.ai_calls]
    played = sum(len(t.turns) for t in transcripts)
    total = total_cost(calls, prices)
    lines = [
        "## Cost of the tutor calls",
        "",
        "| Call kind | Calls | Input tokens | Output tokens | Cost |",
        "|---|---|---|---|---|",
    ]
    stats = kind_stats(calls, prices)
    for s in stats:
        lines.append(f"| {s.kind} | {s.calls} | {s.input_tokens:,} | {s.output_tokens:,} | {_money(s.cost)} |")
    tokens_in, tokens_out = (
        sum(c.get("input_tokens") or 0 for c in calls),
        sum(c.get("output_tokens") or 0 for c in calls),
    )
    lines.append(f"| Total | {len(calls)} | {tokens_in:,} | {tokens_out:,} | {_money(total)} |")
    per_turn = total / played if total is not None and played else None
    lines += ["", f"Cost for each played turn: {_money(per_turn, 5)}"]
    if unpriced := sorted({m for s in stats for m in s.unpriced}):
        lines.append(f"No price in `config/prices.toml`: {', '.join(unpriced)}")
    return lines


def _latency(rows: list[RowResult], prices: Prices) -> list[str]:
    calls = [c for r in rows for c in r.ai_calls]
    lines = ["## Latency of the tutor calls", "", "| Call kind | Median | 90th percentile |", "|---|---|---|"]
    for s in kind_stats(calls, prices):
        lines.append(f"| {s.kind} | {_ms(s.latency_median)} | {_ms(s.latency_p90)} |")
    return lines


def _fmt(value: float | None, percent: bool) -> str:
    if value is None:
        return "no data"
    return f"{value:.0%}" if percent else f"{value:.1f}"


def _part(n: int, of: int) -> str:
    return f"{n} of {of} ({n / of:.0%})" if of else f"{n} of 0"


def _money(value: float | None, places: int = 3) -> str:
    return "no price" if value is None else f"${value:.{places}f}"


def _ms(value: float | None) -> str:
    return "no data" if value is None else f"{value:,.0f} ms"


def _pairs(values: dict[str, str]) -> str:
    return ", ".join(f"{k} `{v}`" for k, v in values.items())


def _table_row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


VALUES = [
    ("invalid", "Questions that are not valid", lambda v: _fmt(v, True)),
    ("failed", 'Question calls with no question ("Try again")', lambda v: _fmt(v, True)),
    ("cost", "AI cost for each played turn", lambda v: _money(v, 5)),
    ("latency", "Median latency of a question call", lambda v: _ms(v)),
]
