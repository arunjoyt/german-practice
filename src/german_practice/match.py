"""Exact match of an answer against the accepted answers (design §7, SPEC §6.4)."""

import re
import unicodedata

from german_practice.schemas import MatchResult

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})
_SPACES = re.compile(r"\s+")


def match(answer: str, accepted: list[str]) -> MatchResult:
    """Return exact, exact_spelling, or no_match."""
    return find_match(answer, accepted)[0]


def find_match(answer: str, accepted: list[str]) -> tuple[MatchResult, str | None]:
    """Also return the accepted answer that matched: the feedback shows it as the spelling."""
    if found := _first_match(answer, accepted, fold=False):
        return "exact", found
    if found := _first_match(answer, accepted, fold=True):
        return "exact_spelling", found
    return "no_match", None


def normalize(text: str) -> str:
    """All three steps of §7. The question checks use it to find an answer in the sentence."""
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


def _first_match(answer: str, accepted: list[str], fold: bool) -> str | None:
    learner = _prepare(answer, fold)
    for option in accepted:
        if learner == _prepare(option, fold):
            return option
    return None


def _prepare(text: str, fold: bool) -> str:
    text = strip_end_punctuation(clean_spaces(nfc(text)))
    return fold_umlauts(text) if fold else text
