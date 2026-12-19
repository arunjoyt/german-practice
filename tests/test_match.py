import unicodedata

import pytest

from german_practice.match import match, normalize


@pytest.mark.parametrize(
    "answer, accepted, expected",
    [
        ("bin", ["bin"], "exact"),
        ("  bin  ", ["bin"], "exact"),
        ("bin.", ["bin"], "exact"),
        ("bin", ["bin!"], "exact"),
        ("bin..", ["bin"], "no_match"),  # only one final mark is removed
        ("fahrt", ["fährt"], "no_match"),
        ("faehrt", ["fährt"], "exact_spelling"),
        ("Strasse", ["Straße"], "exact_spelling"),
        ("Uebung", ["Übung"], "exact_spelling"),
        ("habe", ["bin"], "no_match"),
        ("Bin", ["bin"], "no_match"),  # case counts (SPEC §6.4)
        ("krankenhaus", ["Krankenhaus"], "no_match"),  # a noun needs its capital letter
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
