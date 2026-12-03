"""Safe questions (design §9, §15 item 3)."""

from german_practice.checks import RECENT_QUESTIONS
from german_practice.safe import SafePicker
from tests.conftest import add_turn


async def _fill_recent(db, learner, n=RECENT_QUESTIONS):
    for i in range(n):
        await add_turn(db, learner, topic=f"recent {i}", prompt=f"Recent {i} ___.", accepted_answers=["x"])


async def test_tier1_mistake_topic(db, learner, starters):
    await add_turn(
        db,
        learner,
        topic="dativ",
        prompt="Mit ___ Freund.",
        accepted_answers=["dem"],
        result="wrong",
        checked_by="tutor",
    )
    await add_turn(db, learner, topic="other", prompt="Er ___ hier.", accepted_answers=["ist"])
    await _fill_recent(db, learner)
    draft = await SafePicker(db, starters).pick(learner)
    assert draft.source == "safe" and draft.question.prompt == "Mit ___ Freund."


async def test_tier2_proven_question(db, learner, starters):
    await add_turn(db, learner, topic="closed", prompt="Er ___ hier.", accepted_answers=["ist"])
    await add_turn(db, learner, topic="tutor ok", prompt="Sie ___ da.", accepted_answers=["ist"], checked_by="tutor")
    await _fill_recent(db, learner)
    # The tutor-checked correct turn is not in tier 2; the recent turns are excluded.
    for _ in range(20):
        assert (await SafePicker(db, starters).pick(learner)).question.prompt == "Er ___ hier."


async def test_never_free_write(db, learner, starters):
    await add_turn(
        db,
        learner,
        type="free_write",
        prompt="Write about work.",
        accepted_answers=[],
        result="wrong",
        checked_by="tutor",
        topic="work",
    )
    await _fill_recent(db, learner)
    draft = await SafePicker(db, starters).pick(learner)
    assert draft.question.type != "free_write" and draft.source == "starter"


async def test_question_from_16_turns_ago_is_not_used(db, learner, starters):
    """The play of learner cedc2d68: a safe question repeated turn 4 at turn 20 (§8 rule 9, §9)."""
    await add_turn(
        db,
        learner,
        topic="dativ",
        prompt="Mit ___ Freund.",
        accepted_answers=["dem"],
        result="wrong",
        checked_by="tutor",
    )
    await _fill_recent(db, learner, 15)
    draft = await SafePicker(db, starters).pick(learner)
    assert draft.question.prompt != "Mit ___ Freund."


async def test_recent_copy_is_not_used_again(db, learner, starters):
    old = await add_turn(
        db,
        learner,
        topic="dativ",
        prompt="Mit ___ Freund.",
        accepted_answers=["dem"],
        result="wrong",
        checked_by="tutor",
    )
    await _fill_recent(db, learner, RECENT_QUESTIONS - 1)
    # A safe copy of the same question, with a new turn ID, is in the last 20 turns.
    await add_turn(db, learner, topic="dativ", prompt="Mit  ___ Freund!", accepted_answers=["dem"], source="safe")
    draft = await SafePicker(db, starters).pick(learner)
    assert draft.question.prompt != old.prompt
    assert draft.source == "starter"


async def test_copy_keeps_starter_id(db, learner, starters):
    await add_turn(
        db,
        learner,
        topic="sein present",
        prompt="Ich ___ müde.",
        accepted_answers=["bin"],
        source="starter",
        starter_id="s01",
        result="wrong",
        checked_by="tutor",
    )
    await _fill_recent(db, learner)
    draft = await SafePicker(db, starters).pick(learner)
    assert (draft.source, draft.starter_id) == ("safe", "s01")


async def test_tier3_starter_not_recent(db, learner, starters):
    await add_turn(
        db,
        learner,
        source="starter",
        starter_id="s01",
        prompt="Ich ___ müde.",
        accepted_answers=["bin"],
        checked_by="tutor",
    )
    for _ in range(30):
        draft = await SafePicker(db, starters).pick(learner)
        assert draft.source == "starter" and draft.starter_id not in (None, "s01")


async def test_tier3_all_recent_takes_oldest(db, learner, starters):
    for q in starters.active:
        await add_turn(
            db,
            learner,
            source="starter",
            starter_id=q.id,
            type=q.type,
            prompt=q.prompt,
            accepted_answers=q.accepted_answers,
            meaning_en=None,
            checked_by="tutor",
        )
    draft = await SafePicker(db, starters).pick(learner)
    assert draft.starter_id == starters.active[0].id
