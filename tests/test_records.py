"""Records reads the saved turns and AI calls of one learner only."""

from german_practice.records import Records
from tests.conftest import add_turn


async def test_reads_only_the_turns_of_the_learner(db, learner):
    other = await db.create_learner()
    first = await add_turn(db, learner, prompt="Ich ___ müde.")
    second = await add_turn(db, learner, prompt="Er ___ hier.")
    records = Records(db)
    assert (await records.turn(learner, first.id)).prompt == "Ich ___ müde."
    assert await records.turn(other, first.id) is None
    assert [t.id for t in await records.last_turns(learner, 10)] == [second.id, first.id]
    assert await records.last_turns(other, 10) == []


async def test_no_ai_calls_for_a_new_learner(db, learner):
    assert await Records(db).ai_calls(learner) == []
