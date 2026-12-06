"""The counts with no target (DESIGN-M2a §4 and §3.1), for all scenarios of a run."""

import re
from collections import Counter
from dataclasses import dataclass, field
from itertools import groupby

from evals.metrics import Transcript
from german_practice.match import normalize

_WORD = re.compile(r"\w+")


@dataclass
class Counts:
    played_turns: int = 0
    question_types: Counter[str] = field(default_factory=Counter)
    question_turns: int = 0  # turns with at least one question call
    invalid_first_try: int = 0
    invalid_second_try: int = 0
    safe_questions: int = 0
    repeated_topics: int = 0  # ai_calls with outcome ok_repeated_topic (§11)
    one_word_changed: int = 0  # issue #8
    free_write_persona_correct: int = 0
    free_write_app_wrong: int = 0  # of those, the app recorded wrong

    def add(self, tr: Transcript) -> None:
        self.played_turns += len(tr.played)
        self.question_types.update(t["type"] for t in tr.played)
        self.safe_questions += sum(is_safe(t) for t in tr.played)
        self.one_word_changed += one_word_changed(tr)
        self._add_question_calls(tr.ai_calls)
        self._add_free_write(tr)

    def _add_question_calls(self, ai_calls: list[dict]) -> None:
        """A turn has one question call, or two when the first question was not valid (DESIGN-M1 §8.2).

        A call has no turn_id when its turn was never saved, for example in a scenario that failed.
        Such a call has no turn to group by, but its outcome still counts.
        """
        questions = [c for c in ai_calls if c["kind"] == "question"]
        linked = sorted((c for c in questions if c["turn_id"] is not None), key=lambda c: (c["turn_id"], c["id"]))
        for _, group in groupby(linked, key=lambda c: c["turn_id"]):
            tries = [c["outcome"] for c in group]
            self.question_turns += 1
            self.invalid_first_try += tries[0] == "invalid_question"
            self.invalid_second_try += len(tries) > 1 and tries[1] == "invalid_question"
        self.repeated_topics += sum(c["outcome"] == "ok_repeated_topic" for c in questions)

    def _add_free_write(self, tr: Transcript) -> None:
        """A free_write turn where the persona decided correct (§3.1). persona_rule is null for that."""
        decided = [
            t for t in tr.played if t["type"] == "free_write" and "persona_rule" in t and t["persona_rule"] is None
        ]
        self.free_write_persona_correct += len(decided)
        self.free_write_app_wrong += sum(t["result"] == "wrong" for t in decided)


def is_safe(turn: dict) -> bool:
    """The last safe tier copies a starter question with source=starter (DESIGN-M1 §9). Only the
    first turn of a learner is a real starter turn."""
    return turn["source"] == "safe" or (turn["source"] == "starter" and turn["seq"] > 1)


def one_word_changed(tr: Transcript) -> int:
    """Played questions whose prompt differs from an earlier prompt of the learner by one word."""
    count = 0
    for i in range(tr.first_played, len(tr.turns)):
        words = _words(tr.turns[i]["prompt"])
        count += any(_one_word_apart(words, _words(t["prompt"])) for t in tr.turns[:i])
    return count


def _one_word_apart(a: list[str], b: list[str]) -> bool:
    """One word replaced, added, or removed."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b, strict=True)) == 1
    short, long = sorted((a, b), key=len)
    return any(long[:i] + long[i + 1 :] == short for i in range(len(long)))


def _words(text: str) -> list[str]:
    return _WORD.findall(normalize(text).casefold())
