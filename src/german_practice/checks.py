"""Question checks (design §8, DESIGN-M4c §2.3): the code checks each question from the tutor before it shows it."""

import re

from german_practice.match import normalize
from german_practice.schemas import Question

GAP = "___"
MAX_ACCEPTED = 5
MAX_ANSWER_LEN = 120
MAX_PROMPT_LEN = 200
MAX_MEANING_LEN = 200

_WORD = re.compile(r"\w+")


def question_errors(q: Question) -> list[str]:
    """Return the failed rules. An empty list means the question is valid.

    The Pydantic schema checks that each field is there.
    """
    errors = []
    if q.prompt.count(GAP) != 1:
        errors.append(f"the sentence must contain {GAP} one time")
    if not 1 <= len(q.accepted_answers) <= MAX_ACCEPTED:
        errors.append(f"needs 1 to {MAX_ACCEPTED} accepted answers")
    if any(not 1 <= len(a.strip()) <= MAX_ANSWER_LEN for a in q.accepted_answers):
        errors.append(f"each accepted answer needs 1 to {MAX_ANSWER_LEN} characters")
    if len(q.prompt) > MAX_PROMPT_LEN:
        errors.append(f"the sentence is longer than {MAX_PROMPT_LEN} characters")
    if not 1 <= len(q.meaning_en.strip()) <= MAX_MEANING_LEN:
        errors.append(f"the English meaning needs 1 to {MAX_MEANING_LEN} characters")
    if _shows_answer(q):
        errors.append("the sentence contains an accepted answer")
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
