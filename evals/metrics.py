"""The values of a run (DESIGN-M4c §2.7): the share of questions that are not valid, with no target and no block.

The cost and the latency are in `evals/cost.py`. The evaluations of SPEC §10 with targets come in M2b and M6.
"""

from dataclasses import dataclass

OK = ("ok", "ok_repeated_topic")  # ok_repeated_topic: question calls before M4c


class Transcript:
    """The turns of one scenario in seq order, and its AI calls."""

    def __init__(self, turns: list[dict], ai_calls: list[dict]):
        self.turns = sorted(turns, key=lambda t: t["seq"])
        self.ai_calls = ai_calls


@dataclass
class QuestionCalls:
    """The question calls of one or more scenarios. The app does not ask again, so each call is one request for a
    question (DESIGN-M4c §2.7). A mistake question that comes back makes no call."""

    calls: int = 0
    ok: int = 0
    invalid: int = 0
    timeout: int = 0
    error: int = 0

    @classmethod
    def of(cls, transcripts: list[Transcript]) -> "QuestionCalls":
        q = cls()
        for t in transcripts:
            for c in t.ai_calls:
                if c["kind"] == "question":
                    q.add(c["outcome"])
        return q

    def add(self, outcome: str) -> None:
        self.calls += 1
        if outcome in OK:
            self.ok += 1
        elif outcome == "invalid_question":
            self.invalid += 1
        elif outcome == "timeout":
            self.timeout += 1
        else:
            self.error += 1

    @property
    def invalid_share(self) -> float | None:
        """The share of the question calls whose question is not valid."""
        return self.invalid / self.calls if self.calls else None

    @property
    def failed_share(self) -> float | None:
        """The share of the question calls that gave no question: not valid, late, or failed. The learner sees
        "Try again" for each of them."""
        return (self.calls - self.ok) / self.calls if self.calls else None


def mistake_turns(tr: Transcript) -> int:
    """Turns with a mistake question that came back (SPEC §6.2)."""
    return sum(t["source"] == "mistake" for t in tr.turns)


def answered_turns(inputs: dict, outputs: dict | None) -> dict:
    """The share of the scenario turns that have a saved answer. 1.0 when the scenario played to the end."""
    if not outputs:
        return {"key": "answered_turns", "score": None, "comment": "the scenario failed"}
    answered = sum(t["answered_at"] is not None for t in outputs["turns"])
    return {"key": "answered_turns", "score": answered / inputs["turns"]}


def invalid_questions(inputs: dict, outputs: dict | None) -> dict:
    if not outputs:
        return {"key": "invalid_questions", "score": None, "comment": "the scenario failed"}
    q = QuestionCalls.of([Transcript(outputs["turns"], outputs["ai_calls"])])
    return {"key": "invalid_questions", "score": q.invalid_share, "comment": f"{q.invalid}/{q.calls}"}


def summary_metrics(outputs: list[dict | None]) -> list[dict]:
    """The values over the run (DESIGN-M2a §6, item 3)."""
    q = QuestionCalls.of([Transcript(o["turns"], o["ai_calls"]) for o in outputs if o])
    return [
        {"key": "run_invalid_questions", "score": q.invalid_share},
        {"key": "run_failed_questions", "score": q.failed_share},
    ]
