"""Exact match of an answer against the accepted answers (design §7, SPEC §6.4)."""

import re
import unicodedata

from german_practice.schemas import MatchResult, QuestionType

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})
_SPACES = re.compile(r"\s+")


def match(answer: str, accepted: list[str], qtype: QuestionType) -> MatchResult:
    """Return exact, exact_spelling, or no_match."""
    return find_match(answer, accepted, qtype)[0]


def find_match(answer: str, accepted: list[str], qtype: QuestionType) -> tuple[MatchResult, str | None]:
    """Also return the accepted answer that matched: the feedback shows it as the spelling."""
    if found := _first_match(answer, accepted, qtype, fold=False):
        return "exact", found
    if found := _first_match(answer, accepted, qtype, fold=True):
        return "exact_spelling", found
    return "no_match", None


def normalize(text: str) -> str:
    """All three steps of §7. Used to compare questions by text (safe questions, §9)."""
    return fold_umlauts(strip_end_punctuation(clean_spaces(nfc(text))))


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def clean_input(text: str) -> str:
    """NFC, and \n for each line break. Clients can send \r\n, but count it as 1 character."""
    return nfc(text.replace("\r\n", "\n"))


def clean_spaces(text: str) -> str:
    return _SPACES.sub(" ", text).strip()


def strip_end_punctuation(text: str) -> str:
    return text[:-1] if text[-1:] in (".", "!", "?") else text


def fold_umlauts(text: str) -> str:
    return text.translate(_UMLAUTS)


def _first_match(answer: str, accepted: list[str], qtype: QuestionType, fold: bool) -> str | None:
    learner = _prepare(answer, fold)
    for option in accepted:
        target = _prepare(option, fold)
        candidate = _fix_first_letter(learner, target) if qtype == "translate" else learner
        if candidate == target:
            return option
    return None


def _prepare(text: str, fold: bool) -> str:
    text = strip_end_punctuation(clean_spaces(nfc(text)))
    return fold_umlauts(text) if fold else text


def _fix_first_letter(answer: str, target: str) -> str:
    # Only the first letter: noun capitals inside the sentence still count.
    if answer and target and target[0].isupper() and answer[0] == target[0].lower():
        return target[0] + answer[1:]
    return answer
