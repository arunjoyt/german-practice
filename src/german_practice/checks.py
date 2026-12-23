"""Question checks (design §8, DESIGN-M4c §2.3): the code checks each question from the tutor before it shows it."""

import re

from german_practice.match import normalize
from german_practice.schemas import Question, QuestionDraft

GAP = "___"
MAX_ACCEPTED = 5
MAX_ANSWER_LEN = 120
MAX_PROMPT_LEN = 200
MAX_MEANING_LEN = 200

_WORD = re.compile(r"\w+")


def draft_errors(d: QuestionDraft) -> list[str]:
    """Return the failed rules of the question call's output. An empty list means the question is valid."""
    if len(d.gap.split()) > 1:
        return ["the gap must be one word"]
    if len(_gap_at(d)) != 1:
        return ["the gap must be in the sentence one time, as a whole word"]
    return question_errors(to_question(d))


def to_question(d: QuestionDraft) -> Question:
    """Put ___ in place of the gap. The gap is the one accepted answer: the tutor checks other answers.

    When the gap is not in the sentence one time, the prompt is the full sentence, so it fails the gap rule.
    """
    gap = d.gap.strip()
    found = _gap_at(d)
    prompt = d.sentence
    if len(found) == 1:
        start, end = found[0].span()
        prompt = d.sentence[:start] + GAP + d.sentence[end:]
    return Question(prompt=prompt, meaning_en=d.meaning_en, accepted_answers=[gap])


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


def _gap_at(d: QuestionDraft) -> list[re.Match]:
    # Whole words only, and the same case: "Bin" at the start of a sentence is not "bin".
    gap = d.gap.strip()
    if not gap:
        return []
    return list(re.finditer(rf"(?<!\w){re.escape(gap)}(?!\w)", d.sentence))
