"""Question checks (design §8) and topic label normalization (§8.1)."""

import re

from german_practice.match import normalize
from german_practice.schemas import Question

GAP = "___"
MAX_ACCEPTED = 5
MAX_ANSWER_LEN = 120
MAX_PROMPT_LEN = 200
MAX_TOPIC_LEN = 40
A1_ONLY_UNTIL = 3  # answered turns (SPEC §7.2)

_WORD = re.compile(r"\w+")


def question_errors(question: Question, answered_count: int) -> list[str]:
    """Return the failed rules. An empty list means the question is valid.

    Rules 1 and 2 (schema and allowed values) are enforced by the Pydantic schema.
    """
    errors = _shape_errors(question)
    if question.type == "fill_gap" and _shows_answer(question):
        errors.append("fill_gap prompt contains an accepted answer")
    if answered_count < A1_ONLY_UNTIL and question.difficulty != "A1":
        errors.append(f"difficulty must be A1 before {A1_ONLY_UNTIL} answered turns")
    return errors


def normalize_topic(topic: str) -> str:
    return " ".join(topic.lower().split())


def _shape_errors(q: Question) -> list[str]:
    errors = []
    if q.type == "fill_gap" and q.prompt.count(GAP) != 1:
        errors.append("fill_gap prompt must contain ___ one time")
    if q.type == "free_write":
        if q.accepted_answers:
            errors.append("free_write must have no accepted answers")
    elif not 1 <= len(q.accepted_answers) <= MAX_ACCEPTED:
        errors.append(f"needs 1 to {MAX_ACCEPTED} accepted answers")
    if any(not 1 <= len(a.strip()) <= MAX_ANSWER_LEN for a in q.accepted_answers):
        errors.append(f"each accepted answer needs 1 to {MAX_ANSWER_LEN} characters")
    if len(q.prompt) > MAX_PROMPT_LEN:
        errors.append(f"prompt is longer than {MAX_PROMPT_LEN} characters")
    if not normalize_topic(q.topic) or len(normalize_topic(q.topic)) > MAX_TOPIC_LEN:
        errors.append(f"topic needs 1 to {MAX_TOPIC_LEN} characters")
    return errors


def _shows_answer(q: Question) -> bool:
    prompt_words = _words(q.prompt)
    return any(_contains_run(prompt_words, _words(a)) for a in q.accepted_answers)


def _words(text: str) -> list[str]:
    # Case-insensitive: "Bin" at the start of a sentence still shows "bin".
    return _WORD.findall(normalize(text).casefold())


def _contains_run(words: list[str], run: list[str]) -> bool:
    n = len(run)
    return n > 0 and any(words[i : i + n] == run for i in range(len(words) - n + 1))
