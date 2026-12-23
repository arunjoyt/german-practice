"""The question check results of a run (DESIGN-M2b §2.1), and the question metrics of SPEC §11 from the labels."""

from dataclasses import dataclass

from evals.sheet import RowLabels


@dataclass(frozen=True)
class QuestionMetric:
    """A SPEC §11 metric: the share of the labeled questions with the label `counts` for one item."""

    item: str
    name: str
    counts: bool
    target: str
    margin: int  # percentage points

    def count(self, rows: list[RowLabels]) -> "Share":
        labels = [r.items[self.item] for r in rows if self.item in r.items]
        return Share(sum(label is self.counts for label in labels), len(labels))


@dataclass(frozen=True)
class Share:
    n: int
    of: int

    @property
    def points(self) -> float | None:
        """The share in percentage points. None when no question has a label."""
        return 100 * self.n / self.of if self.of else None


QUESTION_METRICS = (
    QuestionMetric("correct_german", "Questions that are not correct German", False, "Less than 2%", 1),
    QuestionMetric("a1", "Questions at A1 level", True, "90% or more", 5),
    QuestionMetric("meaning_matches", "Questions whose English meaning matches", True, "95% or more", 3),
)


def fully_labeled(rows: list[RowLabels]) -> bool:
    """Only a run with a value for each metric can be a baseline (DESIGN-M2b §2.4)."""
    return all(m.count(rows).of for m in QUESTION_METRICS)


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
        """The share of the requests that gave a question that passes the question check. Only these are labeled."""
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
