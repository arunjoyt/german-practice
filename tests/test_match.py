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
        ("Bin", ["bin"], "no_match"),  # case counts in fill_gap
    ],
)
def test_fill_gap(answer, accepted, expected):
    assert match(answer, accepted, "fill_gap") == expected


def test_nfc_decomposed_umlaut_is_exact():
    decomposed = unicodedata.normalize("NFD", "fährt")
    assert decomposed != "fährt"
    assert match(decomposed, ["fährt"], "fill_gap") == "exact"


def test_many_spaces_are_one():
    assert match("Ich   wohne  in Berlin", ["Ich wohne in Berlin."], "translate") == "exact"


ACCEPTED = ["Ich arbeite in einem Krankenhaus."]


def test_translate_lower_case_first_letter_is_exact():
    assert match("ich arbeite in einem Krankenhaus", ACCEPTED, "translate") == "exact"


def test_translate_lower_case_noun_is_rejected():
    assert match("ich arbeite in einem krankenhaus", ACCEPTED, "translate") == "no_match"


def test_fill_gap_lower_case_noun_is_rejected():
    assert match("krankenhaus", ["Krankenhaus"], "fill_gap") == "no_match"


def test_translate_first_letter_with_umlaut_fold():
    assert match("aepfel sind rot", ["Äpfel sind rot."], "translate") == "exact_spelling"


def test_normalize_all_steps():
    assert normalize("  Grüße  aus  Köln! ") == "Gruesse aus Koeln"
