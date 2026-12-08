"""report.md (DESIGN-M2a §7). The report reads only the raw results, so it can be made again for an old run."""

from pathlib import Path

from evals.cost import KindStats, Prices, kind_stats, learner_calls, total_cost
from evals.counts import Counts
from evals.metrics import METRICS, Ratio, Summary, Transcript
from evals.results import RowResult, RunInfo


def write_report(folder: Path, info: RunInfo, rows: list[RowResult], prices: Prices | None = None) -> Path:
    path = folder / "report.md"
    path.write_text(report(info, rows, prices or Prices.load()))
    return path


def report(info: RunInfo, rows: list[RowResult], prices: Prices) -> str:
    rows = sorted(rows, key=lambda r: r.scenario)
    transcripts = [r.transcript() for r in rows]
    sections = [
        _header(info, prices),
        _metrics(transcripts),
        _scenarios(rows, transcripts, prices),
        _counts(transcripts),
        _cost(rows, transcripts, prices),
        _latency(rows, prices),
    ]
    return "\n\n".join("\n".join(s) for s in sections) + "\n"


def _header(info: RunInfo, prices: Prices) -> list[str]:
    return [
        f"# Eval run {info.run_id}",
        "",
        f"- Commit: `{info.commit}` ({info.branch})",
        f"- Code key: `{info.code_key}`" if info.code_key else "- Code key: none (uncommitted changes)",
        f"- Suite: `{info.suite}`",
        f"- Models: {_pairs(info.models)}",
        *([f"- AI learner model: `{info.learner_model}`"] if info.learner_model else []),
        f"- Provider model IDs: {', '.join(info.provider_models) or 'none'}",
        f"- Prompt versions: {_pairs(info.prompt_versions)}",
        f"- Experiment: [{info.experiment_name}]({info.experiment_url})",
        f"- Prices of {prices.date}",
    ]


def _metrics(transcripts: list[Transcript]) -> list[str]:
    lines = [
        "## Metrics",
        "",
        "Code metrics of SPEC §11. The judge metrics come in a later slice.",
        "",
        "| Metric | Value | Std dev | Target | Data |",
        "|---|---|---|---|---|",
    ]
    for m in METRICS:
        s = Summary.of(m, transcripts)
        lines.append(
            f"| {m.label} | {_fmt(s.value, s.percent)} | {_fmt(s.stdev, s.percent)} | {m.target} | {s.detail} |"
        )
    return lines


def _scenarios(rows: list[RowResult], transcripts: list[Transcript], prices: Prices) -> list[str]:
    heads = ["Scenario", "Answered", *(m.key for m in METRICS), "AI calls", "Cost", "Error"]
    lines = ["## Scenarios", "", _table_row(heads), _table_row(["---"] * len(heads))]
    for r, t in zip(rows, transcripts, strict=True):
        values = [_cell(m.measure(t)) for m in METRICS]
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
    unpriced = sorted({m for s in [*kind_stats(calls, prices), learners] for m in s.unpriced})
    if unpriced:
        lines.append(f"No price in `config/prices.toml`: {', '.join(unpriced)}")
    if learners.calls:
        lines += ["", *_other_calls([learners])]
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
