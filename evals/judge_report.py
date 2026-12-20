"""The text of a judge-check result (DESIGN-M2a §5.1): the agreement, its interval, the state, and each
item where the judge and the label do not agree. No AI call."""

import json
from dataclasses import dataclass

from evals.agreement import TARGET
from evals.judge_check import CheckResult, Outcome

TEXT_LIMIT = 300


@dataclass
class JudgeReport:
    result: CheckResult
    model: str
    prompt_version: str
    experiment_url: str
    cost: float | None

    def text(self) -> str:
        r = self.result
        lines = [
            f"# Judge check: {r.judge}, split {r.split}",
            "",
            f"- Judge key: `{r.key}`",
            f"- Model: {self.model}, prompt {self.prompt_version}",
            f"- Experiment: {self.experiment_url or 'no link'}",
            f"- Cost: {self._cost()}",
            "",
            *self._agreement(),
            "",
            *self._disagreements(),
        ]
        return "\n".join(lines) + "\n"

    def _agreement(self) -> list[str]:
        a = self.result.agreement
        interval = f"95% interval {_percent(a.low)} to {_percent(a.high)}"
        lines = [f"Agreement: {_percent(a.value)} ({interval}), {a.size} items"]
        lines += [f"- {name}: {_percent(value)}" for name, value in a.parts.items()]
        if self.result.split == "test":
            lines.append(f"State: {self.result.state} (target {TARGET:.0%})")
        else:
            lines.append("State: none. Only the test split gives a state.")
        if failed := self.result.failed:
            effect = "Each counts as a disagreement."
            why = " So the state is not tested." if self.result.split == "test" else ""
            lines.append(f"Failed judge calls: {len(failed)}. {effect}{why}")
        return lines

    def _cost(self) -> str:
        if self.cost is None:
            return "no price"
        # A failed call has no token counts, but the provider still bills its attempts.
        return f"${self.cost:.2f}" + (", successful calls only" if self.result.failed else "")

    def _disagreements(self) -> list[str]:
        found = self.result.disagreements()
        if not found:
            return ["No disagreements."]
        lines = [f"## Disagreements ({len(found)})", ""]
        for o in found:
            lines += [f"### {o.id}", "", *self._item(o), ""]
        return lines

    def _item(self, o: Outcome) -> list[str]:
        lines = [f"Item: {_short(json.dumps(o.item, ensure_ascii=False))}"]
        if o.verdict is None:
            return [*lines, f"Judge call failed: {o.error}"]
        fields = [f for f in o.label if f in o.verdict]
        lines += [f"- {f}: label {o.label[f]}, judge {o.verdict[f]}" for f in fields]
        return [*lines, f"- Reason: {o.verdict.get('reason', '')}"]


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= TEXT_LIMIT else text[: TEXT_LIMIT - 1] + "…"
