"""Exact match of an answer against the accepted answers, and spelling mistakes (design §7, SPEC §6.4)."""

import re
import unicodedata

from german_practice.schemas import MatchResult

_UMLAUTS = {"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"}
_FOLD = str.maketrans(_UMLAUTS)
_END_MARKS = (".", "!", "?")
_SPACES = re.compile(r"\s+")


def match(answer: str, accepted: list[str]) -> MatchResult:
    """Return exact, spelling, or no_match."""
    return find_match(answer, accepted)[0]


def find_match(answer: str, accepted: list[str]) -> tuple[MatchResult, str | None]:
    """Also return the accepted answer that matched.

    exact: only spaces differ. spelling: only capital letters, umlauts, or the end mark differ, so the
    answer is wrong (SPEC §6.4).
    """
    learner = clean_spaces(nfc(answer))
    options = [(option, clean_spaces(nfc(option))) for option in accepted]
    for option, text in options:
        if learner == text:
            return "exact", option
    for option, text in options:
        if _loose(learner) == _loose(text):
            return "spelling", option
    return "no_match", None


def spelling_reason(answer: str, correct: str) -> str:
    """One sentence that names each spelling difference of a "spelling" match."""
    learner, text = clean_spaces(nfc(answer)), clean_spaces(nfc(correct))
    found = [*_umlaut_differences(learner, text), *_case_difference(learner, text), *_mark_difference(learner, text)]
    return f"Check the spelling: {_and(found or ['the letters'])}."


def normalize(text: str) -> str:
    """Loose on purpose: the question checks use it to find an answer in the sentence, also as "fuer" for "für"."""
    return fold_umlauts(strip_end_punctuation(clean_spaces(nfc(text))))


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def clean_input(text: str) -> str:
    """NFC, and \n for each line break. Clients can send \r\n, but count it as 1 character."""
    return nfc(text.replace("\r\n", "\n"))


def clean_spaces(text: str) -> str:
    return _SPACES.sub(" ", text).strip()


def strip_end_punctuation(text: str) -> str:
    return text[:-1] if text[-1:] in _END_MARKS else text


def fold_umlauts(text: str) -> str:
    return text.translate(_FOLD)


def _loose(text: str) -> str:
    return _letters(text).lower()


def _letters(text: str) -> str:
    """The text with umlauts written out and no end mark: only capital letters can still differ."""
    return fold_umlauts(strip_end_punctuation(text))


def _umlaut_differences(learner: str, text: str) -> list[str]:
    # lower(), not casefold(): casefold() changes "ß" to "ss".
    learner, text = learner.lower(), text.lower()
    return [f"'{ch}' not '{_UMLAUTS[ch]}'" for ch in dict.fromkeys(text) if ch in _UMLAUTS and ch not in learner]


def _case_difference(learner: str, text: str) -> list[str]:
    return ["the capital letters"] if _letters(learner) != _letters(text) else []


def _mark_difference(learner: str, text: str) -> list[str]:
    mark, wanted = learner[-1:] if learner[-1:] in _END_MARKS else "", text[-1:] if text[-1:] in _END_MARKS else ""
    if mark == wanted:
        return []
    return [f"'{wanted}' at the end"] if wanted else [f"no '{mark}' at the end"]


def _and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"
