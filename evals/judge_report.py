"""The text of a judge-check result (DESIGN-M2a §5.1): the agreement, its interval, the state, and each
item where the judge and the label do not agree. No AI call."""

import json
from dataclasses import dataclass

from evals.agreement import TARGET, pairs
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
        unit = "topic lists" if self.result.judge == "duplicate_topics" else "items"
        interval = f"95% interval {_percent(a.low)} to {_percent(a.high)}"
        lines = [f"Agreement: {_percent(a.value)} ({interval}), {a.size} {unit}"]
        lines += [f"- {name}: {_percent(value)}" for name, value in a.parts.items()]
        if self.result.judge == "duplicate_topics":
            lines += self._pair_counts()
        if self.result.split == "test":
            lines.append(f"State: {self.result.state} (target {TARGET:.0%})")
        else:
            lines.append("State: none. Only the test split gives a state.")
        if failed := self.result.failed:
            effect = (
                "The agreement leaves these lists out."
                if self.result.judge == "duplicate_topics"
                else "Each counts as a disagreement."
            )
            why = " So the state is not tested." if self.result.split == "test" else ""
            lines.append(f"Failed judge calls: {len(failed)}. {effect}{why}")
        return lines

    def _cost(self) -> str:
        if self.cost is None:
            return "no price"
        # A failed call has no token counts, but the provider still bills its attempts.
        return f"${self.cost:.2f}" + (", successful calls only" if self.result.failed else "")

    def _pair_counts(self) -> list[str]:
        """The agreement adds up the pairs (§5.1), so a list with no pair on either side does not change it."""
        found = [(pairs(o.label["groups"]), pairs(o.verdict["groups"])) for o in self.result.outcomes if o.verdict]
        label = sum(len(lab) for lab, _ in found)
        judge = sum(len(j) for _, j in found)
        empty = sum(not lab and not j for lab, j in found)
        lines = [f"- Pairs: {label} in the labels, {judge} from the judge"]
        if empty:
            lines.append(f"- Lists with no pair in the label or the judge: {empty}. They do not change the agreement.")
        if label == 0:
            lines.append("- The labels have no duplicate pair. Add topic lists with known duplicates.")
        return lines

    def _disagreements(self) -> list[str]:
        found = self.result.disagreements()
        if not found:
            return ["No disagreements."]
        lines = [f"## Disagreements ({len(found)})", ""]
        for o in found:
            lines += [f"### {o.id}", "", *self._item(o), ""]
        return lines

    def _item(self, o: Outcome) -> list[str]:
        if self.result.judge == "duplicate_topics":
            lines = [f"Labels: {', '.join(o.item.get('labels', []))}"]
        elif self.result.judge == "lesson":
            lines = [f"{o.item.get('text_kind')}: {_short(o.item.get('text', ''))}"]
        else:
            lines = [f"Tool: {o.item.get('tool')} {json.dumps(o.item.get('args'), ensure_ascii=False)}"]
        if o.verdict is None:
            return [*lines, f"Judge call failed: {o.error}"]
        if self.result.judge == "duplicate_topics":
            return [*lines, *_pair_difference(o)]
        fields = [f for f in o.label if f in o.verdict]
        lines += [f"- {f}: label {o.label[f]}, judge {o.verdict[f]}" for f in fields]
        return [*lines, f"- Reason: {o.verdict.get('reason', '')}"]


def _pair_difference(o: Outcome) -> list[str]:
    judge = pairs(o.verdict["groups"]) if o.verdict else set()
    label = pairs(o.label["groups"])
    return [
        f"- Only the label: {_pairs(label - judge)}",
        f"- Only the judge: {_pairs(judge - label)}",
    ]


def _pairs(found: set[frozenset[str]]) -> str:
    return "; ".join(" = ".join(sorted(p)) for p in sorted(found, key=sorted)) or "none"


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= TEXT_LIMIT else text[: TEXT_LIMIT - 1] + "…"
