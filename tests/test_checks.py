"""The question checks (DESIGN-M4c §2.3): one test for each reason that a question is not valid."""

import pytest
from pydantic import ValidationError

from german_practice.checks import draft_errors, question_errors, to_question
from german_practice.schemas import Question, QuestionDraft


def make(**overrides) -> Question:
    fields = dict(
        prompt="Ich ___ gestern ins Krankenhaus gefahren.",
        meaning_en="I went to the hospital yesterday.",
        accepted_answers=["bin"],
    )
    return Question(**(fields | overrides))


def test_valid_question():
    assert question_errors(make()) == []


@pytest.mark.parametrize("missing", ["prompt", "meaning_en", "accepted_answers"])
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


GAP_RULE = "the gap must be in the sentence one time, as a whole word"


def draft(sentence="Ich bin gestern ins Krankenhaus gefahren.", gap="bin") -> QuestionDraft:
    return QuestionDraft(sentence=sentence, meaning_en="I went to the hospital yesterday.", gap=gap)


def test_the_code_puts_the_gap_in_the_sentence():
    q = to_question(draft())
    assert (q.prompt, q.accepted_answers) == ("Ich ___ gestern ins Krankenhaus gefahren.", ["bin"])
    assert draft_errors(draft()) == []


def test_spaces_around_the_gap_do_not_count():
    d = draft("Wir fahren am Montag nach Köln.", " Montag ")
    assert to_question(d).prompt == "Wir fahren am ___ nach Köln." and to_question(d).accepted_answers == ["Montag"]
    assert draft_errors(d) == []


def test_the_gap_is_one_word():
    """SPEC §6.4."""
    assert draft_errors(draft("Wir fahren am Montag nach Köln.", "am Montag")) == ["the gap must be one word"]


@pytest.mark.parametrize(
    ("sentence", "gap"),
    [
        ("Ich bin müde.", "war"),  # not in the sentence
        ("Ich bin müde.", ""),
        ("Ich bin müde.", "Bin"),  # another case
        ("Wir gehen in das Kino.", "Kin"),  # part of a word
        ("Ich sehe die Frau und die Katze.", "die"),  # two times: the gap is not clear
    ],
)
def test_the_gap_must_be_in_the_sentence_one_time(sentence, gap):
    d = draft(sentence, gap)
    assert draft_errors(d) == [GAP_RULE]
    assert to_question(d).prompt == sentence  # the report shows the sentence as it came


def test_a_draft_gets_the_question_checks_too():
    d = draft("Bin ich müde? Ja, ich bin müde.", "bin")  # "Bin" stays in the sentence
    assert draft_errors(d) == ["the sentence contains an accepted answer"]
