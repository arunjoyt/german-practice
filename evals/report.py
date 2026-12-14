"""report.md (DESIGN-M2a §7). The report reads only the raw results, so it can be made again for an old run."""

from pathlib import Path

from evals.baseline import comparison_url
from evals.cost import KindStats, kind_stats, learner_calls, total_cost
from evals.counts import Counts
from evals.duplicates import JUDGE, JUDGE_METRICS, removed_labels
from evals.metrics import METRICS, Metric, Ratio, Summary, Transcript
from evals.results import RowResult, RunInfo
from german_practice.prices import Prices

# The raw results of the baseline, from evals.baseline.load_baseline. None when they are not found.
BaselineResults = tuple[RunInfo, list[RowResult]] | None
ALL_METRICS = [*METRICS, *JUDGE_METRICS]
JUDGE_NAMES = {JUDGE: "Duplicate topics judge"}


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
    base = [r.transcript() for r in baseline[1]] if baseline else None
    sections = [
        _header(info, prices, baseline),
        _metrics(info, transcripts, base),
        _scenarios(rows, transcripts, prices),
        _counts(transcripts),
        _judge_calls(rows, transcripts),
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
        *([f"- AI learner model: `{info.learner_model}`"] if info.learner_model else []),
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


def _metrics(info: RunInfo, transcripts: list[Transcript], base: list[Transcript] | None) -> list[str]:
    lines = [
        "## Metrics",
        "",
        "The metrics of SPEC §11. A judge metric shows the state of its judge (DESIGN-M2b §2.6). "
        "The lesson and tool call judges do not score the runs yet.",
        "",
        "| Metric | Value | Std dev | Target | Baseline | Difference | Data |",
        "|---|---|---|---|---|---|---|",
    ]
    warnings = []
    for m in ALL_METRICS:
        s = Summary.of(m, transcripts)
        b = Summary.of(m, base).value if base is not None else None
        cells = [_label(m, info), _fmt(s.value, s.percent), _fmt(s.stdev, s.percent), m.target]
        lines.append(_table_row([*cells, _fmt(b, s.percent), _difference(s.value, b, s.percent), s.detail]))
        if s.value is not None and b is not None and m.worse_by(s.value, b) > m.margin + 1e-9:
            warnings.append(_warning(m, s.percent))
    if warnings:
        lines += ["", "Worse than the baseline by more than the SPEC §11 margin. This does not block yet:", ""]
        lines += warnings
    return lines + ["", *(_state_line(name, state) for name, state in info.judges.items())]


def _label(m: Metric, info: RunInfo) -> str:
    if m not in JUDGE_METRICS:
        return m.label
    return f"{m.label} (judge: {info.judges.get(m.key, {}).get('state', 'not tested')})"


def _state_line(judge: str, state: dict) -> str:
    """The test check that gives the state (DESIGN-M2b §2.5)."""
    line = f"- {JUDGE_NAMES.get(judge, judge)}: `{state['state']}`, judge key `{state['judge_key'][:12]}`"
    if not state.get("experiment"):
        return line + ", no `test` check with this judge key"
    agreement, low, high = (_fmt(state.get(k), True) for k in ("agreement", "low", "high"))
    return line + f", test agreement {agreement} (95% interval {low} to {high}), check {state['experiment']}"


def _difference(value: float | None, baseline: float | None, percent: bool) -> str:
    if value is None or baseline is None:
        return "no data"
    d = value - baseline
    return f"{d * 100:+.1f} points" if percent else f"{d:+.1f}"


def _warning(m: Metric, percent: bool) -> str:
    margin = f"{m.margin * 100:.0f} points" if percent else f"{m.margin:g}"
    return f"- ⚠ {m.label}: margin {margin}"


def _scenarios(rows: list[RowResult], transcripts: list[Transcript], prices: Prices) -> list[str]:
    heads = ["Scenario", "Answered", *(m.key for m in ALL_METRICS), "AI calls", "Cost", "Error"]
    lines = ["## Scenarios", "", _table_row(heads), _table_row(["---"] * len(heads))]
    for r, t in zip(rows, transcripts, strict=True):
        values = [_cell(m.measure(t)) for m in ALL_METRICS]
        error = r.error.splitlines()[0][:80].replace("|", "\\|") if r.error else ""
        cost = _money(total_cost(r.ai_calls, prices))
        answered = r.score("answered_turns")
        lines.append(_table_row([r.scenario, _fmt(answered, True), *values, str(len(r.ai_calls)), cost, error]))
    return lines


def _counts(transcripts: list[Transcript]) -> list[str]:
    c = Counts()
    for t in transcripts:
        c.add(t)
    types = ", ".join(f"{k} {c.question_types[k]}" for k in ("fill_gap", "translate", "free_write"))
    return [
        "## Counts",
        "",
        f"- Played turns: {c.played_turns}",
        f"- Question types: {types}",
        f"- Not valid on the first try: {_part(c.invalid_first_try, c.question_turns)} of the question turns",
        f"- Not valid on the second try: {_part(c.invalid_second_try, c.invalid_first_try)} of the second tries",
        f"- Safe questions: {c.safe_questions}",
        f"- Repeated topics (`ok_repeated_topic`): {c.repeated_topics}",
        f"- Questions one word different from an earlier question (issue #8): {c.one_word_changed}",
        f"- `free_write` turns that the persona answered correctly and the app recorded wrong: "
        f"{_part(c.free_write_app_wrong, c.free_write_persona_correct)}",
    ]


def _cost(rows: list[RowResult], transcripts: list[Transcript], prices: Prices) -> list[str]:
    calls = [c for r in rows for c in r.ai_calls]
    played = sum(len(t.played) for t in transcripts)
    total = total_cost(calls, prices)
    lines = [
        "## Cost of the tutor calls",
        "",
        "| Call kind | Calls | Input tokens | Output tokens | Cost |",
        "|---|---|---|---|---|",
    ]
    for s in kind_stats(calls, prices):
        lines.append(f"| {s.kind} | {s.calls} | {s.input_tokens:,} | {s.output_tokens:,} | {_money(s.cost)} |")
    tokens_in, tokens_out = (
        sum(c.get("input_tokens") or 0 for c in calls),
        sum(c.get("output_tokens") or 0 for c in calls),
    )
    lines.append(f"| Total | {len(calls)} | {tokens_in:,} | {tokens_out:,} | {_money(total)} |")
    per_turn = total / played if total is not None and played else None
    lines += ["", f"Cost for each played turn: {_money(per_turn, 5)}"]
    learners = KindStats.of("AI learner", learner_calls([t for r in rows for t in r.turns]), prices)
    others = [s for s in [learners, *_judge_stats(rows, prices)] if s.calls]
    unpriced = sorted({m for s in [*kind_stats(calls, prices), *others] for m in s.unpriced})
    if unpriced:
        lines.append(f"No price in `config/prices.toml`: {', '.join(unpriced)}")
    if others:
        lines += ["", *_other_calls(others)]
    return lines


def _judge_stats(rows: list[RowResult], prices: Prices) -> list[KindStats]:
    """A failed judge call has no model and no tokens, so it is not in the cost."""
    calls = [c for r in rows for c in r.judge_calls if c.get("verdict") is not None]
    return [KindStats.of(name, [c for c in calls if c["judge"] == j], prices) for j, name in JUDGE_NAMES.items()]


def _judge_calls(rows: list[RowResult], transcripts: list[Transcript]) -> list[str]:
    """The failed judge calls and the labels removed from the judge output (DESIGN-M2b §2.2, §2.4).
    Empty when there are none."""
    failed = [(r.scenario, c) for r in rows for c in r.judge_calls if c.get("verdict") is None]
    removed = sum(removed_labels(t) for t in transcripts)
    if not failed and not removed:
        return []
    lines = ["## Judge calls", ""]
    for scenario, c in failed:
        error = (c.get("error") or "").splitlines()[0][:80] if c.get("error") else "no error"
        lines.append(f"- Failed: {JUDGE_NAMES.get(c['judge'], c['judge'])}, `{scenario}`: {error}")
    if removed:
        lines.append(f"- Labels removed from the duplicate topics judge output: {removed}")
    return lines


def _other_calls(stats: list[KindStats]) -> list[str]:
    """Calls that are not the tutor's, on separate lines (§7, item 4)."""
    lines = ["Other calls:", "", "| Calls of | Calls | Input tokens | Output tokens | Cost |", "|---|---|---|---|---|"]
    for s in stats:
        lines.append(f"| {s.kind} | {s.calls} | {s.input_tokens:,} | {s.output_tokens:,} | {_money(s.cost)} |")
    return lines


def _latency(rows: list[RowResult], prices: Prices) -> list[str]:
    calls = [c for r in rows for c in r.ai_calls]
    lines = ["## Latency of the tutor calls", "", "| Call kind | Median | 90th percentile |", "|---|---|---|"]
    for s in kind_stats(calls, prices):
        lines.append(f"| {s.kind} | {_ms(s.latency_median)} | {_ms(s.latency_p90)} |")
    return lines


def _cell(value: Ratio | float | None) -> str:
    if isinstance(value, Ratio):
        return f"{_fmt(value.score, True)} ({value.hits}/{value.events})"
    return _fmt(value, False)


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
