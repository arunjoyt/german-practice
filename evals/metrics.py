"""The question check results of a run (DESIGN-M2b §2.1). The four metrics of SPEC §11 come with the judges."""

from dataclasses import dataclass


@dataclass
class QuestionCounts:
    """The question rows of a run. Each row is one request for a question."""

    asked: int = 0
    valid: int = 0
    invalid: int = 0  # the question failed the question check
    timeout: int = 0
    error: int = 0  # the call failed, or the row failed before the call ended

    @classmethod
    def of(cls, outcomes: list[str | None]) -> "QuestionCounts":
        q = cls()
        for outcome in outcomes:
            q.add(outcome)
        return q

    def add(self, outcome: str | None) -> None:
        self.asked += 1
        if outcome == "ok":
            self.valid += 1
        elif outcome == "invalid_question":
            self.invalid += 1
        elif outcome == "timeout":
            self.timeout += 1
        else:
            self.error += 1

    @property
    def valid_share(self) -> float | None:
        """The share of the requests that gave a question that passes the question check. Only these are scored."""
        return self.valid / self.asked if self.asked else None


def question_check(inputs: dict, outputs: dict | None) -> dict:
    """1 when the tutor gave a question that passes the question check."""
    if not outputs:
        return {"key": "question_check", "score": None, "comment": "the row failed"}
    comment = "; ".join(outputs["check_errors"]) or outputs["detail"] or None
    return {"key": "question_check", "score": float(outputs["outcome"] == "ok"), "comment": comment}


def summary_metrics(outputs: list[dict | None]) -> list[dict]:
    q = QuestionCounts.of([o["outcome"] if o else None for o in outputs])
    return [{"key": "run_valid_questions", "score": q.valid_share}]
