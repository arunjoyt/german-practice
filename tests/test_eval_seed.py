"""Seeded history (DESIGN-M2a §14, test 4). No AI calls: the question call uses the fake model."""

import pytest
from pydantic import ValidationError

from evals.scenarios import HISTORIES_DIR
from evals.seed import History, seed_history
from german_practice.mistakes import mistake_topics
from german_practice.practice import Practice
from german_practice.tutor import Tutor
from tests.conftest import add_turn
from tests.fakes import call, make_llm, reply

# The open mistake topics of old_mistakes.yaml, oldest practice first.
OLD_MISTAKES = ["perfekt with sein", "dative articles", "separable verbs"]
NEXT = dict(
    type="fill_gap",
    difficulty="A2",
    topic="dative articles",
    theme="travel",
    prompt="Wir fahren mit ___ Zug.",
    meaning_en="We go by train.",
    accepted_answers=["dem"],
)


def history(name: str) -> History:
    return History.load(HISTORIES_DIR / f"{name}.yaml")


async def test_seeded_turns(db, learner):
    await seed_history(db, learner, history("old_mistakes"))
    turns = sorted(await db.last_turns(learner, 100), key=lambda t: t.seq)
    assert [t.seq for t in turns] == list(range(1, 41))
    assert all(t.source == "tutor" and not t.is_open for t in turns)
    assert [t.asked_at for t in turns] == sorted(t.asked_at for t in turns)
    assert '"days_ago": 9' in turns[0].model_line() and '"days_ago": 0' in turns[-1].model_line()
    gave_up = next(t for t in turns if t.checked_by == "gave_up")
    assert (gave_up.answer, gave_up.result, gave_up.correct_answer) == (None, "wrong", "meiner")


async def test_practice_sees_the_history(db, learner, starters):
    await seed_history(db, learner, history("old_mistakes"))
    assert await mistake_topics(db, learner) == OLD_MISTAKES

    llm, fakes = make_llm(record=db.insert_ai_call, question=[reply(call("Question", **NEXT))])
    card = await Practice(db, starters, Tutor(db, llm)).next_question(learner)

    # A tutor question, not a first starter question, after the 40 seeded turns.
    assert card.seq == 41 and (await db.get_turn(learner, card.turn_id)).source == "tutor"
    question_input = fakes["question"].seen[0][-1].content
    assert "answered_turns: 40" in question_input
    assert "mistake_topics: " + ", ".join(OLD_MISTAKES) in question_input


async def test_long_history(db, learner):
    await seed_history(db, learner, history("long_history"))
    assert await db.answered_count(learner) == 80
    assert set(await mistake_topics(db, learner)) == {"subordinate clauses", "relative clauses", "adjective endings"}


async def test_only_a_new_learner(db, learner):
    await add_turn(db, learner)
    with pytest.raises(ValueError, match="new learner"):
        await seed_history(db, learner, history("old_mistakes"))


@pytest.mark.parametrize(
    "change, error",
    [
        (lambda h: h["turns"].append({"q": "nope", "days_ago": 0, "result": "correct"}), "no question 'nope'"),
        (lambda h: h["turns"].insert(1, {"q": "sein1", "days_ago": 99, "result": "correct"}), "days_ago"),
        (lambda h: h["questions"]["sein1"].update(topic="Sein Present"), "not normalized"),
        (lambda h: h["questions"]["sein1"].update(prompt="Du bist sehr nett."), "___"),
        (lambda h: h["questions"]["sein1"].pop("wrong_answer"), "wrong_answer"),
    ],
)
def test_history_checks(change, error):
    data = history("old_mistakes").model_dump()
    change(data)
    with pytest.raises(ValidationError, match=error):
        History.model_validate(data)
