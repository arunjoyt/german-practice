"""The question checks (DESIGN-M4c §2.3): one test for each reason that a question is not valid."""

import pytest
from pydantic import ValidationError

from german_practice.checks import question_errors
from german_practice.schemas import Question


def make(**overrides) -> Question:
    fields = dict(
        theme="health",
        prompt="Ich ___ gestern ins Krankenhaus gefahren.",
        meaning_en="I went to the hospital yesterday.",
        accepted_answers=["bin"],
    )
    return Question(**(fields | overrides))


def test_valid_question():
    assert question_errors(make()) == []


@pytest.mark.parametrize("missing", ["theme", "prompt", "meaning_en", "accepted_answers"])
def test_each_field_is_required(missing):
    fields = make().model_dump()
    del fields[missing]
    with pytest.raises(ValidationError):
        Question.model_validate(fields)


@pytest.mark.parametrize("prompt", ["Ich bin müde.", "Ich ___ ___ müde."])
def test_one_gap(prompt):
    assert question_errors(make(prompt=prompt, accepted_answers=["x"])) == ["the sentence must contain ___ one time"]


@pytest.mark.parametrize("answers", [[], ["a", "b", "c", "d", "e", "f"]])
def test_number_of_accepted_answers(answers):
    assert "needs 1 to 5 accepted answers" in question_errors(make(accepted_answers=answers))


@pytest.mark.parametrize("answer", ["", "  ", "x" * 121])
def test_length_of_an_accepted_answer(answer):
    assert question_errors(make(accepted_answers=[answer])) == ["each accepted answer needs 1 to 120 characters"]


def test_length_of_the_sentence():
    assert question_errors(make(prompt="___ " + "a" * 200)) == ["the sentence is longer than 200 characters"]


@pytest.mark.parametrize("meaning", ["", "   ", "a" * 201])
def test_english_meaning(meaning):
    assert question_errors(make(meaning_en=meaning)) == ["the English meaning needs 1 to 200 characters"]


def test_sentence_shows_an_answer():
    q = make(prompt="Ich bin gestern ___ Krankenhaus gefahren.", accepted_answers=["bin"])
    assert question_errors(q) == ["the sentence contains an accepted answer"]


def test_sentence_shows_an_answer_with_another_case_or_spelling():
    assert question_errors(make(prompt="Bin ich ___ gefahren?", accepted_answers=["bin"]))
    assert question_errors(make(prompt="Er ___ nach Hause, er fährt gern.", accepted_answers=["faehrt"]))


def test_whole_words_only():
    q = make(prompt="Er geht in ___ Stadt.", accepted_answers=["in"])
    assert question_errors(q) == ["the sentence contains an accepted answer"]
    q = make(prompt="Wir gehen ___ das Kino.", accepted_answers=["in"])
    assert question_errors(q) == []  # "Kino" contains "in", but not as a word


def test_answer_of_several_words():
    assert question_errors(make(prompt="Wir fahren ___ nach Köln, am Montag.", accepted_answers=["am Montag"]))
    assert question_errors(make(prompt="Wir fahren ___ nach Köln.", accepted_answers=["am Montag"])) == []
