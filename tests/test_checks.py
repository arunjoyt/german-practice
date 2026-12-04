import pytest
from pydantic import ValidationError

from german_practice.checks import normalize_topic, question_errors, question_key, repeats_topic
from german_practice.schemas import Question


def make(**overrides) -> Question:
    fields = dict(
        type="fill_gap",
        difficulty="A2",
        topic="perfekt with sein",
        theme="health",
        prompt="Ich ___ gestern ins Krankenhaus gefahren.",
        meaning_en="I went to the hospital yesterday.",
        accepted_answers=["bin"],
    )
    return Question(**(fields | overrides))


def test_valid_question():
    assert question_errors(make(), answered_count=10) == []


def test_rule1_schema():
    with pytest.raises(ValidationError):
        Question.model_validate({"type": "fill_gap"})


def test_rule2_allowed_values():
    with pytest.raises(ValidationError):
        make(type="multiple_choice")
    with pytest.raises(ValidationError):
        make(difficulty="C1")


@pytest.mark.parametrize("prompt", ["Ich bin müde.", "Ich ___ ___ müde."])
def test_rule3_one_gap(prompt):
    assert question_errors(make(prompt=prompt, accepted_answers=["x"]), 10)


@pytest.mark.parametrize("answers", [[], ["a", "b", "c", "d", "e", "f"], [""], ["x" * 121]])
def test_rule4_accepted_answers(answers):
    assert question_errors(make(accepted_answers=answers), 10)


def test_rule4_translate_needs_answers():
    q = make(type="translate", prompt="I am tired.", accepted_answers=[])
    assert question_errors(q, 10)


def test_rule5_free_write_has_no_answers():
    q = make(type="free_write", prompt="Write 2 sentences about your work.", accepted_answers=["x"])
    assert question_errors(q, 10)
    assert question_errors(q.model_copy(update={"accepted_answers": []}), 10) == []


def test_rule6_prompt_shows_answer():
    q = make(prompt="Ich bin gestern ___ Krankenhaus gefahren.", accepted_answers=["bin"])
    assert question_errors(q, 10)


def test_rule6_whole_words_only():
    q = make(prompt="Er geht in ___ Stadt.", accepted_answers=["in"])
    assert question_errors(q, 10) == ["fill_gap prompt contains an accepted answer"]
    q = make(prompt="Wir gehen ___ das Kino.", accepted_answers=["in"])
    assert question_errors(q, 10) == []  # "Kino" contains "in", but not as a word


def test_rule6_multi_word_answer():
    q = make(prompt="Er ___ nach Hause, er ist nach Hause gegangen.", accepted_answers=["ist nach Hause"])
    assert question_errors(q, 10)


def test_rule7_a1_for_new_learners():
    assert question_errors(make(difficulty="A2"), answered_count=2)
    assert question_errors(make(difficulty="A1"), answered_count=2) == []
    assert question_errors(make(difficulty="A2"), answered_count=3) == []


def test_rule8_lengths():
    assert question_errors(make(prompt="___ " + "a" * 200), 10)
    assert question_errors(make(topic="t" * 41), 10)


def test_topic_normalization():
    assert normalize_topic("  Dativ   Case ") == "dativ case"
    assert normalize_topic("Dativ") == normalize_topic("dativ ")


def test_rule9_same_question_as_a_recent_turn():
    q = make()
    recent = {question_key("fill_gap", "Ich  ___ gestern ins Krankenhaus gefahren")}  # spaces and end punctuation
    assert question_errors(q, 10, recent) == ["the learner saw the same question in the last 20 turns"]
    assert question_errors(q, 10, {question_key("translate", q.prompt)}) == []  # a different type
    assert question_errors(q, 10, {question_key("fill_gap", "Ich ___ gestern ins Kino gegangen.")}) == []


@pytest.mark.parametrize(
    ("previous_topic", "previous_result", "repeats"),
    [
        ("Perfekt with sein ", "correct", True),  # labels compare after normalization
        ("perfekt with sein", None, True),  # an unchecked answer is not wrong
        ("perfekt with sein", "wrong", False),  # a wrong answer allows the same topic again
        ("dativ", "correct", False),
        (None, None, False),  # no previous turn
    ],
)
def test_repeated_topic(previous_topic, previous_result, repeats):
    assert repeats_topic(make(), previous_topic, previous_result) is repeats
