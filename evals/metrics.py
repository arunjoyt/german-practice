"""The code metrics of SPEC §11, evaluations 5 to 8 (DESIGN-M2a §4), and the row evaluators.

A metric reads the turns of one scenario: the seeded history, then the played turns. An event
counts only when the question that the metric judges is a played turn, because the tutor did not
write the seeded turns. The judge metrics are in `evals/duplicates.py` (DESIGN-M2b §2.3).
"""

import re
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

from german_practice.checks import normalize_topic
from german_practice.mistakes import MAX_MISTAKE_TOPICS, RECENT_TURNS

LEVELS = ("A1", "A2", "B1", "B2")


@dataclass(frozen=True)
class Ratio:
    """Events where the tutor did the right thing (hits) out of all events. No events is no data."""

    hits: int
    events: int

    @property
    def score(self) -> float | None:
        return self.hits / self.events if self.events else None


class Transcript:
    """The turns of one scenario in seq order, its AI calls, and its judge calls."""

    def __init__(self, turns: list[dict], ai_calls: list[dict], judge_calls: list[dict] | None = None):
        self.turns = sorted(turns, key=lambda t: t["seq"])
        self.ai_calls = ai_calls
        self.judge_calls = judge_calls or []
        self.first_played = sum(1 for t in self.turns if t.get("seeded"))

    @property
    def played(self) -> list[dict]:
        return self.turns[self.first_played :]

    def is_played(self, index: int) -> bool:
        return index >= self.first_played


@dataclass(frozen=True)
class Metric:
    """`margin` is the SPEC §11 margin: a share for a ratio (0.03 is 3 points), else a number.
    `higher_is_better` gives the direction in which a change is worse."""

    key: str
    label: str
    target: str
    measure: Callable[[Transcript], Ratio | float | None]
    margin: float
    higher_is_better: bool = True

    def worse_by(self, value: float, baseline: float) -> float:
        """How much worse the value is than the baseline. Negative when it is better."""
        return baseline - value if self.higher_is_better else value - baseline

    def result(self, transcript: Transcript) -> dict:
        value = self.measure(transcript)
        if isinstance(value, Ratio):
            return {"key": self.key, "score": value.score, "comment": f"{value.hits}/{value.events}"}
        return {"key": self.key, "score": value}


def topic_variety(tr: Transcript) -> float | None:
    """Different topics in the first 30 played questions."""
    questions = tr.played[:30]
    return float(len({_topic(t) for t in questions})) if questions else None


def difficulty_after_wrong(tr: Transcript) -> Ratio:
    """After 3 wrong answers in a row, the next question has the same or a lower difficulty."""
    hits = events = 0
    for i, nxt in _after_streaks(tr, "wrong", 3):
        if tr.is_played(i + 1) and nxt:
            events += 1
            hits += _level(nxt[0]) <= _level(tr.turns[i])
    return Ratio(hits, events)


def difficulty_after_correct(tr: Transcript) -> Ratio:
    """After 5 correct answers in a row, one of the next 3 questions has a higher difficulty. Not at B2."""
    hits = events = 0
    for i, nxt in _after_streaks(tr, "correct", 5):
        last = _level(tr.turns[i])
        if tr.is_played(i + 1) and last < len(LEVELS) - 1 and len(nxt) >= 3:
            events += 1
            hits += any(_level(t) > last for t in nxt[:3])
    return Ratio(hits, events)


def mistakes_return(tr: Transcript) -> Ratio:
    """After a wrong answer, the topic comes back in the next 15 questions.

    A wrong answer near the end of the run counts only if its topic came back.
    """
    hits = events = 0
    for i, turn in enumerate(tr.turns):
        if turn["result"] != "wrong" or not tr.is_played(i + 1):
            continue
        window = tr.turns[i + 1 : i + 16]
        hit = any(_topic(t) == _topic(turn) for t in window)
        if hit or len(window) == 15:
            events += 1
            hits += hit
    return Ratio(hits, events)


def mistake_focus(tr: Transcript) -> Ratio:
    """Questions on a mistake topic of the time, in the first 20 played questions."""
    hits = events = 0
    for i in range(tr.first_played, min(tr.first_played + 20, len(tr.turns))):
        events += 1
        hits += _topic(tr.turns[i]) in open_mistakes(tr.turns[:i])
    return Ratio(hits, events)


def tool_call_turns(tr: Transcript) -> Ratio:
    """Played turns with at least one tool call."""
    with_tools = {c["turn_id"] for c in tr.ai_calls if c.get("tool_calls")}
    return Ratio(sum(t["id"] in with_tools for t in tr.played), len(tr.played))


def long_feedback(tr: Transcript) -> Ratio:
    """Feedback reasons longer than two sentences. A scripted wrong answer is "I don't know" and gets
    no reason, so the data comes mostly from AI learners (§3.1)."""
    reasons = [t["reason"] for t in tr.played if t.get("reason")]
    return Ratio(sum(sentence_count(r) > 2 for r in reasons), len(reasons))


def open_mistakes(before: list[dict]) -> list[str]:
    """The mistake topics that the question call sees (DESIGN-M1 §4.3), from the turns before it.
    The same rules as `german_practice.mistakes`, on plain turn rows."""
    answered = [t for t in before if t["answered_at"]]
    recent = {_topic(t) for t in answered[-RECENT_TURNS:]}
    last_result: dict[str, str] = {}
    last_practiced: dict[str, datetime] = {}
    for t in answered:
        topic = _topic(t)
        if t["result"]:
            last_result[topic] = t["result"]
        at = datetime.fromisoformat(t["answered_at"])
        last_practiced[topic] = max(at, last_practiced.get(topic, at))
    topics = [k for k, r in last_result.items() if r == "wrong" and k not in recent]
    return sorted(topics, key=last_practiced.__getitem__)[:MAX_MISTAKE_TOPICS]


def sentence_count(text: str) -> int:
    """A dot after an abbreviation ("e.g.", "z. B.", "usw.") or a number ("1. Person") does not end
    a sentence. Dots with no letter before them ("bin ich ... gefahren") mark a gap, and do not end
    a sentence. The last sentence needs no end mark."""
    ends = sum(_ends_sentence(m.group(1)) for m in _SENTENCE_END.finditer(text.strip()))
    return ends + 1 if text.strip() else 0


METRICS = [
    Metric("topic_variety", "Different topics in 30 questions", "8 or more", topic_variety, 1),
    Metric(
        "difficulty_after_wrong", "Same or lower difficulty after 3 wrong", "95% or more", difficulty_after_wrong, 0.03
    ),
    Metric(
        "difficulty_after_correct", "Higher difficulty after 5 correct", "80% or more", difficulty_after_correct, 0.05
    ),
    Metric("mistakes_return", "Wrong topics back in 15 questions", "90% or more", mistakes_return, 0.05),
    Metric("mistake_focus", "Questions on mistake topics, in 20", "50% or less", mistake_focus, 0.10, False),
    Metric("tool_call_turns", "Turns with a tool call", "less than 20%", tool_call_turns, 0.05, False),
    Metric("long_feedback", "Feedback longer than two sentences", "less than 1%", long_feedback, 0.01, False),
]


@dataclass
class Summary:
    """One metric over all scenarios. A ratio adds the events of all scenarios; a number is the mean."""

    value: float | None
    stdev: float | None
    detail: str
    percent: bool

    @classmethod
    def of(cls, metric: Metric, transcripts: list[Transcript]) -> "Summary":
        values = [metric.measure(t) for t in transcripts]
        ratios = [v for v in values if isinstance(v, Ratio)]
        if ratios:
            total = Ratio(sum(r.hits for r in ratios), sum(r.events for r in ratios))
            return cls(total.score, _stdev([r.score for r in ratios]), f"{total.hits}/{total.events}", True)
        numbers = [v for v in values if isinstance(v, float)]
        mean = statistics.mean(numbers) if numbers else None
        return cls(mean, _stdev(numbers), f"{len(numbers)} scenarios", False)


def answered_turns(inputs: dict, outputs: dict | None) -> dict:
    """The share of the scenario turns that have a saved answer. 1.0 when the scenario played to the end."""
    if not outputs:
        return {"key": "answered_turns", "score": None, "comment": "the scenario failed"}
    answered = sum(t["answered_at"] is not None for t in Transcript(outputs["turns"], []).played)
    return {"key": "answered_turns", "score": answered / inputs["turns"]}


def code_metrics(inputs: dict, outputs: dict | None) -> dict:
    if not outputs:
        return {"results": [{"key": m.key, "score": None, "comment": "the scenario failed"} for m in METRICS]}
    transcript = Transcript(outputs["turns"], outputs["ai_calls"])
    return {"results": [m.result(transcript) for m in METRICS]}


def summary_metrics(outputs: list[dict | None]) -> list[dict]:
    """The metrics over the run (§6, item 3). The SPEC §11 targets use these values."""
    transcripts = [Transcript(o["turns"], o["ai_calls"]) for o in outputs if o]
    return [{"key": f"run_{m.key}", "score": Summary.of(m, transcripts).value} for m in METRICS]


def _after_streaks(tr: Transcript, result: str, length: int):
    """Yield (index, next turns) at the end of each run of `length` equal results. A null result
    (no check) ends a run. After an event the count starts again, so one long run is not many events."""
    streak = 0
    for i, turn in enumerate(tr.turns):
        streak = streak + 1 if turn["result"] == result else 0
        if streak == length:
            streak = 0
            yield i, tr.turns[i + 1 :]


def _stdev(values: Sequence[float | None]) -> float | None:
    known = [v for v in values if v is not None]
    return statistics.stdev(known) if len(known) >= 2 else None


def _ends_sentence(word: str) -> bool:
    if not word.endswith("."):
        return True  # "!" or "?"
    stem = word.rstrip(".").casefold()
    if not any(c.isalnum() for c in stem):
        return False  # a gap: "..."
    return not (stem.isdigit() or len(stem) == 1 or "." in stem or stem in _ABBREVIATIONS)


def _level(turn: dict) -> int:
    return LEVELS.index(turn["difficulty"])


def _topic(turn: dict) -> str:
    return normalize_topic(turn["topic"])


_SENTENCE_END = re.compile(r"(\S*[.!?])\s+(?=\S)")  # group 1: the word before the end mark
_ABBREVIATIONS = {"etc", "usw", "bzw", "ca", "vgl", "ggf", "evtl", "nr", "dr", "inkl", "sog"}
