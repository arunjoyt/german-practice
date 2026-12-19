"""The mistake rules (SPEC §6.2, DESIGN-M4c §2.2): which mistake question comes next. No AI call.

The rules read only the turn log (ADR 0002). A question is identified by its first turn: a mistake question that
comes back is a new turn with the same question.
"""

from dataclasses import dataclass

COMES_BACK_AFTER = 3  # turns after a wrong answer
OLDEST_EVERY = 5  # every 5th question is the oldest open mistake question


@dataclass(frozen=True)
class OpenMistake:
    """A question whose most recent checked answer is wrong."""

    question_id: int  # the first turn of the question
    last_seq: int  # the newest turn of the question
    last_wrong_seq: int  # the newest turn of the question with a wrong answer


def next_mistake(mistakes: list[OpenMistake], next_seq: int) -> int | None:
    """The question_id of the mistake question for the turn next_seq, or None when the tutor writes a new question.

    1. Every 5th question is the oldest open mistake question.
    2. Else a mistake question comes back 3 turns after its last wrong answer. After an unchecked answer, it waits
       for rule 1, because an unchecked answer does not open or close it.

    A question never comes in two turns in a row.
    """
    ready = [m for m in mistakes if m.last_seq < next_seq - 1]
    if next_seq % OLDEST_EVERY == 0 and ready:
        return min(m.question_id for m in ready)
    due = [m for m in ready if m.last_seq == m.last_wrong_seq and next_seq >= m.last_wrong_seq + COMES_BACK_AFTER]
    if due:
        return min(due, key=lambda m: (m.last_wrong_seq, m.question_id)).question_id
    return None
