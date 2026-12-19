"""The mistake rules of SPEC §6.2, with no AI call and no database (DESIGN-M4c §7)."""

import pytest

from german_practice.mistakes import OpenMistake, next_mistake


def wrong(question_id: int, seq: int) -> OpenMistake:
    """A question whose last turn, at seq, had a wrong answer."""
    return OpenMistake(question_id=question_id, last_seq=seq, last_wrong_seq=seq)


def test_no_open_mistake_gives_a_new_question():
    assert next_mistake([], 5) is None


@pytest.mark.parametrize(("next_seq", "expected"), [(2, None), (3, None), (4, 1), (6, 1)])
def test_a_mistake_question_comes_back_3_turns_later(next_seq, expected):
    """The example of SPEC §6.5: wrong at turn 1, back at turn 4."""
    assert next_mistake([wrong(1, 1)], next_seq) == expected


def test_after_each_wrong_answer_it_comes_back_3_turns_later_again():
    again = OpenMistake(question_id=1, last_seq=4, last_wrong_seq=4)  # wrong at 1, and wrong again at 4
    assert next_mistake([again], 6) is None
    assert next_mistake([again], 7) == 1


def test_an_unchecked_answer_waits_for_the_5th_question():
    """Wrong at 1, back at 4 with an unchecked answer: still open, but not due 3 turns after turn 1 again."""
    unchecked = OpenMistake(question_id=1, last_seq=4, last_wrong_seq=1)
    assert next_mistake([unchecked], 6) is None
    assert next_mistake([unchecked], 7) is None
    assert next_mistake([unchecked], 10) == 1


def test_every_5th_question_is_the_oldest_open_mistake():
    mistakes = [wrong(7, 9), wrong(3, 8)]  # neither is due by the 3-turn rule at turn 10
    assert next_mistake(mistakes, 10) == 3


def test_the_5th_question_comes_before_a_due_mistake():
    mistakes = [wrong(2, 2), wrong(6, 7)]  # 6 is due at turn 10; 2 is the oldest
    assert next_mistake(mistakes, 10) == 2


def test_a_question_never_comes_two_turns_in_a_row():
    assert next_mistake([wrong(4, 4)], 5) is None  # the 5th question, but question 4 was the turn before


def test_two_due_mistakes_come_one_after_the_other():
    mistakes = [wrong(1, 1), wrong(2, 2)]  # both due at turn 6 or before
    assert next_mistake(mistakes, 6) == 1
    assert next_mistake([wrong(2, 2), OpenMistake(1, 6, 6)], 7) == 2
