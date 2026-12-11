"""Flow tests for the module interface (design §15, item 5). No AI calls."""

import asyncio
from uuid import uuid4

import pytest

from german_practice.llm import AICallFailed
from german_practice.mistakes import mistake_topics
from german_practice.practice import NotFound, Rejected, TutorUnavailable
from german_practice.schemas import WhyResult
from tests.conftest import add_answers, add_open_turn, add_turn
from tests.fakes import Slow, StubTutor, call, check, make_llm, make_practice, reply, stub_practice

Q = dict(
    type="fill_gap",
    difficulty="A1",
    topic="Dativ ",
    theme="daily life",
    prompt="Ich helfe ___ Mann.",
    meaning_en=None,
    accepted_answers=["dem"],
)
FILL = {}  # the default question of conftest: "Ich ___ müde."
TRANSLATE = dict(
    type="translate",
    prompt="I drive to Munich today.",
    meaning_en=None,
    accepted_answers=["Ich fahre heute nach München."],
    topic="word order",
)
FREE = dict(
    type="free_write",
    prompt="Write 2 sentences about your work.",
    meaning_en=None,
    accepted_answers=[],
    topic="free writing",
    difficulty="A2",
)


@pytest.fixture
def stub(db, starters):
    """Practice with a plain stub tutor, for the rules of Practice itself."""

    def make(**queued):
        tutor = StubTutor(**queued)
        return stub_practice(db, starters, tutor), tutor

    return make


@pytest.fixture
def build(db, starters):
    """Practice with the real Tutor and LLM around a fake chat model, for the AI call flow and its ai_calls rows."""

    def make(**replies):
        llm, fakes = make_llm(record=db.insert_ai_call, time_limits={"check": 0.2}, **replies)
        return make_practice(db, starters, llm), fakes

    return make


async def test_first_question_is_starter_without_ai_call(stub, db, learner, starters):
    practice, tutor = stub()
    card = await practice.open_app(learner)
    turn = await db.get_turn(learner, card.turn_id)
    assert turn.source == "starter" and not starters.get(turn.starter_id).preview
    assert tutor.total_calls == 0
    assert (await practice.open_app(learner)).turn_id == card.turn_id  # the open card again


async def test_create_learner_keeps_a_given_id(stub):
    practice, _ = stub()
    learner = uuid4()
    assert await practice.create_learner(learner) == learner
    assert await practice.create_learner(learner) == learner  # a second time changes nothing
    assert (await practice.open_app(learner)).seq == 1


async def test_create_learner_makes_a_new_id(stub):
    practice, _ = stub()
    first, second = await practice.create_learner(), await practice.create_learner()
    assert first != second
    assert (await practice.open_app(first)).seq == 1


async def test_unknown_learner(stub):
    practice, _ = stub()
    with pytest.raises(NotFound):
        await practice.open_app(uuid4())


async def test_turn_of_other_learner(stub, db, learner):
    practice, _ = stub()
    turn = await add_open_turn(db, await db.create_learner())
    with pytest.raises(NotFound):
        await practice.submit_answer(learner, turn.id, "bin")


async def test_same_answer_twice_returns_saved_feedback(stub, db, learner):
    practice, tutor = stub(check=[check(False, "bin", "With 'ich', use 'bin'.")])
    turn = await add_open_turn(db, learner)
    first = await practice.submit_answer(learner, turn.id, "habe")
    second = await practice.submit_answer(learner, turn.id, "habe")
    assert first == second and first.result == "wrong" and first.reason == "With 'ich', use 'bin'."
    assert tutor.calls["check"] == 1


async def test_exact_and_spelling(stub, db, learner):
    practice, tutor = stub()
    turn = await add_open_turn(db, learner, prompt="Er ___ nach Hause.", accepted_answers=["fährt"])
    fb = await practice.submit_answer(learner, turn.id, "faehrt")
    assert (fb.result, fb.checked_by, fb.correct_answer) == ("correct", "exact_spelling", "fährt")
    assert tutor.total_calls == 0


@pytest.mark.parametrize("answer, qtype", [("   ", {}), ("x" * 301, {}), ("x" * 1001, FREE)])
async def test_empty_or_too_long_answer(stub, db, learner, answer, qtype):
    practice, tutor = stub()
    turn = await add_open_turn(db, learner, **qtype)
    with pytest.raises(Rejected):
        await practice.submit_answer(learner, turn.id, answer)
    assert tutor.total_calls == 0 and (await db.get_turn(learner, turn.id)).is_open


async def test_free_write_allows_long_answer(stub, db, learner):
    practice, _ = stub(check=[check(True, "x" * 900)])
    turn = await add_open_turn(db, learner, **FREE)
    assert (await practice.submit_answer(learner, turn.id, "x" * 900)).result == "correct"


async def test_line_break_counts_as_one_character(stub, db, learner):
    practice, _ = stub(check=[check(True, "x")])
    turn = await add_open_turn(db, learner, **FREE)
    answer = "\r\n".join(["x" * 49] * 20)  # 999 characters with "\n", 1018 with "\r\n"
    fb = await practice.submit_answer(learner, turn.id, answer)
    assert fb.answer == answer.replace("\r\n", "\n")


async def test_next_question_at_the_same_time_makes_one_open_turn(build, db, learner):
    practice, _ = build(question=[Slow(0.1, reply(call("Question", **Q)))] * 2)
    await add_turn(db, learner)
    first, second = await asyncio.gather(practice.next_question(learner), practice.next_question(learner))
    assert first == second
    assert [t.id for t in await db.last_turns(learner) if t.is_open] == [first.turn_id]
    # Both requests made a question call. Only the call of the saved turn is linked to it (DESIGN-M3 §2.5).
    rows = await db.ai_calls_for(learner)
    assert sorted([r["turn_id"] for r in rows], key=str) == sorted([first.turn_id, None], key=str)


async def test_answers_at_the_same_time_save_one_result(build, db, learner):
    """A double tap: both requests read the open turn and make a check call, but only one result is saved."""
    wrong = call("CheckResult", correct=False, correct_answer="bin", reason="With 'ich', use 'bin'.")
    right = call("CheckResult", correct=True, correct_answer="habe", reason="")
    practice, fakes = build(check=[Slow(0.1, reply(wrong)), Slow(0.1, reply(right))])
    turn = await add_open_turn(db, learner)
    first, second = await asyncio.gather(
        practice.submit_answer(learner, turn.id, "habe"), practice.submit_answer(learner, turn.id, "habe")
    )
    saved = await db.get_turn(learner, turn.id)
    assert fakes["check"].calls == 2
    assert first == second and (first.result, first.checked_by) == (saved.result, "tutor")


async def test_give_up_while_an_answer_is_checked(build, db, learner):
    """The give up saves first, so the answer gets the give up feedback and its own result is not saved."""
    practice, _ = build(check=[Slow(0.1, reply(call("CheckResult", correct=True, correct_answer="x", reason="")))])
    turn = await add_open_turn(db, learner)
    answered, gave_up = await asyncio.gather(
        practice.submit_answer(learner, turn.id, "habe"), practice.give_up(learner, turn.id)
    )
    assert answered == gave_up and (gave_up.checked_by, gave_up.answer) == ("gave_up", None)


@pytest.mark.parametrize("fields, shown", [(FILL, "bin"), (TRANSLATE, "Ich fahre heute nach München."), (FREE, None)])
@pytest.mark.parametrize("failure", ["timeout", "schema"])
async def test_check_call_fails(build, db, learner, fields, shown, failure):
    good = reply(call("CheckResult", correct=True, correct_answer="x", reason=""))
    bad = Slow(1, good) if failure == "timeout" else reply(call("CheckResult", correct="maybe"))
    practice, _ = build(check=[bad])
    turn = await add_open_turn(db, learner, **fields)
    fb = await practice.submit_answer(learner, turn.id, "something else")
    assert (fb.result, fb.checked_by, fb.correct_answer, fb.reason, fb.can_ask_why) == (
        None,
        "none",
        shown,
        None,
        False,
    )
    assert turn.topic not in await mistake_topics(db, learner)
    row = (await db.ai_calls_for(learner))[-1]
    assert row["outcome"] == ("timeout" if failure == "timeout" else "error") and row["turn_id"] == turn.id


async def test_tutor_correct_with_spelling_fix(stub, db, learner):
    practice, _ = stub(check=[check(True, "Heute fahre ich nach München")])
    turn = await add_open_turn(db, learner, **TRANSLATE)
    fb = await practice.submit_answer(learner, turn.id, "heute fahre ich nach Muenchen")
    assert (fb.result, fb.checked_by, fb.correct_answer) == ("correct", "tutor", "Heute fahre ich nach München")


async def test_tutor_correct_without_spelling_fix(stub, db, learner):
    practice, _ = stub(check=[check(True, "Heute fahre ich nach München")])
    turn = await add_open_turn(db, learner, **TRANSLATE)
    fb = await practice.submit_answer(learner, turn.id, "Heute fahre ich nach München")
    assert (fb.result, fb.checked_by, fb.correct_answer, fb.reason) == ("correct", "tutor", None, None)
    assert (await db.get_turn(learner, turn.id)).correct_answer == "Heute fahre ich nach München"


async def test_why_on_correct_turn_is_rejected(stub, db, learner):
    practice, tutor = stub()
    turn = await add_open_turn(db, learner)
    await practice.submit_answer(learner, turn.id, "bin")
    with pytest.raises(Rejected):
        await practice.ask_why(learner, turn.id)
    assert tutor.total_calls == 0


@pytest.mark.parametrize(
    "fields, shown, why", [(FILL, "bin", True), (TRANSLATE, "Ich fahre heute nach München.", True), (FREE, None, False)]
)
async def test_give_up(stub, db, learner, fields, shown, why):
    practice, tutor = stub()
    turn = await add_open_turn(db, learner, **fields)
    fb = await practice.give_up(learner, turn.id)
    assert (fb.result, fb.checked_by, fb.correct_answer, fb.reason, fb.can_ask_why) == (
        "wrong",
        "gave_up",
        shown,
        None,
        why,
    )
    assert tutor.total_calls == 0
    assert (await db.get_turn(learner, turn.id)).answer is None
    for _ in range(10):  # move the topic out of the last 10 answered turns
        await add_turn(db, learner, topic="other")
    assert turn.topic in await mistake_topics(db, learner)
    if not why:
        with pytest.raises(Rejected):
            await practice.ask_why(learner, turn.id)


async def test_second_why_uses_saved_text(stub, db, learner):
    why = WhyResult(reason="'fahren' takes 'sein'.", example="Ich bin gefahren.")
    practice, tutor = stub(check=[check(False, "bin", "Use 'bin'.")], why=[why])
    turn = await add_open_turn(db, learner)
    await practice.submit_answer(learner, turn.id, "habe")
    first = await practice.ask_why(learner, turn.id)
    second = await practice.ask_why(learner, turn.id)
    assert first == second and first.example == "Ich bin gefahren."
    assert tutor.calls["why"] == 1


async def test_why_failure_saves_nothing(stub, db, learner):
    practice, _ = stub(check=[check(False, "bin", "Use 'bin'.")], why=[AICallFailed("error", "503")])
    turn = await add_open_turn(db, learner)
    await practice.submit_answer(learner, turn.id, "habe")
    with pytest.raises(TutorUnavailable):
        await practice.ask_why(learner, turn.id)
    assert (await db.get_turn(learner, turn.id)).why_text is None


async def test_question_call_row_gets_turn_id(build, db, learner):
    practice, _ = build(question=[reply(call("Question", **Q))])
    await add_turn(db, learner)
    card = await practice.next_question(learner)
    turn = await db.get_turn(learner, card.turn_id)
    assert (turn.source, turn.topic) == ("tutor", "dativ")  # the label is normalized
    (row,) = await db.ai_calls_for(learner)
    assert (row["kind"], row["outcome"], row["turn_id"]) == ("question", "ok", card.turn_id)


SHOWS_ANSWER = Q | {"prompt": "Ich helfe ___ Mann, dem Mann."}


async def test_invalid_question_two_times_uses_safe_question_and_links_rows(build, db, learner):
    practice, fakes = build(question=[reply(call("Question", **SHOWS_ANSWER))] * 2)
    await add_turn(db, learner)
    card = await practice.next_question(learner)
    turn = await db.get_turn(learner, card.turn_id)
    assert turn.source in ("safe", "starter")
    assert fakes["question"].calls == 2  # one retry only (§8.2)
    rows = await db.ai_calls_for(learner)
    assert [(r["outcome"], r["turn_id"]) for r in rows] == [("invalid_question", card.turn_id)] * 2


async def test_retry_after_invalid_question_gets_reasons_and_links_rows(build, db, learner):
    practice, fakes = build(question=[reply(call("Question", **SHOWS_ANSWER)), reply(call("Question", **Q))])
    await add_turn(db, learner)
    card = await practice.next_question(learner)
    turn = await db.get_turn(learner, card.turn_id)
    assert (turn.source, turn.prompt) == ("tutor", "Ich helfe ___ Mann.")
    retry_input = fakes["question"].seen[-1][-1].content
    assert "rejected_question:" in retry_input and "Ich helfe ___ Mann, dem Mann." in retry_input
    assert "rejected_because: fill_gap prompt contains an accepted answer" in retry_input
    rows = await db.ai_calls_for(learner)
    assert [(r["outcome"], r["turn_id"]) for r in rows] == [("invalid_question", card.turn_id), ("ok", card.turn_id)]


async def test_no_retry_after_failed_question_call(build, db, learner):
    practice, fakes = build(question=[RuntimeError("503"), reply(call("Question", **Q))])
    await add_turn(db, learner)
    card = await practice.next_question(learner)
    assert (await db.get_turn(learner, card.turn_id)).source in ("safe", "starter")
    assert fakes["question"].calls == 1  # only a rejected question gets a retry


async def test_rule9_rejects_a_question_from_the_last_20_turns(build, db, learner):
    """§8 rule 9: turn 2 is in the last 20 turns, so its question is rejected. Turn 1 is not."""
    old, newer = Q | {"prompt": "Ich helfe ___ Frau."}, Q | {"prompt": "Ich danke ___ Mann."}
    await add_turn(db, learner, **old)
    await add_turn(db, learner, **newer)
    for _ in range(19):
        await add_turn(db, learner)
    practice, fakes = build(question=[reply(call("Question", **newer)), reply(call("Question", **old))])
    card = await practice.next_question(learner)
    turn = await db.get_turn(learner, card.turn_id)
    assert (turn.source, turn.prompt) == ("tutor", "Ich helfe ___ Frau.")
    assert "rejected_because: the learner saw the same question" in fakes["question"].seen[-1][-1].content
    rows = await db.ai_calls_for(learner)
    assert [r["outcome"] for r in rows] == ["invalid_question", "ok"]


@pytest.mark.parametrize(("result", "outcome"), [("correct", "ok_repeated_topic"), ("wrong", "ok")])
async def test_repeated_topic_question_is_used(build, db, learner, result, outcome):
    """DESIGN-M1 §18.1: a repeated topic gives a valid question, with ok_repeated_topic. Not after a wrong answer."""
    await add_turn(db, learner, topic="dativ", result=result, checked_by="tutor")
    practice, fakes = build(question=[reply(call("Question", **Q))])  # topic "Dativ "
    card = await practice.next_question(learner)
    assert (await db.get_turn(learner, card.turn_id)).source == "tutor"
    assert fakes["question"].calls == 1  # no retry: the check is a style rule
    assert [r["outcome"] for r in await db.ai_calls_for(learner)] == [outcome]


async def test_tools_column_is_saved(build, db, learner):
    practice, _ = build(question=[reply(call("search_turn_log", topic="dativ", limit=5)), reply(call("Question", **Q))])
    await add_turn(db, learner)
    await practice.next_question(learner)
    (row,) = await db.ai_calls_for(learner)
    assert row["tools"] == [{"name": "search_turn_log", "args": {"topic": "dativ", "limit": 5}}]
    assert (row["tool_calls"], row["provider_model"]) == (1, "")


async def test_a1_rule_for_new_learners(build, db, learner):
    practice, _ = build(question=[reply(call("Question", **(Q | {"difficulty": "B1"})))] * 2)
    await add_turn(db, learner)
    card = await practice.next_question(learner)
    assert (await db.ai_calls_for(learner))[0]["outcome"] == "invalid_question"
    assert card.difficulty == "A1"


# Milestones and chat history (DESIGN-M1 §18.2)


async def test_milestone_after_10_answers(stub, db, learner):
    practice, _ = stub()
    await add_answers(db, learner, ["correct"] * 5 + ["wrong"] * 2 + [None] * 2)
    [ninth_turn] = await db.recent_answered(learner, limit=1)
    ninth = await practice.submit_answer(learner, ninth_turn.id, "x")  # the saved feedback
    turn = await add_turn(db, learner, open_turn=True)
    tenth = await practice.submit_answer(learner, turn.id, "bin")
    assert tenth.milestone == (6, 10)  # 5 + this answer. An unchecked answer is not correct.
    assert await practice.submit_answer(learner, turn.id, "bin") == tenth  # a repeated send
    assert ninth.milestone is None


async def test_milestone_counts_the_last_10_answers_only(stub, db, learner):
    practice, _ = stub()
    await add_answers(db, learner, ["correct"] * 10 + ["wrong"] * 5 + ["correct"] * 4)
    turn = await add_turn(db, learner, open_turn=True)
    assert (await practice.give_up(learner, turn.id)).milestone == (4, 10)  # "I don't know" is not correct


async def test_history_is_answered_turns_oldest_first_without_the_open_turn(stub, db, learner):
    practice, tutor = stub()
    await add_answers(db, learner, ["correct", "wrong", None])
    second = (await db.recent_answered(learner))[1]
    await db.save_why(second.id, "'sein' goes with 'ich bin'.", "Ich bin müde.")
    await add_turn(db, learner, open_turn=True, prompt="Offene Frage", accepted_answers=["geheim"])
    history = await practice.get_history(learner)
    assert [h.question.prompt for h in history] == ["Frage 1", "Frage 2", "Frage 3"]
    assert [h.feedback.result for h in history] == ["correct", "wrong", None]
    assert [h.answer for h in history] == ["Antwort 1", "Antwort 2", "Antwort 3"]
    assert history[1].why == WhyResult(reason="'sein' goes with 'ich bin'.", example="Ich bin müde.")
    assert history[0].why is None and history[2].why is None
    assert tutor.total_calls == 0


async def test_history_pages_with_before_seq(stub, db, learner):
    practice, _ = stub()
    await add_answers(db, learner, ["correct"] * 25)
    newest = await practice.get_history(learner, limit=20)
    assert [h.question.seq for h in newest] == list(range(6, 26))
    older = await practice.get_history(learner, before_seq=6, limit=20)
    assert [h.question.seq for h in older] == list(range(1, 6))
    assert await practice.get_history(learner, before_seq=1) == []


async def test_history_limit_has_a_maximum(stub, db, learner):
    practice, _ = stub()
    await add_answers(db, learner, ["correct"] * 55)
    assert len(await practice.get_history(learner, limit=100)) == 50


async def test_history_has_the_milestones_of_its_turns(stub, db, learner):
    practice, _ = stub()
    await add_answers(db, learner, ["correct"] * 3 + ["wrong"] * 7 + ["correct"] * 10 + ["wrong"])
    history = await practice.get_history(learner, before_seq=21)
    milestones = {h.question.seq: h.feedback.milestone for h in history if h.feedback.milestone}
    assert milestones == {10: (3, 10), 20: (10, 10)}


async def test_history_of_a_new_learner_is_empty(stub, learner):
    practice, _ = stub()
    assert await practice.get_history(learner) == []
