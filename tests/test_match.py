import unicodedata

import pytest

from german_practice.match import match, normalize, spelling_reason


@pytest.mark.parametrize(
    "answer, accepted, expected",
    [
        ("bin", ["bin"], "exact"),
        ("  bin  ", ["bin"], "exact"),
        ("bin.", ["bin"], "spelling"),  # punctuation counts (SPEC §6.4)
        ("bin", ["bin!"], "spelling"),
        ("bin..", ["bin"], "no_match"),
        ("fahrt", ["fährt"], "no_match"),  # a missing letter is not only spelling: the tutor checks it
        ("faehrt", ["fährt"], "spelling"),  # umlauts count
        ("Strasse", ["Straße"], "spelling"),
        ("Uebung", ["Übung"], "spelling"),
        ("habe", ["bin"], "no_match"),
        ("Bin", ["bin"], "spelling"),  # case counts (SPEC §6.4)
        ("krankenhaus", ["Krankenhaus"], "spelling"),  # a noun needs its capital letter
    ],
)
def test_match(answer, accepted, expected):
    assert match(answer, accepted) == expected


def test_nfc_decomposed_umlaut_is_exact():
    decomposed = unicodedata.normalize("NFD", "fährt")
    assert decomposed != "fährt"
    assert match(decomposed, ["fährt"]) == "exact"


def test_many_spaces_are_one():
    assert match("am   Montag", ["am Montag"]) == "exact"


def test_normalize_all_steps():
    assert normalize("  Grüße  aus  Köln! ") == "Gruesse aus Koeln"


@pytest.mark.parametrize(
    "answer, correct, reason",
    [
        ("faehrt", "fährt", "Check the spelling: 'ä' not 'ae'."),
        ("ich", "Ich", "Check the spelling: the capital letters."),
        ("bin.", "bin", "Check the spelling: no '.' at the end."),
        ("bin", "bin!", "Check the spelling: '!' at the end."),
        ("strasse", "Straße", "Check the spelling: 'ß' not 'ss' and the capital letters."),
        ("Faehrt?", "fährt", "Check the spelling: 'ä' not 'ae', the capital letters and no '?' at the end."),
    ],
)
def test_spelling_reason_names_each_difference(answer, correct, reason):
    assert match(answer, [correct]) == "spelling"
    assert spelling_reason(answer, correct) == reason
